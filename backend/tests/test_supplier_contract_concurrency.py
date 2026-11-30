"""Concurrency regression tests for supplier contract updates."""
from datetime import date
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.api.v1.endpoints import suppliers
from app.models.supplier import SupplierContractVersion


@pytest.mark.asyncio
async def test_supplier_contract_update_locks_row_before_applying_changes(monkeypatch):
    contract_id, supplier_id = uuid4(), uuid4()
    contract = MagicMock(
        id=contract_id,
        supplier_id=supplier_id,
        reference="CTF-SVC-2026",
        title="Contrat initial",
        contract_type="Service",
        description=None,
        start_date=date(2026, 1, 1),
        end_date=None,
        notice_period_days=90,
        auto_renew=False,
        status="Actif",
        internal_owner_id=None,
        document_id=None,
        clause_confidentiality=True,
        clause_incident_notification=True,
        clause_audit_right=False,
        clause_business_continuity=False,
        clause_reversibility=False,
        clause_data_location=False,
        clause_subcontracting=False,
        clause_data_return_destruction=False,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = contract
    latest = MagicMock()
    latest.scalar_one.return_value = 1
    db = MagicMock()
    db.execute = AsyncMock(side_effect=[result, result, latest])
    db.flush = AsyncMock()
    db.refresh = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    audit = AsyncMock()
    monkeypatch.setattr(suppliers, "enqueue_audit_event", audit)

    response = await suppliers.update_supplier_contract(
        supplier_id,
        contract_id,
        suppliers.SupplierContractUpdate(
            title="Contrat modifié",
            change_reason="Avenant de renouvellement contractuel",
        ),
        MagicMock(),
        db,
        MagicMock(id=uuid4(), email="admin@example.invalid"),
    )

    initial_statement = db.execute.await_args_list[0].args[0]
    contract_lock_statement = db.execute.await_args_list[1].args[0]
    assert "FOR UPDATE" not in str(initial_statement.compile(dialect=postgresql.dialect()))
    compiled = str(contract_lock_statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in compiled
    assert response is contract
    assert contract.title == "Contrat modifié"
    versions = [
        call.args[0] for call in db.add.call_args_list
        if isinstance(call.args[0], SupplierContractVersion)
    ]
    assert len(versions) == 1
    assert versions[0].version_number == 2
    assert versions[0].change_reason == "Avenant de renouvellement contractuel"
    assert versions[0].source_kind == "patch_api"
    assert versions[0].snapshot["title"] == "Contrat modifié"
    assert versions[0].snapshot["start_date"] == "2026-01-01"
    db.commit.assert_awaited_once()
    audit.assert_awaited_once()
