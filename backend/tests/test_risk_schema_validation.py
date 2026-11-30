import pytest
from pydantic import ValidationError

from app.schemas.risk import RiskCreate, RiskUpdate


def test_risk_create_rejects_boolean_rating():
    with pytest.raises(ValidationError):
        RiskCreate(ref="RISK-001", title="Test risk", impact=True)


def test_risk_update_rejects_boolean_rating():
    with pytest.raises(ValidationError):
        RiskUpdate(likelihood=False)


def test_risk_creation_is_always_open():
    risk = RiskCreate(ref="RISK-002", title="New risk")
    assert risk.status == "Ouvert"


def test_risk_creation_rejects_non_open_initial_status():
    with pytest.raises(ValidationError):
        RiskCreate(ref="RISK-003", title="Accepted risk", status="Accepté")
    with pytest.raises(ValidationError):
        RiskCreate(ref="RISK-004", title="Treated risk", status="Traité")
