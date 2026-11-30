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


def test_risk_creation_rejects_formal_acceptance_status():
    with pytest.raises(ValidationError):
        RiskCreate(ref="RISK-003", title="Accepted risk", status="Accepté")


def test_treated_risk_cannot_be_created_outside_lifecycle():
    with pytest.raises(ValidationError, match="status"):
        RiskCreate(ref="RISK-004", title="Treated risk", status="Traité")
