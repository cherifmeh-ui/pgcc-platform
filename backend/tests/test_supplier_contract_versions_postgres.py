"""PostgreSQL append-only enforcement for supplier contract version snapshots."""
from __future__ import annotations

import os
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.supplier import Supplier, SupplierContract, SupplierContractVersion
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_supplier_contract_versions_reject_update_and_delete():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4()
            actor = User(
                email=f"supplier-contract-version-{marker.hex}@example.invalid",
                full_name="Supplier contract version test",
                role="admin",
                password_hash="not-used",
                is_active=True,
            )
            supplier = Supplier(
                code=f"SCV-{marker.hex[:12]}",
                legal_name=f"Contract version supplier {marker.hex[:8]}",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            try:
                async with sessions() as session:
                    session.add_all([actor, supplier])
                    await session.flush()
                    contract = SupplierContract(
                        supplier_id=supplier.id,
                        reference=f"SCV-{marker.hex[:12]}",
                        title="Contrat de maintenance",
                        contract_type="Maintenance",
                        start_date=date(2026, 1, 1),
                        status="Actif",
                    )
                    session.add(contract)
                    await session.flush()
                    version = SupplierContractVersion(
                        contract_id=contract.id,
                        version_number=1,
                        change_type="Création",
                        snapshot={
                            "reference": contract.reference,
                            "title": contract.title,
                            "contract_type": contract.contract_type,
                            "start_date": "2026-01-01",
                            "end_date": None,
                            "status": contract.status,
                        },
                        change_reason="Création initiale du contrat",
                        source_kind="create_api",
                        changed_by_id=actor.id,
                    )
                    session.add(version)
                    await session.flush()
                    version_id = version.id
                    contract_id = contract.id

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierContractVersion)
                                .where(SupplierContractVersion.id == version_id)
                                .values(change_reason="Historique altéré")
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                delete(SupplierContractVersion).where(
                                    SupplierContractVersion.id == version_id
                                )
                            )

                    persisted = await session.scalar(
                        select(SupplierContractVersion).where(
                            SupplierContractVersion.id == version_id
                        )
                    )
                    assert persisted is not None
                    assert persisted.contract_id == contract_id
                    assert persisted.version_number == 1
                    assert persisted.snapshot["title"] == "Contrat de maintenance"
                    assert persisted.change_reason == "Création initiale du contrat"
                    assert persisted.source_kind == "create_api"
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
