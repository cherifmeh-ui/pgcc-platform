"""PostgreSQL enforcement for immutable monthly supplier risk snapshots."""
from __future__ import annotations

import os
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.supplier import SupplierRiskSnapshot
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_supplier_risk_snapshots_reject_update_and_delete():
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
                email=f"supplier-snapshot-{marker.hex}@example.invalid",
                full_name="Supplier snapshot immutability test",
                role="admin",
                password_hash="not-used",
                is_active=True,
            )
            snapshot_month = date(2500 + marker.int % 7000, marker.int % 12 + 1, 1)
            try:
                async with sessions() as session:
                    session.add(actor)
                    await session.flush()
                    snapshot = SupplierRiskSnapshot(
                        snapshot_month=snapshot_month,
                        indicators={"suppliers": {"total_active": 1}},
                        captured_by_id=actor.id,
                    )
                    session.add(snapshot)
                    await session.flush()
                    snapshot_id = snapshot.id

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                update(SupplierRiskSnapshot)
                                .where(SupplierRiskSnapshot.id == snapshot_id)
                                .values(indicators={"tampered": True})
                            )

                    with pytest.raises(DBAPIError):
                        async with session.begin_nested():
                            await session.execute(
                                delete(SupplierRiskSnapshot).where(
                                    SupplierRiskSnapshot.id == snapshot_id
                                )
                            )

                    persisted = await session.scalar(
                        select(SupplierRiskSnapshot).where(
                            SupplierRiskSnapshot.id == snapshot_id
                        )
                    )
                    assert persisted is not None
                    assert persisted.indicators == {"suppliers": {"total_active": 1}}
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
