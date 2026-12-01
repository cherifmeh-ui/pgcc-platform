"""Pydantic contracts for the initial audit domain."""
from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AuditProgramCreate(BaseModel):
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    title: str = Field(min_length=3, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    period_start: date | None = None
    period_end: date | None = None

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_start and self.period_end and self.period_end < self.period_start:
            raise ValueError("La date de fin du programme doit être postérieure ou égale à la date de début.")
        return self


class AuditProgramResponse(BaseModel):
    id: UUID
    code: str
    title: str
    description: str | None
    period_start: date | None
    period_end: date | None
    status: str
    created_by_id: UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditEngagementCreate(BaseModel):
    program_id: UUID | None = None
    reference: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    title: str = Field(min_length=3, max_length=255)
    audit_type: str | None = Field(default=None, min_length=2, max_length=80)
    objectives: str | None = Field(default=None, max_length=10000)
    criteria: str | None = Field(default=None, max_length=10000)
    methodology: str | None = Field(default=None, max_length=10000)
    planned_start: date | None = None
    planned_end: date | None = None
    lead_auditor_id: UUID | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.planned_start and self.planned_end and self.planned_end < self.planned_start:
            raise ValueError("La date de fin prévisionnelle doit être postérieure ou égale à la date de début.")
        return self


class AuditEngagementResponse(BaseModel):
    id: UUID
    program_id: UUID | None
    reference: str
    title: str
    audit_type: str | None
    objectives: str | None
    criteria: str | None
    methodology: str | None
    planned_start: date | None
    planned_end: date | None
    lead_auditor_id: UUID | None
    created_by_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditScopeItemCreate(BaseModel):
    item_type: str = Field(min_length=2, max_length=80)
    target_reference: str | None = Field(default=None, max_length=255)
    description: str = Field(min_length=3, max_length=10000)
    justification: str | None = Field(default=None, max_length=5000)
    supersedes_scope_item_id: UUID | None = None
    is_included: bool = True

    @model_validator(mode="after")
    def validate_text(self):
        if not self.item_type.strip() or not self.description.strip():
            raise ValueError("Le type et la description du périmètre sont obligatoires.")
        if self.target_reference is not None and not self.target_reference.strip():
            raise ValueError("La référence cible ne peut pas être vide.")
        return self


class AuditScopeItemResponse(BaseModel):
    id: UUID
    engagement_id: UUID
    item_type: str
    target_reference: str | None
    description: str
    justification: str | None
    supersedes_scope_item_id: UUID | None
    is_included: bool
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditFindingCreate(BaseModel):
    reference: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    title: str = Field(min_length=3, max_length=255)
    severity: str = Field(pattern=r"^(low|moderate|high|critical)$")
    criteria: str | None = Field(default=None, max_length=10000)
    condition: str = Field(min_length=3, max_length=20000)
    cause: str | None = Field(default=None, max_length=10000)
    consequence: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def validate_required_text(self):
        for field_name in ("reference", "title", "condition"):
            value = getattr(self, field_name)
            if not value.strip():
                raise ValueError(f"Le champ {field_name} ne peut pas être vide.")
        return self


class AuditFindingResponse(BaseModel):
    id: UUID
    engagement_id: UUID
    reference: str
    title: str
    severity: str
    criteria: str | None
    condition: str
    cause: str | None
    consequence: str | None
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditFindingEventCreate(BaseModel):
    event_type: str = Field(pattern=r"^(management_response|contradictory_response)$")
    content: str = Field(min_length=3, max_length=20000)

    @model_validator(mode="after")
    def validate_content(self):
        if not self.content.strip():
            raise ValueError("Le contenu de la réponse ne peut pas être vide.")
        return self


class AuditFindingEventResponse(BaseModel):
    id: UUID
    finding_id: UUID
    event_type: str
    sequence_number: int
    content: str
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditFindingDecisionCreate(BaseModel):
    response_event_id: UUID
    decision: str = Field(pattern=r"^(accepted|rejected|revision_requested)$")
    rationale: str = Field(min_length=3, max_length=20000)

    @model_validator(mode="after")
    def validate_rationale(self):
        if not self.rationale.strip():
            raise ValueError("Le motif de décision ne peut pas être vide.")
        return self


class AuditFindingDecisionResponse(BaseModel):
    id: UUID
    finding_id: UUID
    response_event_id: UUID
    decision: str
    rationale: str
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditRecommendationCreate(BaseModel):
    reference: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=3, max_length=20000)
    priority: str = Field(pattern=r"^(low|moderate|high|critical)$")
    owner_id: UUID | None = None
    due_date: date | None = None
    risk_id: UUID | None = None
    action_item_id: UUID | None = None

    @model_validator(mode="after")
    def validate_text(self):
        for field_name in ("reference", "title", "description"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"Le champ {field_name} ne peut pas être vide.")
        if self.action_item_id is not None and self.risk_id is None:
            raise ValueError("Un risque doit être associé lorsqu'une action corrective est liée.")
        return self


