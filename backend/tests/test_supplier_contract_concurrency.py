"""Concurrency regression tests for supplier contract updates."""
from datetime import date
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints import suppliers


@pytest.mark.asyncio
async def test_supplier_contract_update_locks_row_before_applying_changes(monkeypatch):
    contract_id, supplier_id = uuid4(), uuid4()
    contract = MagicMock(
        id=contract_id,
        supplier_id=supplier_id,
        start_date=date(2026, 1, 1),
        end_date=None,
        internal_owner_id=None,
        document_id=None,
        reference="CTF-SVC-2026",
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = contract
    db = AsyncMock()
    db.execute.return_value = result
    audit = AsyncMock()
    monkeypatch.setattr(suppliers, "enqueue_audit_event", audit)

    response = await suppliers.update_supplier_contract(
        supplier_id,
        contract_id,
        suppliers.SupplierContractUpdate(title="Contrat modifié"),
        MagicMock(),
        db,
        MagicMock(email="admin@example.invalid"),
    )

    statement = db.execute.await_args_list[0].args[0]
    compiled = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in compiled
    assert response is contract
    assert contract.title == "Contrat modifié"
    db.commit.assert_awaited_once()
    audit.assert_awaited_once()
