"""Core entities for the business audit domain."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, String, Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class AuditProgram(Base):
    __tablename__ = "audit_programs"
    __table_args__ = (
        CheckConstraint("btrim(code) <> ''", name="ck_audit_programs_code_nonblank"),
        CheckConstraint("btrim(title) <> ''", name="ck_audit_programs_title_nonblank"),
        CheckConstraint(
            "period_end IS NULL OR period_start IS NULL OR period_end >= period_start",
            name="ck_audit_programs_period_order",
        ),
        CheckConstraint(
            "status IN ('draft', 'active', 'closed')",
            name="ck_audit_programs_status",
        ),
        Index("uq_audit_programs_code_ci", text("lower(btrim(code))"), unique=True),
        Index("ix_audit_programs_status_period", "status", "period_start"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    period_start = Column(Date, nullable=True)
    period_end = Column(Date, nullable=True)
    status = Column(String(20), nullable=False, default="draft", server_default="draft")
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=text("now()"))


class AuditEngagement(Base):
    __tablename__ = "audit_engagements"
    __table_args__ = (
        CheckConstraint("btrim(reference) <> ''", name="ck_audit_engagements_reference_nonblank"),
        CheckConstraint("btrim(title) <> ''", name="ck_audit_engagements_title_nonblank"),
        CheckConstraint(
            "planned_end IS NULL OR planned_start IS NULL OR planned_end >= planned_start",
            name="ck_audit_engagements_planned_period_order",
        ),
        CheckConstraint(
            "status IN ('draft', 'planned', 'in_progress', 'suspended', 'closed', 'cancelled')",
            name="ck_audit_engagements_status",
        ),
        Index("uq_audit_engagements_reference_ci", text("lower(btrim(reference))"), unique=True),
        Index("ix_audit_engagements_program_status", "program_id", "status"),
        Index("ix_audit_engagements_lead_auditor", "lead_auditor_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    program_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_programs.id", ondelete="RESTRICT"), nullable=True
    )
    reference = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    audit_type = Column(String(80), nullable=True)
    objectives = Column(Text, nullable=True)
    criteria = Column(Text, nullable=True)
    methodology = Column(Text, nullable=True)
    planned_start = Column(Date, nullable=True)
    planned_end = Column(Date, nullable=True)
    lead_auditor_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    status = Column(String(20), nullable=False, default="draft", server_default="draft")
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow, server_default=text("now()"))


class AuditScopeItem(Base):
    """A descriptive scope entry; typed business links are added with validated domain FKs."""
    __tablename__ = "audit_scope_items"
    __table_args__ = (
        CheckConstraint("btrim(item_type) <> ''", name="ck_audit_scope_items_type_nonblank"),
        CheckConstraint("btrim(description) <> ''", name="ck_audit_scope_items_description_nonblank"),
        Index("ix_audit_scope_items_engagement", "engagement_id"),
        Index(
            "uq_audit_scope_items_supersedes_once", "supersedes_scope_item_id",
            unique=True, postgresql_where=text("supersedes_scope_item_id IS NOT NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    engagement_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_engagements.id", ondelete="RESTRICT"), nullable=False
    )
    item_type = Column(String(80), nullable=False)
    target_reference = Column(String(255), nullable=True)
    description = Column(Text, nullable=False)
    justification = Column(Text, nullable=True)
    supersedes_scope_item_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_scope_items.id", ondelete="RESTRICT"), nullable=True
    )
    is_included = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditFinding(Base):
    """Immutable audit finding; lifecycle decisions are stored as separate events."""
    __tablename__ = "audit_findings"
    __table_args__ = (
        CheckConstraint("btrim(reference) <> ''", name="ck_audit_findings_reference_nonblank"),
        CheckConstraint("btrim(title) <> ''", name="ck_audit_findings_title_nonblank"),
        CheckConstraint("btrim(condition) <> ''", name="ck_audit_findings_condition_nonblank"),
        CheckConstraint(
            "severity IN ('low', 'moderate', 'high', 'critical')",
            name="ck_audit_findings_severity",
        ),
        Index(
            "uq_audit_findings_engagement_reference_ci",
            "engagement_id", text("lower(btrim(reference))"), unique=True,
        ),
        Index("ix_audit_findings_engagement_severity", "engagement_id", "severity"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    engagement_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_engagements.id", ondelete="RESTRICT"), nullable=False
    )
    reference = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    severity = Column(String(20), nullable=False)
    criteria = Column(Text, nullable=True)
    condition = Column(Text, nullable=False)
    cause = Column(Text, nullable=True)
    consequence = Column(Text, nullable=True)
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditFindingEvent(Base):
    """Append-only responses and challenges attached to an immutable finding."""
    __tablename__ = "audit_finding_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('management_response', 'contradictory_response')",
            name="ck_audit_finding_events_type",
        ),
        CheckConstraint("btrim(content) <> ''", name="ck_audit_finding_events_content_nonblank"),
        CheckConstraint("sequence_number > 0", name="ck_audit_finding_events_sequence_positive"),
        Index("ix_audit_finding_events_finding_created", "finding_id", "created_at", "id"),
        Index(
            "uq_audit_finding_events_finding_sequence",
            "finding_id",
            "sequence_number",
            unique=True,
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    finding_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_findings.id", ondelete="RESTRICT"), nullable=False
    )
    event_type = Column(String(30), nullable=False)
    sequence_number = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditFindingDecision(Base):
    """Immutable independent decision on a specific response event."""
    __tablename__ = "audit_finding_decisions"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('accepted', 'rejected', 'revision_requested')",
            name="ck_audit_finding_decisions_decision",
        ),
        CheckConstraint(
            "btrim(rationale) <> ''",
            name="ck_audit_finding_decisions_rationale_nonblank",
        ),
        Index(
            "uq_audit_finding_decisions_response_event",
            "response_event_id",
            unique=True,
        ),
        Index(
            "ix_audit_finding_decisions_finding_created",
            "finding_id",
            "created_at",
            "id",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    finding_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_findings.id", ondelete="RESTRICT"), nullable=False
    )
    response_event_id = Column(
        UUID(as_uuid=True),
        ForeignKey("audit_finding_events.id", ondelete="RESTRICT"),
        nullable=False,
    )
    decision = Column(String(30), nullable=False)
    rationale = Column(Text, nullable=False)
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()")
    )



class AuditRecommendation(Base):
    """Immutable recommendation linked to a finding and optional risk/action treatment."""
    __tablename__ = "audit_recommendations"
    __table_args__ = (
        CheckConstraint("btrim(reference) <> ''", name="ck_audit_recommendations_reference_nonblank"),
        CheckConstraint("btrim(title) <> ''", name="ck_audit_recommendations_title_nonblank"),
        CheckConstraint("btrim(description) <> ''", name="ck_audit_recommendations_description_nonblank"),
        CheckConstraint(
            "priority IN ('low', 'moderate', 'high', 'critical')",
            name="ck_audit_recommendations_priority",
        ),
        Index(
            "uq_audit_recommendations_finding_reference_ci",
            "finding_id", text("lower(btrim(reference))"), unique=True,
        ),
        Index("ix_audit_recommendations_owner_due", "owner_id", "due_date"),
        Index("ix_audit_recommendations_risk", "risk_id"),
        Index("ix_audit_recommendations_action", "action_item_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    finding_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_findings.id", ondelete="RESTRICT"), nullable=False
    )
    reference = Column(String(50), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    priority = Column(String(20), nullable=False)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    due_date = Column(Date, nullable=True)
    risk_id = Column(UUID(as_uuid=True), ForeignKey("risks.id", ondelete="RESTRICT"), nullable=True)
    action_item_id = Column(
        UUID(as_uuid=True), ForeignKey("action_items.id", ondelete="RESTRICT"), nullable=True
    )
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditRecommendationEvent(Base):
    """Append-only recommendation lifecycle history with monotonic per-item ordering."""
    __tablename__ = "audit_recommendation_events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('accepted', 'rejected', 'in_progress', 'implemented', 'verified', 'closed', 'reopened')",
            name="ck_audit_recommendation_events_status",
        ),
        CheckConstraint("sequence_number > 0", name="ck_audit_recommendation_events_sequence_positive"),
        CheckConstraint("btrim(comment) <> ''", name="ck_audit_recommendation_events_comment_nonblank"),
        Index(
            "uq_audit_recommendation_events_recommendation_sequence",
            "recommendation_id", "sequence_number", unique=True,
        ),
        Index("ix_audit_recommendation_events_recommendation_created", "recommendation_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recommendation_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_recommendations.id", ondelete="RESTRICT"), nullable=False
    )
    sequence_number = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False)
    comment = Column(Text, nullable=False)
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditReportVersion(Base):
    """Immutable, content-addressed snapshot of a consolidated audit report."""
    __tablename__ = "audit_report_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="ck_audit_report_versions_number_positive"),
        CheckConstraint("length(snapshot_sha256) = 64", name="ck_audit_report_versions_sha256_length"),
        Index("uq_audit_report_versions_engagement_number", "engagement_id", "version_number", unique=True),
        Index("ix_audit_report_versions_engagement_created", "engagement_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    engagement_id = Column(UUID(as_uuid=True), ForeignKey("audit_engagements.id", ondelete="RESTRICT"), nullable=False)
    version_number = Column(Integer, nullable=False)
    snapshot = Column(JSONB, nullable=False)
    snapshot_sha256 = Column(String(64), nullable=False)
    created_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditReportVersionEvent(Base):
    """Append-only review, approval and archival events for an immutable report snapshot."""
    __tablename__ = "audit_report_version_events"
    __table_args__ = (
        CheckConstraint("sequence_number > 0", name="ck_audit_report_version_events_sequence_positive"),
        CheckConstraint("status IN ('submitted_for_review', 'changes_requested', 'approved', 'rejected', 'archived')", name="ck_audit_report_version_events_status"),
        CheckConstraint("btrim(comment) <> ''", name="ck_audit_report_version_events_comment_nonblank"),
        Index("uq_audit_report_version_events_version_sequence", "report_version_id", "sequence_number", unique=True),
        Index("ix_audit_report_version_events_version_created", "report_version_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_version_id = Column(UUID(as_uuid=True), ForeignKey("audit_report_versions.id", ondelete="RESTRICT"), nullable=False)
    sequence_number = Column(Integer, nullable=False)
    status = Column(String(30), nullable=False)
    comment = Column(Text, nullable=False)
    created_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditEvidenceLink(Base):
    """Immutable association between a controlled document and an audit record."""
    __tablename__ = "audit_evidence_links"
    __table_args__ = (
        CheckConstraint(
            "finding_id IS NULL OR recommendation_id IS NULL",
            name="ck_audit_evidence_links_single_target",
        ),
        CheckConstraint("btrim(rationale) <> ''", name="ck_audit_evidence_links_rationale_nonblank"),
        CheckConstraint("length(file_sha256) = 64", name="ck_audit_evidence_links_sha256_length"),
        Index(
            "uq_audit_evidence_links_finding",
            "document_id", "engagement_id", "finding_id",
            unique=True, postgresql_where=text("finding_id IS NOT NULL"),
        ),
        Index(
            "uq_audit_evidence_links_recommendation",
            "document_id", "engagement_id", "recommendation_id",
            unique=True, postgresql_where=text("recommendation_id IS NOT NULL"),
        ),
        Index(
            "uq_audit_evidence_links_engagement",
            "document_id", "engagement_id",
            unique=True,
            postgresql_where=text("finding_id IS NULL AND recommendation_id IS NULL"),
        ),
        Index("ix_audit_evidence_links_engagement", "engagement_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    engagement_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_engagements.id", ondelete="RESTRICT"), nullable=False
    )
    document_id = Column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False
    )
    file_sha256 = Column(String(64), nullable=False)
    finding_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_findings.id", ondelete="RESTRICT"), nullable=True
    )
    recommendation_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_recommendations.id", ondelete="RESTRICT"), nullable=True
    )
    rationale = Column(Text, nullable=False)
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))


class AuditEvidenceLinkEvent(Base):
    """Append-only history for linking and revoking audit evidence."""
    __tablename__ = "audit_evidence_link_events"
    __table_args__ = (
        CheckConstraint("sequence_number > 0", name="ck_audit_evidence_link_events_sequence_positive"),
        CheckConstraint("status IN ('linked', 'revoked')", name="ck_audit_evidence_link_events_status"),
        CheckConstraint("btrim(comment) <> ''", name="ck_audit_evidence_link_events_comment_nonblank"),
        Index(
            "uq_audit_evidence_link_events_sequence",
            "evidence_link_id", "sequence_number", unique=True,
        ),
        Index("ix_audit_evidence_link_events_created", "evidence_link_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    evidence_link_id = Column(
        UUID(as_uuid=True), ForeignKey("audit_evidence_links.id", ondelete="RESTRICT"), nullable=False
    )
    sequence_number = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False)
    comment = Column(Text, nullable=False)
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=text("now()"))
