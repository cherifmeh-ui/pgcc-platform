"""Versioned risk methodologies and immutable point-in-time assessments."""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class RiskMethodology(Base):
    __tablename__ = "risk_methodologies"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_risk_methodologies_code_version"),
        CheckConstraint(
            "status IN ('draft', 'active', 'retired')",
            name="ck_risk_methodologies_status",
        ),
        CheckConstraint("btrim(code) <> ''", name="ck_risk_methodologies_code_nonblank"),
        CheckConstraint("btrim(name) <> ''", name="ck_risk_methodologies_name_nonblank"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code = Column(String(50), nullable=False)
    version = Column(String(30), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    scale_definition = Column(JSONB, nullable=False)
    scoring_rule = Column(JSONB, nullable=False)
    status = Column(String(20), nullable=False, default="draft", server_default="draft")
    created_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        CheckConstraint(
            "assessment_kind IN ('inherent', 'residual')",
            name="ck_risk_assessments_kind",
        ),
        CheckConstraint("impact BETWEEN 1 AND 5", name="ck_risk_assessments_impact_range"),
        CheckConstraint(
            "likelihood BETWEEN 1 AND 5",
            name="ck_risk_assessments_likelihood_range",
        ),
        CheckConstraint(
            "score BETWEEN 1 AND 25 AND score = impact * likelihood",
            name="ck_risk_assessments_score_consistency",
        ),
        CheckConstraint("btrim(rationale) <> ''", name="ck_risk_assessments_rationale_nonblank"),
        Index("ix_risk_assessments_risk_assessed_at", "risk_id", "assessed_at"),
        Index("ix_risk_assessments_methodology_id", "methodology_id"),
        Index(
            "uq_risk_assessment_supersedes_once",
            "supersedes_assessment_id",
            unique=True,
            postgresql_where=text("supersedes_assessment_id IS NOT NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    risk_id = Column(
        UUID(as_uuid=True), ForeignKey("risks.id", ondelete="RESTRICT"), nullable=False
    )
    methodology_id = Column(
        UUID(as_uuid=True),
        ForeignKey("risk_methodologies.id", ondelete="RESTRICT"),
        nullable=False,
    )
    assessment_kind = Column(String(20), nullable=False)
    impact = Column(Integer, nullable=False)
    likelihood = Column(Integer, nullable=False)
    score = Column(Integer, nullable=False)
    rationale = Column(Text, nullable=False)
    assessed_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    assessed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    supersedes_assessment_id = Column(
        UUID(as_uuid=True),
        ForeignKey("risk_assessments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    source_kind = Column(String(30), nullable=False, default="direct", server_default="direct")
    source_reference = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)



class RiskTreatmentDecision(Base):
    """Immutable proposal record; approval semantics remain a separate governance step."""
    __tablename__ = "risk_treatment_decisions"
    __table_args__ = (
        CheckConstraint(
            "decision_status = 'proposed'",
            name="ck_risk_treatment_decisions_proposed_only",
        ),
        CheckConstraint(
            "btrim(strategy_code) <> ''",
            name="ck_risk_treatment_decisions_strategy_code_nonblank",
        ),
        CheckConstraint(
            "btrim(strategy_label) <> ''",
            name="ck_risk_treatment_decisions_strategy_label_nonblank",
        ),
        CheckConstraint(
            "btrim(rationale) <> ''",
            name="ck_risk_treatment_decisions_rationale_nonblank",
        ),
        Index("ix_risk_treatment_decisions_risk_proposed_at", "risk_id", "proposed_at"),
        Index(
            "uq_risk_treatment_decision_supersedes_once",
            "supersedes_decision_id",
            unique=True,
            postgresql_where=text("supersedes_decision_id IS NOT NULL"),
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    risk_id = Column(
        UUID(as_uuid=True), ForeignKey("risks.id", ondelete="RESTRICT"), nullable=False
    )
    strategy_code = Column(String(50), nullable=False)
    strategy_label = Column(String(255), nullable=False)
    scope = Column(Text, nullable=True)
    rationale = Column(Text, nullable=False)
    decision_status = Column(
        String(20), nullable=False, default="proposed", server_default="proposed"
    )
    proposed_by_id = Column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    proposed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    supersedes_decision_id = Column(
        UUID(as_uuid=True),
        ForeignKey("risk_treatment_decisions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    source_reference = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class RiskTreatmentActionLink(Base):
    __tablename__ = "risk_treatment_action_links"
    __table_args__ = (
        UniqueConstraint(
            "decision_id", "action_item_id",
            name="uq_risk_treatment_action_links_decision_action",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    decision_id = Column(
        UUID(as_uuid=True),
        ForeignKey("risk_treatment_decisions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    action_item_id = Column(
        UUID(as_uuid=True), ForeignKey("action_items.id", ondelete="RESTRICT"), nullable=False
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class RiskStatusEvent(Base):
    """Append-only record of a risk status change."""
    __tablename__ = "risk_status_events"
    __table_args__ = (
        CheckConstraint(
            "source_kind IN ('legacy_api', 'transition_api')",
            name="ck_risk_status_events_source_kind",
        ),
        CheckConstraint("btrim(from_status) <> ''", name="ck_risk_status_events_from_status_nonblank"),
        CheckConstraint("btrim(to_status) <> ''", name="ck_risk_status_events_to_status_nonblank"),
        Index("ix_risk_status_events_risk_occurred_at", "risk_id", "occurred_at", "id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    risk_id = Column(UUID(as_uuid=True), ForeignKey("risks.id", ondelete="RESTRICT"), nullable=False)
    from_status = Column(String(50), nullable=False)
    to_status = Column(String(50), nullable=False)
    reason = Column(Text, nullable=True)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    source_kind = Column(String(30), nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class RiskAcceptance(Base):
    """Append-only proposal to accept a residual risk; never an approval."""
    __tablename__ = "risk_acceptances"
    __table_args__ = (
        CheckConstraint("acceptance_status = 'proposed'", name="ck_risk_acceptances_proposed_only"),
        CheckConstraint("btrim(justification) <> ''", name="ck_risk_acceptances_justification_nonblank"),
        Index("ix_risk_acceptances_risk_proposed_at", "risk_id", "proposed_at"),
        Index("ix_risk_acceptances_residual_assessment", "residual_assessment_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    risk_id = Column(UUID(as_uuid=True), ForeignKey("risks.id", ondelete="RESTRICT"), nullable=False)
    residual_assessment_id = Column(
        UUID(as_uuid=True), ForeignKey("risk_assessments.id", ondelete="RESTRICT"), nullable=False
    )
    justification = Column(Text, nullable=False)
    acceptance_status = Column(String(20), nullable=False, default="proposed", server_default="proposed")
    proposed_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    proposed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    source_reference = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