class AuditRecommendationResponse(BaseModel):
    id: UUID
    finding_id: UUID
    reference: str
    title: str
    description: str
    priority: str
    owner_id: UUID | None
    due_date: date | None
    risk_id: UUID | None
    action_item_id: UUID | None
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditRecommendationEventCreate(BaseModel):
    status: str = Field(pattern=r"^(accepted|rejected|in_progress|implemented|verified|closed|reopened)$")
    comment: str = Field(min_length=3, max_length=20000)

    @model_validator(mode="after")
    def validate_comment(self):
        if not self.comment.strip():
            raise ValueError("Le commentaire de suivi ne peut pas être vide.")
        return self


class AuditRecommendationEventResponse(BaseModel):
    id: UUID
    recommendation_id: UUID
    sequence_number: int
    status: str
    comment: str
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditRecommendationReportResponse(AuditRecommendationResponse):
    events: list[AuditRecommendationEventResponse] = Field(default_factory=list)


class AuditFindingReportResponse(AuditFindingResponse):
    events: list[AuditFindingEventResponse] = Field(default_factory=list)
    decisions: list[AuditFindingDecisionResponse] = Field(default_factory=list)
    recommendations: list[AuditRecommendationReportResponse] = Field(default_factory=list)


class AuditEngagementReportSummary(BaseModel):
    findings_total: int
    findings_by_severity: dict[str, int]
    recommendations_total: int
    recommendations_by_status: dict[str, int]
    overdue_recommendations: int
    evidence_links_total: int = 0


class AuditEngagementReportResponse(BaseModel):
    generated_at: datetime
    engagement: AuditEngagementResponse
    scope_items: list[AuditScopeItemResponse]
    findings: list[AuditFindingReportResponse]
    evidence_links: list["AuditEvidenceLinkReportResponse"] = Field(default_factory=list)
    summary: AuditEngagementReportSummary


class AuditReportVersionResponse(BaseModel):
    id: UUID
    engagement_id: UUID
    version_number: int
    snapshot: dict
    snapshot_sha256: str
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditReportVersionEventCreate(BaseModel):
    status: str = Field(pattern=r"^(submitted_for_review|changes_requested|approved|rejected|archived)$")
    comment: str = Field(min_length=3, max_length=20000)

    @model_validator(mode="after")
    def validate_comment(self):
        if not self.comment.strip():
            raise ValueError("Le commentaire de revue ne peut pas être vide.")
        return self


class AuditReportVersionEventResponse(BaseModel):
    id: UUID
    report_version_id: UUID
    sequence_number: int
    status: str
    comment: str
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditReportVersionDetailResponse(AuditReportVersionResponse):
    integrity_valid: bool


class AuditEvidenceLinkCreate(BaseModel):
    document_id: UUID
    finding_id: UUID | None = None
    recommendation_id: UUID | None = None
    rationale: str = Field(min_length=3, max_length=10000)

    @model_validator(mode="after")
    def validate_target_and_rationale(self):
        if self.finding_id is not None and self.recommendation_id is not None:
            raise ValueError("Une preuve ne peut être rattachée qu'à un constat ou à une recommandation.")
        if not self.rationale.strip():
            raise ValueError("La justification du rattachement ne peut pas être vide.")
        return self


class AuditEvidenceLinkResponse(BaseModel):
    id: UUID
    engagement_id: UUID
    document_id: UUID
    finding_id: UUID | None
    recommendation_id: UUID | None
    rationale: str
    created_by_id: UUID
    created_at: datetime
    document_title: str
    filename: str
    doc_type: str
    file_sha256: str
    document_integrity_valid: bool
    current_status: str


class AuditEvidenceLinkEventCreate(BaseModel):
    status: str = Field(pattern=r"^(linked|revoked)$")
    comment: str = Field(min_length=3, max_length=10000)

    @model_validator(mode="after")
    def validate_comment(self):
        if not self.comment.strip():
            raise ValueError("Le commentaire de traçabilité ne peut pas être vide.")
        return self


class AuditEvidenceLinkEventResponse(BaseModel):
    id: UUID
    evidence_link_id: UUID
    sequence_number: int
    status: str
    comment: str
    created_by_id: UUID
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class AuditEvidenceLinkReportResponse(AuditEvidenceLinkResponse):
    events: list[AuditEvidenceLinkEventResponse] = Field(default_factory=list)


AuditEngagementReportResponse.model_rebuild()
