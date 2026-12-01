# backend/app/schemas/risk.py
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


class RiskResponse(BaseModel):
    id: UUID
    ref: str
    title: str
    description: Optional[str] = Field(default=None, max_length=10000)
    threat: Optional[str] = Field(default=None, max_length=5000)
    impact: int
    likelihood: int
    risk_level: int
    site: Optional[str] = Field(default=None, max_length=100)
    owner_id: Optional[UUID] = None
    status: Optional[str] = None
    treatment_plan: Optional[str] = Field(default=None, max_length=10000)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    model_config = {"from_attributes": True}


class RiskCreate(BaseModel):
    ref: str = Field(..., min_length=3, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    title: str = Field(..., min_length=3, max_length=500)
    description: Optional[str] = Field(default=None, max_length=10000)
    threat: Optional[str] = Field(default=None, max_length=5000)

    impact: int = Field(default=3, ge=1, le=5, strict=True)
    likelihood: int = Field(default=3, ge=1, le=5, strict=True)

    site: Optional[str] = Field(default=None, max_length=100)
    owner_id: Optional[UUID] = None
    # A risk is always created as open. Status changes use the audited lifecycle endpoint.
    status: str = Field(default="Ouvert", max_length=50, pattern=r"^Ouvert$")
    treatment_plan: Optional[str] = Field(default=None, max_length=10000)


class RiskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=3, max_length=500)
    description: Optional[str] = Field(default=None, max_length=10000)
    threat: Optional[str] = Field(default=None, max_length=5000)

    impact: Optional[int] = Field(default=None, ge=1, le=5, strict=True)
    likelihood: Optional[int] = Field(default=None, ge=1, le=5, strict=True)

    site: Optional[str] = Field(default=None, max_length=100)
    owner_id: Optional[UUID] = None
    status: Optional[str] = Field(default=None, max_length=50, pattern=r"^(Ouvert|En traitement|Traité|Accepté)$")
    treatment_plan: Optional[str] = Field(default=None, max_length=10000)
    status_change_reason: Optional[str] = Field(default=None, min_length=3, max_length=2000)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("Le titre du risque ne peut pas être vide.")
        return value

    @model_validator(mode="after")
    def reject_null_required_fields(self):
        for field_name in ("title", "impact", "likelihood", "status"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"Le champ {field_name} ne peut pas être nul.")
        return self