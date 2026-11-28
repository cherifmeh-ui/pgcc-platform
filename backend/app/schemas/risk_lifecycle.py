"""Validated API contracts for the versioned risk lifecycle."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskMethodologyCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    version: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=3, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    scale_definition: dict
    scoring_rule: dict

    @model_validator(mode="after")
    def validate_supported_scoring_contract(self):
        expected_scale = {
            "impact": {"min": 1, "max": 5},
            "likelihood": {"min": 1, "max": 5},
        }
        if self.scale_definition != expected_scale:
            raise ValueError(
                "Cette version de l'API ne prend en charge que les échelles impact/likelihood de 1 à 5."
            )
        if self.scoring_rule != {"type": "impact_x_likelihood"}:
            raise ValueError("Règle de calcul non prise en charge.")
        return self


class RiskMethodologyResponse(BaseModel):
    id: UUID
    code: str
    version: str
    name: str
    description: str | None
    scale_definition: dict
    scoring_rule: dict
    status: str
    created_by_id: UUID
    created_at: str

    model_config = ConfigDict(from_attributes=True)


class RiskAssessmentCreate(BaseModel):
    methodology_id: UUID
    assessment_kind: Literal["inherent", "residual"]
    impact: int = Field(ge=1, le=5, strict=True)
    likelihood: int = Field(ge=1, le=5, strict=True)
    rationale: str = Field(min_length=3, max_length=5000)
    supersedes_assessment_id: UUID | None = None
    source_kind: Literal["direct", "evidence_reference"] = "direct"
    source_reference: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_source_reference(self):
        if self.source_kind == "evidence_reference" and not (self.source_reference or "").strip():
            raise ValueError("Une référence de preuve est obligatoire pour ce type de source.")
        return self


class RiskAssessmentResponse(BaseModel):
    id: UUID
    risk_id: UUID
    methodology_id: UUID
    assessment_kind: str
    impact: int
    likelihood: int
    score: int
    rationale: str
    assessed_by_id: UUID
    assessed_at: str
    supersedes_assessment_id: UUID | None
    source_kind: str
    source_reference: str | None

    model_config = ConfigDict(from_attributes=True)



class RiskTreatmentDecisionCreate(BaseModel):
    strategy_code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    strategy_label: str = Field(min_length=3, max_length=255)
    scope: str | None = Field(default=None, max_length=5000)
    rationale: str = Field(min_length=3, max_length=5000)
    action_ids: list[UUID] = Field(default_factory=list, max_length=100)
    supersedes_decision_id: UUID | None = None
    source_reference: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_unique_actions(self):
        if len(self.action_ids) != len(set(self.action_ids)):
            raise ValueError("Une action ne peut être associée qu'une seule fois à la proposition.")
        return self


class RiskTreatmentDecisionResponse(BaseModel):
    id: UUID
    risk_id: UUID
    strategy_code: str
    strategy_label: str
    scope: str | None
    rationale: str
    decision_status: str
    proposed_by_id: UUID
    proposed_at: str
    supersedes_decision_id: UUID | None
    source_reference: str | None
    action_ids: list[UUID]

    model_config = ConfigDict(from_attributes=True)


class RiskStatusTransitionCreate(BaseModel):
    target_status: Literal["Ouvert", "En traitement", "Traité"]
    reason: str = Field(min_length=3, max_length=2000)

    @model_validator(mode="after")
    def validate_nonblank_reason(self):
        if not self.reason.strip():
            raise ValueError("Le motif de transition ne peut pas être vide.")
        return self


class RiskStatusEventResponse(BaseModel):
    id: UUID
    risk_id: UUID
    from_status: str
    to_status: str
    reason: str | None
    actor_id: UUID
    source_kind: str
    occurred_at: str

    model_config = ConfigDict(from_attributes=True)


class RiskAcceptanceCreate(BaseModel):
    residual_assessment_id: UUID
    justification: str = Field(min_length=3, max_length=5000)
    source_reference: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def validate_nonblank_justification(self):
        if not self.justification.strip():
            raise ValueError("La justification de la demande d'acceptation ne peut pas être vide.")
        return self


class RiskAcceptanceResponse(BaseModel):
    id: UUID
    risk_id: UUID
    residual_assessment_id: UUID
    justification: str
    acceptance_status: str
    proposed_by_id: UUID
    proposed_at: str
    source_reference: str | None

    model_config = ConfigDict(from_attributes=True)
