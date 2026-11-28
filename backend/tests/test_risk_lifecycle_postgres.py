"""PostgreSQL enforcement for immutable, versioned risk assessments and treatment proposals."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.action_item import ActionItem
from app.models.risk import Risk
from app.models.risk_lifecycle import (
    RiskAssessment,
    RiskMethodology,
    RiskTreatmentActionLink,
    RiskTreatmentDecision,
    RiskStatusEvent,
    RiskAcceptance,
)
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_postgres_enforces_immutable_risk_assessments_and_treatment_proposals():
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
        user_id = user.id

        risk = Risk(
            ref=f"RL-{token}", title="Risk lifecycle integration fixture",
            impact=2, likelihood=2, risk_level=4, status="Ouvert",
        )
        db.add(risk)
        await db.flush()
        risk_id = risk.id

        status_event = RiskStatusEvent(
            risk_id=risk_id,
            from_status="Ouvert",
            to_status="En traitement",
            reason="Plan de traitement lancé",
            actor_id=user_id,
            source_kind="transition_api",
        )
        db.add(status_event)
        await db.flush()
        status_event_id = status_event.id

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    update(RiskStatusEvent)
                    .where(RiskStatusEvent.id == status_event_id)
                    .values(reason="Historique altéré")
                )

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    delete(RiskStatusEvent).where(RiskStatusEvent.id == status_event_id)
                )

        methodology = RiskMethodology(
            code=f"TEST-{token}", version="1", name="Test methodology",
            scale_definition={
                "impact": {"min": 1, "max": 5},
                "likelihood": {"min": 1, "max": 5},
            },
            scoring_rule={"type": "impact_x_likelihood"},
            status="active", created_by_id=user_id,
        )
        db.add(methodology)
        await db.flush()
        methodology_id = methodology.id

        residual = RiskAssessment(
            risk_id=risk_id, methodology_id=methodology_id,
            assessment_kind="residual", impact=1, likelihood=2, score=2,
            rationale="Residual test assessment", assessed_by_id=user_id,
        )
        db.add(residual)
        await db.flush()
        acceptance = RiskAcceptance(
            risk_id=risk_id,
            residual_assessment_id=residual.id,
            justification="Demande de proposition motivée",
            acceptance_status="proposed",
            proposed_by_id=user_id,
        )
        db.add(acceptance)
        await db.flush()
        acceptance_id = acceptance.id

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    update(RiskAcceptance)
                    .where(RiskAcceptance.id == acceptance_id)
                    .values(acceptance_status="approved")
                )

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    delete(RiskAcceptance).where(RiskAcceptance.id == acceptance_id)
                )

        first = RiskAssessment(
            risk_id=risk_id, methodology_id=methodology_id,
            assessment_kind="inherent", impact=2, likelihood=3, score=6,
            rationale="Initial test assessment", assessed_by_id=user_id,
        )
        db.add(first)
        await db.flush()
        first_id = first.id

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    update(RiskAssessment)
                    .where(RiskAssessment.id == first_id)
                    .values(score=7)
                )

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    update(RiskMethodology)
                    .where(RiskMethodology.id == methodology_id)
                    .values(name="Tampered published methodology")
                )

        replacement = RiskAssessment(
            risk_id=risk_id, methodology_id=methodology_id,
            assessment_kind="inherent", impact=4, likelihood=3, score=12,
            rationale="Replacement assessment", assessed_by_id=user_id,
            supersedes_assessment_id=first_id,
        )
        db.add(replacement)
        await db.flush()

        duplicate_replacement = RiskAssessment(
            risk_id=risk_id, methodology_id=methodology_id,
            assessment_kind="inherent", impact=5, likelihood=3, score=15,
            rationale="Concurrent replacement fixture", assessed_by_id=user_id,
            supersedes_assessment_id=first_id,
        )
        with pytest.raises(IntegrityError):
            async with db.begin_nested():
                db.add(duplicate_replacement)
                await db.flush()

        action = ActionItem(
            risk_id=risk_id,
            title="Treatment action integration fixture",
        )
        db.add(action)
        await db.flush()
        action_id = action.id

        proposal = RiskTreatmentDecision(
            risk_id=risk_id,
            strategy_code="MITIGATE",
            strategy_label="Mitigation",
            rationale="Integration proposal",
            decision_status="proposed",
            proposed_by_id=user_id,
        )
        db.add(proposal)
        await db.flush()
        proposal_id = proposal.id

        link = RiskTreatmentActionLink(
            decision_id=proposal_id,
            action_item_id=action_id,
        )
        db.add(link)
        await db.flush()
        link_id = link.id

        other_risk = Risk(
            ref=f"RL-OTHER-{token}", title="Other risk scope fixture",
            impact=1, likelihood=1, risk_level=1, status="Ouvert",
        )
        db.add(other_risk)
        await db.flush()
        other_risk_id = other_risk.id
        foreign_action = ActionItem(
            risk_id=other_risk_id,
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
                await db.execute(
                    update(RiskTreatmentDecision)
                    .where(RiskTreatmentDecision.id == proposal_id)
                    .values(rationale="Tampered proposal")
                )

        with pytest.raises(DBAPIError):
            async with db.begin_nested():
                await db.execute(
                    delete(RiskTreatmentActionLink).where(
                        RiskTreatmentActionLink.id == link_id
                    )
                )

        replacement_proposal = RiskTreatmentDecision(
            risk_id=risk_id,
            strategy_code="MITIGATE",
            strategy_label="Mitigation revised",
            rationale="Revised integration proposal",
            decision_status="proposed",
            proposed_by_id=user_id,
            supersedes_decision_id=proposal_id,
        )
        db.add(replacement_proposal)
        await db.flush()

        duplicate_proposal = RiskTreatmentDecision(
            risk_id=risk_id,
            strategy_code="MITIGATE",
            strategy_label="Duplicate replacement",
            rationale="Duplicate integration proposal",
            decision_status="proposed",
            proposed_by_id=user_id,
            supersedes_decision_id=proposal_id,
        )
        with pytest.raises(IntegrityError):
            async with db.begin_nested():
                db.add(duplicate_proposal)
                await db.flush()

        await transaction.rollback()
    await engine.dispose()
