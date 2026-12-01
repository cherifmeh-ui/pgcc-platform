from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4
import hashlib
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.api.v1.endpoints import compliance


def _result(value):
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _request():
    return Request({
        "type": "http", "method": "POST", "path": "/compliance/evidence",
        "headers": [], "client": ("127.0.0.1", 1234),
        "server": ("test", 80), "scheme": "http", "query_string": b"",
    })


@pytest.mark.asyncio
async def test_iso_evidence_create_hides_restricted_document_from_viewer():
    control = SimpleNamespace(id=7, ref_code="A.5.1")
    document = SimpleNamespace(
        id=uuid4(), title="Restricted contract", filename="contract.pdf",
        doc_type="CONTRACT", owner_id=None, department=None,
        file_data=b"source", file_sha256="valid",
    )
    db = AsyncMock()
    db.execute.side_effect = [_result(control), _result(document)]
    user = SimpleNamespace(id=uuid4(), role="viewer", department=None, email="viewer@example.test")

    with pytest.raises(HTTPException) as exc:
        await compliance.create_control_evidence(
            "A.5.1",
            compliance.EvidenceCreate(document_id=document.id),
            _request(), db, user,
        )

    assert exc.value.status_code == 404
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_iso_evidence_create_rejects_document_with_invalid_digest():
    control = SimpleNamespace(id=7, ref_code="A.5.1")
    document = SimpleNamespace(
        id=uuid4(), title="Internal procedure", filename="procedure.pdf",
        doc_type="PSSI", owner_id=None, department=None,
        file_data=b"actual bytes", file_sha256="0" * 64,
    )
    db = AsyncMock()
    db.execute.side_effect = [_result(control), _result(document)]
    user = SimpleNamespace(id=uuid4(), role="viewer", department=None, email="viewer@example.test")

    with pytest.raises(HTTPException) as exc:
        await compliance.create_control_evidence(
            "A.5.1",
            compliance.EvidenceCreate(document_id=document.id),
            _request(), db, user,
        )

    assert exc.value.status_code == 409
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_iso_evidence_list_filters_unreadable_and_tampered_documents():
    control = SimpleNamespace(id=7, ref_code="A.5.1")
    user = SimpleNamespace(id=uuid4(), role="viewer", department=None)
    allowed = SimpleNamespace(
        id=uuid4(), title="Procedure", filename="procedure.pdf", doc_type="PSSI",
        owner_id=None, department=None, file_data=b"ok",
        file_sha256=__import__("hashlib").sha256(b"ok").hexdigest(),
    )
    restricted = SimpleNamespace(
        id=uuid4(), title="Contract", filename="contract.pdf", doc_type="CONTRACT",
        owner_id=None, department=None, file_data=b"secret", file_sha256="x",
    )
    tampered = SimpleNamespace(
        id=uuid4(), title="Tampered", filename="tampered.pdf", doc_type="PSSI",
        owner_id=None, department=None, file_data=b"changed", file_sha256="0" * 64,
    )
    now = datetime.now(timezone.utc)

    def evidence_for(document):
        return SimpleNamespace(
            id=uuid4(), control_id=7, document_id=document.id,
            assessment_id=None, evidence_owner=None, collected_at=now,
            valid_until=None, verification_status="Pending", verified_by_id=None,
            verified_at=None, sha256=document.file_sha256, notes=None,
            created_at=now,
        )

    rows = [
        (evidence_for(allowed), allowed),
        (evidence_for(restricted), restricted),
        (evidence_for(tampered), tampered),
    ]
    control_result = _result(control)
    evidence_result = MagicMock()
    evidence_result.all.return_value = rows
    db = AsyncMock()
    db.execute.side_effect = [control_result, evidence_result]

    response = await compliance.list_control_evidence("A.5.1", db, user)

    assert len(response) == 1
    assert response[0]["document_title"] == "Procedure"


