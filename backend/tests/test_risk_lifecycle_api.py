from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.api.v1.endpoints.risks import (
    create_risk_assessment, create_risk_methodology,
    transition_risk_status, list_risk_status_history, update_risk,
)
from app.schemas.risk_lifecycle import (
    RiskAssessmentCreate, RiskMethodologyCreate, RiskStatusTransitionCreate,
)
from app.schemas.risk import RiskUpdate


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


from datetime import datetime, timezone


def risk_fixture(status="Ouvert", treatment_plan=None):
    return MagicMock(
        id=uuid4(), ref="RISK-TRANSITION-1", title="Risque de test",
        description="Description", threat="Menace", impact=3, likelihood=2,
        risk_level=6, site="Tunis", owner_id=None, status=status,
        treatment_plan=treatment_plan,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_status_transition_writes_event_and_audit_atomically(monkeypatch):
    from app.api.v1.endpoints import risks

    db = AsyncMock()
    db.add = MagicMock()
    risk = risk_fixture(treatment_plan="Plan documenté")
    result = MagicMock()
    result.scalar_one_or_none.return_value = risk
    db.execute.return_value = result
    audit = AsyncMock()
    monkeypatch.setattr(risks, "enqueue_audit_event", audit)
    actor = MagicMock(id=uuid4(), email="rssi@example.invalid")

    response = await transition_risk_status(
        risk.id,
        RiskStatusTransitionCreate(
            target_status="En traitement", reason="Plan de traitement lancé",
        ),
        MagicMock(), db, actor,
    )

    event = db.add.call_args.args[0]
    assert response.status == "En traitement"
    assert event.from_status == "Ouvert"
    assert event.to_status == "En traitement"
    assert event.reason == "Plan de traitement lancé"
    assert event.actor_id == actor.id
    assert event.source_kind == "transition_api"
    db.flush.assert_awaited_once()
    db.commit.assert_awaited_once()
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["action"] == "TRANSITION"


@pytest.mark.asyncio
async def test_status_transition_rejects_same_status_and_missing_treatment_plan():
    db = AsyncMock()
    db.add = MagicMock()
    same_risk = risk_fixture(status="Ouvert")
    same_result = MagicMock()
    same_result.scalar_one_or_none.return_value = same_risk
    db.execute.return_value = same_result

    with pytest.raises(HTTPException) as same:
        await transition_risk_status(
            same_risk.id,
            RiskStatusTransitionCreate(target_status="Ouvert", reason="Motif valide"),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )
    assert same.value.status_code == 409
    db.add.assert_not_called()
    db.commit.assert_not_awaited()

    db.reset_mock()
    no_plan_risk = risk_fixture(status="Ouvert", treatment_plan=None)
    no_plan_result = MagicMock()
    no_plan_result.scalar_one_or_none.return_value = no_plan_risk
    db.execute.return_value = no_plan_result
    with pytest.raises(HTTPException) as missing_plan:
        await transition_risk_status(
            no_plan_risk.id,
            RiskStatusTransitionCreate(
                target_status="En traitement", reason="Motif valide",
            ),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )
    assert missing_plan.value.status_code == 422
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_legacy_status_update_records_provenance_without_breaking_contract(monkeypatch):
    from app.api.v1.endpoints import risks

    db = AsyncMock()
    db.add = MagicMock()
    risk = risk_fixture(status="Ouvert")
    result = MagicMock()
    result.scalar_one_or_none.return_value = risk
    db.execute.return_value = result
    audit = AsyncMock()
    monkeypatch.setattr(risks, "enqueue_audit_event", audit)
    actor = MagicMock(id=uuid4(), email="rssi@example.invalid")

    response = await update_risk(
        risk.id,
        RiskUpdate(
            status="Traité", treatment_plan="Plan exécuté",
            status_change_reason="Mesures réalisées et vérifiées",
        ),
        MagicMock(), db, actor,
    )

    event = db.add.call_args.args[0]
    assert response.status == "Traité"
    assert event.from_status == "Ouvert"
    assert event.to_status == "Traité"
    assert event.reason == "Mesures réalisées et vérifiées"
    assert event.source_kind == "legacy_api"
    db.commit.assert_awaited_once()
    audit.assert_awaited_once()


@pytest.mark.asyncio
async def test_acceptance_proposal_requires_same_risk_residual_assessment_and_audit(monkeypatch):
    from app.api.v1.endpoints import risks
    from app.api.v1.endpoints.risks import propose_risk_acceptance
    from app.schemas.risk_lifecycle import RiskAcceptanceCreate

    db = AsyncMock()
    db.add = MagicMock()
    risk = MagicMock(ref="RISK-ACCEPT-1")
    risk_result = MagicMock()
    risk_result.scalar_one_or_none.return_value = risk
    residual = MagicMock(id=uuid4())
    residual_result = MagicMock()
    residual_result.scalar_one_or_none.return_value = residual
    db.execute.side_effect = [risk_result, residual_result]
    audit = AsyncMock()
    monkeypatch.setattr(risks, "enqueue_audit_event", audit)
    actor = MagicMock(id=uuid4(), email="rssi@example.invalid")

    response = await propose_risk_acceptance(
        uuid4(),
        RiskAcceptanceCreate(
            residual_assessment_id=residual.id,
            justification="Risque résiduel soumis à décision de l'autorité",
        ),
        MagicMock(), db, actor,
    )

    item = db.add.call_args.args[0]
    assert response.acceptance_status == "proposed"
    assert item.residual_assessment_id == residual.id
    assert item.acceptance_status == "proposed"
    assert item.proposed_by_id == actor.id
    db.flush.assert_awaited_once()
    db.commit.assert_awaited_once()
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["action"] == "PROPOSE_ACCEPTANCE"


@pytest.mark.asyncio
async def test_acceptance_proposal_rejects_non_residual_or_foreign_assessment():
    from app.api.v1.endpoints.risks import propose_risk_acceptance
    from app.schemas.risk_lifecycle import RiskAcceptanceCreate

    db = AsyncMock()
    db.add = MagicMock()
    risk_result = MagicMock()
    risk_result.scalar_one_or_none.return_value = MagicMock(ref="RISK-ACCEPT-2")
    invalid_assessment = MagicMock()
    invalid_assessment.scalar_one_or_none.return_value = None
    db.execute.side_effect = [risk_result, invalid_assessment]

    with pytest.raises(HTTPException) as exc:
        await propose_risk_acceptance(
            uuid4(),
            RiskAcceptanceCreate(
                residual_assessment_id=uuid4(),
                justification="Demande motivée d'acceptation",
            ),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )
    assert exc.value.status_code == 422
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


def test_acceptance_proposal_schema_rejects_blank_justification():
    from pydantic import ValidationError
    from app.schemas.risk_lifecycle import RiskAcceptanceCreate

    with pytest.raises(ValidationError):
        RiskAcceptanceCreate(
            residual_assessment_id=uuid4(),
            justification="   ",
        )


def test_propose_acceptance_permission_is_admin_only():
    from app.utils.rbac import role_has_permission

    assert role_has_permission("admin", "risks", "propose_acceptance")
    assert not role_has_permission("executive", "risks", "propose_acceptance")
    assert not role_has_permission("auditor", "risks", "propose_acceptance")
    assert not role_has_permission("viewer", "risks", "propose_acceptance")



@pytest.mark.asyncio
async def test_status_transition_uses_row_lock_and_rejects_legacy_accepted_status():
    from sqlalchemy.dialects import postgresql

    db = AsyncMock()
    db.add = MagicMock()
    accepted_risk = risk_fixture(status="Accepté", treatment_plan="Plan historique")
    result = MagicMock()
    result.scalar_one_or_none.return_value = accepted_risk
    db.execute.return_value = result

    with pytest.raises(HTTPException) as exc:
        await transition_risk_status(
            accepted_risk.id,
            RiskStatusTransitionCreate(
                target_status="Ouvert", reason="Réexamen demandé",
            ),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )
    assert exc.value.status_code == 409
    statement = db.execute.call_args.args[0]
    assert statement._for_update_arg is not None
    assert "FOR UPDATE" in str(statement.compile(dialect=postgresql.dialect()))
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_status_history_returns_events_in_database_order():
    from datetime import datetime, timezone
    risk_id, actor_id = uuid4(), uuid4()
    event = MagicMock(
        id=uuid4(), risk_id=risk_id, from_status="Ouvert",
        to_status="En traitement", reason="Plan documenté",
        actor_id=actor_id, source_kind="transition_api",
        occurred_at=datetime(2026, 11, 28, tzinfo=timezone.utc),
    )
    exists = MagicMock()
    exists.scalar_one_or_none.return_value = risk_id
    rows = MagicMock()
    rows.scalars.return_value.all.return_value = [event]
    db = AsyncMock()
    db.execute.side_effect = [exists, rows]

    response = await list_risk_status_history(
        risk_id, db, MagicMock(id=actor_id),
    )
    assert len(response) == 1
    assert response[0].from_status == "Ouvert"
    assert response[0].to_status == "En traitement"
    assert response[0].source_kind == "transition_api"


def test_risk_status_transition_permission_is_admin_only():
    from app.utils.rbac import role_has_permission

    assert role_has_permission("admin", "risks", "update")
    for role in ("executive", "auditor", "viewer"):
        assert not role_has_permission(role, "risks", "update")


def test_transition_schema_rejects_whitespace_only_reason():
    from pydantic import ValidationError
    from app.schemas.risk_lifecycle import RiskStatusTransitionCreate

    with pytest.raises(ValidationError):
        RiskStatusTransitionCreate(target_status="Ouvert", reason="   ")



@pytest.mark.asyncio
async def test_status_transition_rolls_back_when_audit_enqueue_fails(monkeypatch):
    from app.api.v1.endpoints import risks

    db = AsyncMock()
    db.add = MagicMock()
    risk = risk_fixture(treatment_plan="Plan documenté")
    result = MagicMock()
    result.scalar_one_or_none.return_value = risk
    db.execute.return_value = result
    audit = AsyncMock(side_effect=RuntimeError("audit outbox unavailable"))
    monkeypatch.setattr(risks, "enqueue_audit_event", audit)

    with pytest.raises(RuntimeError, match="audit outbox unavailable"):
        await transition_risk_status(
            risk.id,
            RiskStatusTransitionCreate(
                target_status="En traitement", reason="Mesures démarrées",
            ),
            MagicMock(), db, MagicMock(id=uuid4(), email="rssi@example.invalid"),
        )

    db.flush.assert_awaited_once()
    audit.assert_awaited_once()
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()
