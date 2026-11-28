"""PostgreSQL enforcement for immutable, versioned risk assessments."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.action_item import ActionItem  # register Risk.actions mapper target
from app.models.risk import Risk
from app.models.risk_lifecycle import (
    RiskAssessment, RiskMethodology, RiskTreatmentDecision, RiskTreatmentActionLink,
)
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_postgres_enforces_assessment_immutability_and_single_supersession():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    token = uuid4().hex[:10]
    async with sessions() as db:
        transaction = await db.begin()
        user = User(
            email=f"risk-lifecycle-{token}@example.invalid",
            full_name="Risk lifecycle test",
            role="admin",
            password_hash="test-only-not-a-real-password-hash",
            must_change_password=False,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        risk = Risk(
            ref=f"RL-{token}", title="Risk lifecycle integration fixture",
            impact=2, likelihood=2, risk_level=4, status="Ouvert",
        )
        db.add(risk)
        methodology = RiskMethodology(
            code=f"TEST-{token}", version="1", name="Test methodology",
            scale_definition={
                "impact": {"min": 1, "max": 5},
                "likelihood": {"min": 1, "max": 5},
            },
            scoring_rule={"type": "impact_x_likelihood"},
            status="active", created_by_id=user.id,
        )
        db.add(methodology)
        await db.flush()
        first = RiskAssessment(
            risk_id=risk.id, methodology_id=methodology.id,
            assessment_kind="inherent", impact=2, likelihood=3, score=6,
            rationale="Initial test assessment", assessed_by_id=user.id,
        )
        db.add(first)
        await db.flush()

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                first.score = 7
                await db.flush()
        await db.refresh(first)
        assert first.score == 6

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                methodology.name = "Tampered published methodology"
                await db.flush()
        await db.refresh(methodology)
        assert methodology.name == "Test methodology"

        replacement = RiskAssessment(
            risk_id=risk.id, methodology_id=methodology.id,
            assessment_kind="inherent", impact=4, likelihood=3, score=12,
            rationale="Replacement assessment", assessed_by_id=user.id,
            supersedes_assessment_id=first.id,
        )
        db.add(replacement)
        await db.flush()

        duplicate_replacement = RiskAssessment(
            risk_id=risk.id, methodology_id=methodology.id,
            assessment_kind="inherent", impact=5, likelihood=3, score=15,
            rationale="Concurrent replacement fixture", assessed_by_id=user.id,
            supersedes_assessment_id=first.id,
        )
        with pytest.raises(IntegrityError):
            async with db.begin_nested():
                db.add(duplicate_replacement)
                await db.flush()

        action = ActionItem(
            risk_id=risk.id,
            title="Treatment action integration fixture",
        )
        db.add(action)
        await db.flush()
        risk_id = risk.id
        user_id = user.id
        proposal = RiskTreatmentDecision(
            risk_id=risk_id,
            strategy_code="MITIGATE",
            strategy_label="Mitigation",
            rationale="Integration proposal",
            decision_status="proposed",
            proposed_by_id=user.id,
        )
        db.add(proposal)
        await db.flush()
        proposal_id = proposal.id
        action_id = action.id
        link = RiskTreatmentActionLink(
            decision_id=proposal_id,
            action_item_id=action_id,
        )
        db.add(link)
        await db.flush()

        other_risk = Risk(
            ref=f"RL-OTHER-{token}", title="Other risk scope fixture",
            impact=1, likelihood=1, risk_level=1, status="Ouvert",
        )
        db.add(other_risk)
        await db.flush()
        foreign_action = ActionItem(
            risk_id=other_risk.id,
            title="Action from another risk",
        )
        db.add(foreign_action)
        await db.flush()
        foreign_action_id = foreign_action.id
        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                db.add(RiskTreatmentActionLink(
                    decision_id=proposal_id,
                    action_item_id=foreign_action_id,
                ))
                await db.flush()

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                proposal.rationale = "Tampered proposal"
                await db.flush()

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.delete(link)
                await db.flush()

        replacement_proposal = RiskTreatmentDecision(
            risk_id=risk.id,
            strategy_code="MITIGATE",
            strategy_label="Mitigation revised",
            rationale="Revised integration proposal",
            decision_status="proposed",
            proposed_by_id=user.id,
            supersedes_decision_id=proposal.id,
        )
        db.add(replacement_proposal)
        await db.flush()

        duplicate_proposal = RiskTreatmentDecision(
            risk_id=risk.id,
            strategy_code="MITIGATE",
            strategy_label="Duplicate replacement",
            rationale="Duplicate integration proposal",
            decision_status="proposed",
            proposed_by_id=user.id,
            supersedes_decision_id=proposal.id,
        )
        with pytest.raises(IntegrityError):
            async with db.begin_nested():
                db.add(duplicate_proposal)
                await db.flush()

        await transaction.rollback()
    await engine.dispose()
