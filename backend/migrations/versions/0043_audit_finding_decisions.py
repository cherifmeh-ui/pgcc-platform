"""Add immutable independent decisions for audit finding responses.

Revision ID: 0043_audit_finding_decisions
Revises: 0042_audit_finding_events
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0043_audit_finding_decisions"
down_revision = "0042_audit_finding_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_finding_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("response_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(length=30), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["audit_findings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["response_event_id"], ["audit_finding_events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "decision IN ('accepted', 'rejected', 'revision_requested')",
            name="ck_audit_finding_decisions_decision",
        ),
        sa.CheckConstraint("btrim(rationale) <> ''", name="ck_audit_finding_decisions_rationale_nonblank"),
    )
    op.create_index(
        "uq_audit_finding_decisions_response_event",
        "audit_finding_decisions",
        ["response_event_id"],
        unique=True,
    )
    op.create_index(
        "ix_audit_finding_decisions_finding_created",
        "audit_finding_decisions",
        ["finding_id", "created_at", "id"],
    )
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_finding_decision_mutation()
        RETURNS trigger AS $finding_decision$
        BEGIN
            RAISE EXCEPTION 'Audit finding decisions are append-only'
                USING ERRCODE = '55000';
        END;
        $finding_decision$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_finding_decisions_append_only
        BEFORE UPDATE OR DELETE ON audit_finding_decisions
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_finding_decision_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_finding_decisions_append_only ON audit_finding_decisions")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_finding_decision_mutation()")
    op.drop_index("ix_audit_finding_decisions_finding_created", table_name="audit_finding_decisions")
    op.drop_index("uq_audit_finding_decisions_response_event", table_name="audit_finding_decisions")
    op.drop_table("audit_finding_decisions")
