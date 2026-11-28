from unittest.mock import AsyncMock, MagicMock
import hashlib

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints.ai_advanced import (
    readable_context_documents, readable_context_scope,
    query_with_context, ContextQueryRequest,
)


def _document(doc_id, doc_type, payload=None, digest=None):
    payload = payload if payload is not None else ("document-" + doc_id).encode()
    return MagicMock(
        id=doc_id, doc_type=doc_type, file_data=payload,
        file_sha256=digest or hashlib.sha256(payload).hexdigest(),
    )


def test_viewer_context_excludes_restricted_documents_before_prompt():
    viewer = MagicMock(role="viewer")
    documents = [
        _document("1", "CONTRAT"),
        _document("2", "PSSI"),
        _document("3", "AUDIT_REPORT"),
        _document("4", "PROCEDURE"),
    ]

    visible = readable_context_documents(viewer, documents)

    assert [document.id for document in visible] == ["2", "4"]


def test_auditor_context_can_include_restricted_documents():
    auditor = MagicMock(role="auditor")
    documents = [
        _document("1", "CONTRAT"),
        _document("2", "AUDIT_REPORT"),
    ]

    visible = readable_context_documents(auditor, documents)

    assert [document.id for document in visible] == ["1", "2"]


def test_context_acl_limits_prompt_sources_to_three_documents():
    viewer = MagicMock(role="viewer")
    documents = [
        _document(str(index), "PSSI")
        for index in range(5)
    ]

    visible = readable_context_documents(viewer, documents)

    assert len(visible) == 3



def test_context_excludes_document_with_modified_binary():
    viewer = MagicMock(role="viewer")
    original = b"%PDF-1.7 original"
    corrupted = _document(
        "corrupted", "PSSI", payload=b"%PDF-1.7 modified",
        digest=hashlib.sha256(original).hexdigest(),
    )
    valid = _document("valid", "PSSI")
    visible = readable_context_documents(viewer, [corrupted, valid])
    assert [document.id for document in visible] == ["valid"]


def test_context_excludes_document_without_binary_digest():
    viewer = MagicMock(role="viewer")
    missing_digest = MagicMock(
        id="legacy", doc_type="PSSI", file_data=b"legacy content", file_sha256=None
    )
    assert readable_context_documents(viewer, [missing_digest]) == []



def test_viewer_document_scope_is_pushed_into_sql():
    viewer = MagicMock(role="viewer", id=None, department=" DI ")
    compiled = str(readable_context_scope(viewer).compile())
    assert "documents.owner_id IS NULL" in compiled
    assert "documents.department IS NULL" in compiled
    assert "documents.doc_type" in compiled
    assert "documents.department" in compiled


def test_privileged_document_scope_does_not_add_restrictive_filter():
    assert readable_context_scope(MagicMock(role=" AUDITOR ")) is None


def test_unprivileged_non_viewer_document_scope_fails_closed():
    compiled = str(readable_context_scope(MagicMock(role="editor")).compile())
    assert "false" in compiled.lower()



@pytest.mark.asyncio
async def test_context_query_applies_acl_and_integrity_before_prompt(monkeypatch):
    from app.api.v1.endpoints import ai_advanced

    viewer_id = __import__("uuid").uuid4()
    clean_bytes = b"clean policy source"
    allowed = MagicMock(
        id=__import__("uuid").uuid4(), title="PSSI IT",
        doc_type="PSSI", owner_id=__import__("uuid").uuid4(),
        department="IT", content_text="Contenu interne autorisé",
        file_data=clean_bytes, file_sha256=hashlib.sha256(clean_bytes).hexdigest(),
    )
    restricted_bytes = b"restricted contract"
    restricted = MagicMock(
        id=__import__("uuid").uuid4(), title="Contrat Finance",
        doc_type="CONTRAT", owner_id=__import__("uuid").uuid4(),
        department="IT", content_text="SECRET CONTRAT A NE PAS INCLURE",
        file_data=restricted_bytes,
        file_sha256=hashlib.sha256(restricted_bytes).hexdigest(),
    )
    tampered_original = b"original policy"
    tampered = MagicMock(
        id=__import__("uuid").uuid4(), title="PSSI altérée",
        doc_type="PSSI", owner_id=__import__("uuid").uuid4(),
        department="IT", content_text="SECRET BINAIRE ALTERE",
        file_data=b"tampered policy",
        file_sha256=hashlib.sha256(tampered_original).hexdigest(),
    )
    rows = MagicMock()
    rows.scalars.return_value.all.return_value = [allowed, restricted, tampered]
    db = AsyncMock()
    db.execute.return_value = rows
    generate = AsyncMock(return_value="Réponse contrôlée")
    audit = AsyncMock()
    monkeypatch.setattr(ai_advanced.ai_service, "generate_text", generate)
    monkeypatch.setattr(ai_advanced, "log_action", audit)

    viewer = MagicMock(
        id=viewer_id, role="viewer", department="IT",
        email="viewer@example.invalid",
    )
    response = await query_with_context(
        ContextQueryRequest(
            question="Quelle règle s'applique ?",
            control_ref="A.5.1",
            include_docs=True,
        ),
        MagicMock(), db, viewer,
    )

    statement = db.execute.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "documents.doc_type" in sql
    assert "documents.department" in sql
    assert "documents.owner_id" in sql
    assert "LIMIT" in sql.upper()
    assert response["sources"] == [{"id": str(allowed.id), "title": "PSSI IT"}]
    assert response["sources_used"] == 1
    prompt = generate.await_args.args[0]
    assert "Contenu interne autorisé" in prompt
    assert "SECRET CONTRAT A NE PAS INCLURE" not in prompt
    assert "SECRET BINAIRE ALTERE" not in prompt
    audit.assert_awaited_once()


@pytest.mark.asyncio
async def test_context_query_denies_roles_without_document_read_before_database_or_ai(monkeypatch):
    from app.api.v1.endpoints import ai_advanced

    db = AsyncMock()
    generate = AsyncMock(return_value="Ne doit pas être appelé")
    monkeypatch.setattr(ai_advanced.ai_service, "generate_text", generate)
    user = MagicMock(
        id=__import__("uuid").uuid4(), role="employee",
        email="employee@example.invalid",
    )

    with pytest.raises(HTTPException) as denied:
        await query_with_context(
            ContextQueryRequest(
                question="Question", control_ref="A.5.1", include_docs=True,
            ),
            MagicMock(), db, user,
        )

    assert denied.value.status_code == 403
    db.execute.assert_not_awaited()
    generate.assert_not_awaited()
