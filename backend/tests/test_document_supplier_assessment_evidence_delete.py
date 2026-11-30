"""Regression tests for preserving supplier assessment evidence in the GED."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.documents import delete_document


def _result(*, scalar=None, rows=None):
    result = MagicMock()
    result.scalar_one_or_none.return_value = scalar
    result.scalars.return_value.all.return_value = rows or []
    return result


@pytest.mark.asyncio
async def test_document_delete_rejects_supplier_assessment_evidence():
    document_id = uuid4()
    document = SimpleNamespace(id=document_id, filename="evaluation-proof.pdf")
    assessment_id = uuid4()
    db = AsyncMock()
    db.execute.side_effect = [
        _result(scalar=document),
        _result(rows=[]),  # No ISO evidence link.
        _result(scalar=assessment_id),  # JSONB supplier assessment evidence exists.
    ]
    actor = SimpleNamespace(id=uuid4(), email="admin@example.test", role="admin")
    request = MagicMock()

    with pytest.raises(HTTPException) as exc:
        await delete_document(str(document_id), request=request, db=db, current_user=actor)

    assert exc.value.status_code == 409
    assert "évaluation fournisseur" in exc.value.detail
    assert db.execute.await_count == 3
    db.delete.assert_not_awaited()
    db.commit.assert_not_awaited()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_document_delete_rejects_supplier_contract_version_snapshot_evidence():
    document_id = uuid4()
    document = SimpleNamespace(id=document_id, filename="superseded-contract-proof.pdf")
    contract_version_id = uuid4()
    db = AsyncMock()
    db.execute.side_effect = [
        _result(scalar=document),
        _result(rows=[]),  # No ISO evidence link.
        _result(scalar=None),  # No current supplier assessment evidence.
        _result(scalar=contract_version_id),  # Historical contract snapshot retains this document.
    ]
    actor = SimpleNamespace(id=uuid4(), email="admin@example.test", role="admin")
    request = MagicMock()

    with pytest.raises(HTTPException) as exc:
        await delete_document(str(document_id), request=request, db=db, current_user=actor)

    assert exc.value.status_code == 409
    assert "historique d'un contrat fournisseur" in exc.value.detail
    assert db.execute.await_count == 4
    db.delete.assert_not_awaited()
    db.commit.assert_not_awaited()
    db.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_document_delete_rejects_generic_entity_link_references():
    document_id = uuid4()
    document = SimpleNamespace(id=document_id, filename="linked-reference.pdf")
    entity_link_id = uuid4()
    db = AsyncMock()
    db.execute.side_effect = [
        _result(scalar=document),
        _result(rows=[]),  # No ISO evidence link.
        _result(scalar=None),  # No supplier assessment evidence.
        _result(scalar=None),  # No supplier contract version snapshot.
        _result(scalar=None),  # No audit evidence link.
        _result(scalar=entity_link_id),  # Generic entity link references this document.
    ]
    actor = SimpleNamespace(id=uuid4(), email="admin@example.test", role="admin")
    request = MagicMock()

    with pytest.raises(HTTPException) as exc:
        await delete_document(str(document_id), request=request, db=db, current_user=actor)

    assert exc.value.status_code == 409
    assert "relation inter-entités" in exc.value.detail
    assert db.execute.await_count == 6
    db.delete.assert_not_awaited()
    db.commit.assert_not_awaited()
