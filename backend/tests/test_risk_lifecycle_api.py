undefinedfrom unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.risks import create_risk_treatment_decision
from app.schemas.risk_lifecycle import RiskTreatmentDecisionCreate


@pytest.mark.asyncio
async def test_treatment_proposal_is_recorded_as_proposed_with_atomic_audit(monkeypatch):
    from app.api.v1.endpoints import risks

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
    db = AsyncMock()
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