@pytest.mark.asyncio
async def test_iso_matrix_counts_only_readable_integrity_valid_evidence():
    control = SimpleNamespace(
        id=7, ref_code="A.5.1", title="Access control", domain="Organizational",
        is_manually_covered=True,
    )
    user = SimpleNamespace(id=uuid4(), role="viewer", department=None)
    allowed = SimpleNamespace(
        id=uuid4(), title="Procedure", filename="procedure.pdf", doc_type="PSSI",
        owner_id=None, department=None, file_data=b"ok",
        file_sha256=hashlib.sha256(b"ok").hexdigest(),
    )
    restricted = SimpleNamespace(
        id=uuid4(), title="Contract", filename="contract.pdf", doc_type="CONTRACT",
        owner_id=None, department=None, file_data=b"secret",
        file_sha256=hashlib.sha256(b"secret").hexdigest(),
    )

    def scalar_rows(rows):
        result = MagicMock()
        result.scalars.return_value.all.return_value = rows
        return result

    evidence_rows = MagicMock()
    evidence_rows.all.return_value = [
        (SimpleNamespace(
            control_id=7, verification_status="Verified", valid_until=None,
            sha256=allowed.file_sha256,
        ), allowed),
        (SimpleNamespace(
            control_id=7, verification_status="Verified", valid_until=None,
            sha256=restricted.file_sha256,
        ), restricted),
    ]
    db = AsyncMock()
    db.execute.side_effect = [
        scalar_rows([control]),
        scalar_rows([]),
        scalar_rows([]),
        evidence_rows,
        scalar_rows([]),
    ]

    response = await compliance.get_compliance_matrix(db, user)

    assert response.evidence_count == 1
    assert response.verified_evidence_count == 1
    assert response.rows[0].evidence_count == 1


@pytest.mark.asyncio
async def test_iso_evidence_create_rolls_back_when_audit_outbox_fails(monkeypatch):
    control = SimpleNamespace(id=7, ref_code="A.5.1")
    file_bytes = b"valid procedure"
    document = SimpleNamespace(
        id=uuid4(), title="Procedure", filename="procedure.pdf", doc_type="PSSI",
        owner_id=None, department=None, file_data=file_bytes,
        file_sha256=hashlib.sha256(file_bytes).hexdigest(),
    )
    db = AsyncMock()
    db.add = MagicMock()
    db.execute.side_effect = [
        _result(control),
        _result(document),
        _result(None),
    ]
    user = SimpleNamespace(id=uuid4(), role="viewer", department=None, email="viewer@example.test")
    monkeypatch.setattr(
        compliance, "enqueue_audit_event",
        AsyncMock(side_effect=RuntimeError("audit outbox unavailable")),
    )

    with pytest.raises(RuntimeError, match="audit outbox unavailable"):
        await compliance.create_control_evidence(
            "A.5.1",
            compliance.EvidenceCreate(document_id=document.id),
            _request(), db, user,
        )

    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_iso_assessment_creation_is_audited_in_same_transaction(monkeypatch):
    control = SimpleNamespace(id=7, ref_code="A.5.1")
    assessment_id = uuid4()
    assessment = SimpleNamespace(id=assessment_id)
    db = AsyncMock()
    db.add = MagicMock()
    db.execute.side_effect = [_result(control)]
    user = SimpleNamespace(id=uuid4(), email="rssi@example.test")
    audit = AsyncMock()
    monkeypatch.setattr(
        compliance, "IsoControlAssessment",
        lambda **kwargs: SimpleNamespace(id=assessment_id, **kwargs),
    )
    monkeypatch.setattr(compliance, "enqueue_audit_event", audit)

    result = await compliance.create_control_assessment(
        "A.5.1",
        compliance.AssessmentCreate(
            applicability="Applicable",
            implementation_status="En cours",
            maturity_level=2,
            justification="Mise en œuvre partielle.",
        ),
        _request(), db, user,
    )

    assert result.id == assessment_id
    db.flush.assert_awaited_once()
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["resource"] == "iso_control_assessment"
    db.commit.assert_awaited_once()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_iso_assessment_creation_rolls_back_when_audit_fails(monkeypatch):
    control = SimpleNamespace(id=7, ref_code="A.5.1")
    db = AsyncMock()
    db.add = MagicMock()
    db.execute.side_effect = [_result(control)]
    user = SimpleNamespace(id=uuid4(), email="rssi@example.test")
    monkeypatch.setattr(
        compliance, "IsoControlAssessment",
        lambda **kwargs: SimpleNamespace(id=uuid4(), **kwargs),
    )
    monkeypatch.setattr(
        compliance, "enqueue_audit_event",
        AsyncMock(side_effect=RuntimeError("outbox unavailable")),
    )

    with pytest.raises(RuntimeError, match="outbox unavailable"):
        await compliance.create_control_assessment(
            "A.5.1",
            compliance.AssessmentCreate(
                applicability="Applicable",
                implementation_status="En cours",
                maturity_level=2,
                justification="Mise en œuvre partielle.",
            ),
            _request(), db, user,
        )

    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()
