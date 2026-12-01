"""PostgreSQL integration tests for immutable action effectiveness history."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.action_item import ActionItem, ActionStatus, Priority
from app.models.action_verification import ActionVerification
from app.models.risk import Risk
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_action_effectiveness_verifications_are_append_only():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"action-verification-{marker}@example.invalid",
                    full_name="Action verification integration test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()

                risk = Risk(
                    ref=f"ACT-{marker[:12]}",
                    title="Append-only verification test",
                    impact=2,
                    likelihood=3,
                    risk_level=6,
                )
                session.add(risk)
                await session.flush()

                action = ActionItem(
                    risk_id=risk.id,
                    title="Validate corrective action",
                    status=ActionStatus.DONE,
                    priority=Priority.MEDIUM,
                )
                session.add(action)
                await session.flush()

                verification = ActionVerification(
                    action_id=action.id,
                    verified_by_id=actor.id,
                    outcome="Effective",
                    notes="Evidence reviewed and effectiveness confirmed.",
                )
                session.add(verification)
                await session.flush()
                verification_id = verification.id

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            update(ActionVerification)
                            .where(ActionVerification.id == verification_id)
                            .values(notes="Altered verification evidence")
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(ActionVerification).where(
                                ActionVerification.id == verification_id
                            )
                        )
            await outer.rollback()
    finally:
        await engine.dispose()
