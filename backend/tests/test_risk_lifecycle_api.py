from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.api.v1.endpoints.risks import (
    create_risk_assessment, create_risk_methodology,
)
from app.schemas.risk_lifecycle import RiskAssessmentCreate, RiskMethodologyCreate


def methodology_payload():
    return RiskMethodologyCreate(
        code="CTF-MATRIX",
        version="draft-1",
        name="Matrice de test",
        scale_definition={
            "impact": {"min": 1, "max": 5},
            "likelihood": {"min": 1, "max": 5},
        },
        scoring_rule={"type": "impact_x_likelihood"},
    )


@pytest.mark.asyncio
async def test_methodology_creation_is_always_draft_and_audited_atomically(monkeypatch):
    from app.api.v1.endpoints import risks

    db = AsyncMock()
    db.add = MagicMock()
    async def flush():
        item = db.add.call_args.args[0]
        item.id = uuid4()
        item.created_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    db.flush.side_effect = flush
    audit = AsyncMock()
    monkeypatch.setattr(risks, "enqueue_audit_event", audit)
    user = MagicMock(id=uuid4(), email="rssi@example.invalid")

    result = await create_risk_methodology(
        methodology_payload(), MagicMock(), db, user
    )
    assert result.status == "draft"
    assert db.commit.await_count == 1
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["action"] == "CREATE_DRAFT"


@pytest.mark.asyncio
async def test_assessment_rejects_inactive_methodology():
    db = AsyncMock()
    risk_result = MagicMock()
    risk_result.scalar_one_or_none.return_value = MagicMock(ref="RISK-1")
    method_result = MagicMock()
    method_result.scalar_one_or_none.return_value = MagicMock(status="draft")
    db.execute.side_effect = [risk_result, method_result]

    with pytest.raises(HTTPException) as exc:
        await create_risk_assessment(
            uuid4(),
            RiskAssessmentCreate(
                methodology_id=uuid4(), assessment_kind="inherent",
                impact=3, likelihood=2, rationale="Évaluation de test",
            ),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )
    assert exc.value.status_code == 409
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


def test_methodology_schema_rejects_unknown_scoring_rule():
    from pydantic import ValidationError
    payload = methodology_payload().model_dump()
    payload["scoring_rule"] = {"type": "unvalidated_rule"}
    with pytest.raises(ValidationError):
        RiskMethodologyCreate(**payload)


def test_evidence_reference_requires_a_reference():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        RiskAssessmentCreate(
            methodology_id=uuid4(), assessment_kind="residual",
            impact=2, likelihood=2, rationale="Evidence-based assessment",
            source_kind="evidence_reference",
        )



@pytest.mark.asyncio
async def test_treatment_proposal_is_recorded_as_proposed_with_atomic_audit(monkeypatch):
    from app.api.v1.endpoints import risks
    from app.api.v1.endpoints.risks import create_risk_treatment_decision
    from app.schemas.risk_lifecycle import RiskTreatmentDecisionCreate

    db = AsyncMock()
    db.add = MagicMock()
    risk_result = MagicMock()
    risk_result.scalar_one_or_none.return_value = MagicMock(ref="RISK-TREAT-1")
    db.execute.return_value = risk_result

    async def flush():
        item = db.add.call_args.args[0]
        item.id = uuid4()
        from datetime import datetime, timezone
        item.proposed_at = datetime.now(timezone.utc)
    db.flush.side_effect = flush
    audit = AsyncMock()
    monkeypatch.setattr(risks, "enqueue_audit_event", audit)
    user = MagicMock(id=uuid4(), email="rssi@example.invalid")

    result = await create_risk_treatment_decision(
        uuid4(),
        RiskTreatmentDecisionCreate(
            strategy_code="MITIGATE",
            strategy_label="Réduction du risque",
            rationale="Proposition de traitement documentée",
        ),
        MagicMock(), db, user,
    )
    assert result.decision_status == "proposed"
    assert result.action_ids == []
    assert db.commit.await_count == 1
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["action"] == "PROPOSE_TREATMENT"


@pytest.mark.asyncio
async def test_treatment_proposal_rejects_action_from_another_risk():
    from app.api.v1.endpoints.risks import create_risk_treatment_decision
    from app.schemas.risk_lifecycle import RiskTreatmentDecisionCreate

    db = AsyncMock()
    db.add = MagicMock()
    risk_result = MagicMock()
    risk_result.scalar_one_or_none.return_value = MagicMock(ref="RISK-TREAT-2")
    action_result = MagicMock()
    action_result.scalars.return_value.all.return_value = []
    db.execute.side_effect = [risk_result, action_result]

    with pytest.raises(HTTPException) as exc:
        await create_risk_treatment_decision(
            uuid4(),
            RiskTreatmentDecisionCreate(
                strategy_code="MITIGATE",
                strategy_label="Réduction du risque",
                rationale="Proposition de traitement documentée",
                action_ids=[uuid4()],
            ),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )
    assert exc.value.status_code == 422
    db.add.assert_not_called()
    db.commit.assert_not_awaited()



def test_status_transition_schema_requires_reason_and_excludes_formal_acceptance():
    from pydantic import ValidationError
    from app.schemas.risk_lifecycle import RiskStatusTransitionCreate

    valid = RiskStatusTransitionCreate(
        target_status="En traitement",
        reason="Plan de traitement lancé",
    )
    assert valid.target_status == "En traitement"
    with pytest.raises(ValidationError):
        RiskStatusTransitionCreate(target_status="Accepté", reason="Décision")
    with pytest.raises(ValidationError):
        RiskStatusTransitionCreate(target_status="Traité", reason="  ")
