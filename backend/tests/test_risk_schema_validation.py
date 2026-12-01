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



@pytest.mark.parametrize("payload", [
    {"title": None},
    {"title": "   "},
    {"impact": None},
    {"likelihood": None},
    {"status": None},
])
def test_risk_update_rejects_null_or_blank_required_fields(payload):
    with pytest.raises(ValidationError):
        RiskUpdate(**payload)


def test_risk_update_allows_explicit_clearing_of_optional_fields():
    update = RiskUpdate(description=None, threat=None, owner_id=None, treatment_plan=None)

    assert update.model_dump(exclude_unset=True) == {
        "description": None,
        "threat": None,
        "owner_id": None,
        "treatment_plan": None,
    }
