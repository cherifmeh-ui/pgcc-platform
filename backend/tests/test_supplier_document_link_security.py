"""Security tests for documents linked to supplier contracts and assessments."""
import hashlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.suppliers import (
    SupplierContractUpdate,
    _ensure_supplier_documents_linkable,
    update_supplier_contract,
)


def _document(*, doc_type="CONTRAT", file_data=b"contract evidence", digest=None):
    return SimpleNamespace(
        id=uuid4(),
        doc_type=doc_type,
        owner_id=None,
        file_data=file_data,
        file_sha256=digest if digest is not None else hashlib.sha256(file_data).hexdigest(),
    )


def _db_returning(documents):
    result = MagicMock()
    result.scalars.return_value.all.return_value = documents
    db = AsyncMock()
    db.execute.return_value = result
    return db


@pytest.mark.asyncio
async def test_supplier_link_rejects_document_outside_callers_read_scope():
    document = _document(doc_type="CONTRAT")
    db = _db_returning([document])
    viewer = SimpleNamespace(id=uuid4(), role="viewer", department=None)

    with pytest.raises(HTTPException) as exc:
        await _ensure_supplier_documents_linkable(db, [document.id], viewer)

    assert exc.value.status_code == 404
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_supplier_link_rejects_document_with_missing_integrity_proof():
    document = _document(digest=None)
    document.file_sha256 = None
    db = _db_returning([document])
    admin = SimpleNamespace(id=uuid4(), role="admin")

    with pytest.raises(HTTPException) as exc:
        await _ensure_supplier_documents_linkable(db, [document.id], admin)

    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_supplier_link_rejects_tampered_document_bytes():
    document = _document(file_data=b"tampered", digest=hashlib.sha256(b"original").hexdigest())
    db = _db_returning([document])
    admin = SimpleNamespace(id=uuid4(), role="admin")

    with pytest.raises(HTTPException) as exc:
        await _ensure_supplier_documents_linkable(db, [document.id], admin)

    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_supplier_link_accepts_readable_document_with_valid_digest():
    document = _document()
    db = _db_returning([document])
    admin = SimpleNamespace(id=uuid4(), role="admin")

    result = await _ensure_supplier_documents_linkable(db, [document.id], admin)

    assert result == {document.id: document}
    db.execute.assert_awaited_once()
    statement = db.execute.await_args.args[0]
    assert statement._for_update_arg is not None  # Prevent a link/delete race on the same GED row.


@pytest.mark.asyncio
async def test_supplier_link_rejects_missing_document_without_leaking_identifier():
    missing_id = uuid4()
    db = _db_returning([])
    admin = SimpleNamespace(id=uuid4(), role="admin")

    with pytest.raises(HTTPException) as exc:
        await _ensure_supplier_documents_linkable(db, [missing_id], admin)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_supplier_contract_replacement_locks_new_and_historical_documents_together():
    historical_document = _document()
    replacement_document = _document()
    db = _db_returning([historical_document, replacement_document])
    admin = SimpleNamespace(id=uuid4(), role="admin")

    result = await _ensure_supplier_documents_linkable(
        db,
        [replacement_document.id],
        admin,
        lock_document_ids=[historical_document.id],
    )

    assert result == {replacement_document.id: replacement_document}
    db.execute.assert_awaited_once()
    statement = db.execute.await_args.args[0]
    assert statement._for_update_arg is not None
    assert statement._order_by_clauses  # Stable ordering avoids inconsistent lock acquisition.


@pytest.mark.asyncio
async def test_contract_update_rejects_concurrent_document_reference_change():
    historical_document = _document()
    replacement_document = _document()
    concurrently_selected_document_id = uuid4()
    initial_contract = SimpleNamespace(
        id=uuid4(),
        supplier_id=uuid4(),
        document_id=historical_document.id,
    )
    concurrently_updated_contract = SimpleNamespace(
        id=initial_contract.id,
        supplier_id=initial_contract.supplier_id,
        document_id=concurrently_selected_document_id,
    )
    db = AsyncMock()
    db.execute.side_effect = [
        _db_result_for_contract(initial_contract),
        _db_result_for_documents([historical_document, replacement_document]),
        _db_result_for_contract(concurrently_updated_contract),
    ]
    admin = SimpleNamespace(id=uuid4(), role="admin", email="admin@example.test")
    request = MagicMock()

    with pytest.raises(HTTPException) as exc:
        await update_supplier_contract(
            initial_contract.supplier_id,
            initial_contract.id,
            SupplierContractUpdate(document_id=replacement_document.id),
            request=request,
            db=db,
            current_user=admin,
        )

    assert exc.value.status_code == 409
    assert "modifié simultanément" in exc.value.detail
    assert db.execute.await_count == 3
    document_lock_statement = db.execute.await_args_list[1].args[0]
    assert document_lock_statement._for_update_arg is not None
    assert document_lock_statement._order_by_clauses
    contract_lock_statement = db.execute.await_args_list[2].args[0]
    assert contract_lock_statement._for_update_arg is not None
    assert db.commit.await_count == 0


def _db_result_for_contract(contract):
    result = MagicMock()
    result.scalar_one_or_none.return_value = contract
    return result


def _db_result_for_documents(documents):
    result = MagicMock()
    result.scalars.return_value.all.return_value = documents
    return result
