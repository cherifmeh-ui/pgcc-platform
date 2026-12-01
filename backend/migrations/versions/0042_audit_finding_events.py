"""Add append-only response events for audit findings.

Revision ID: 0042_audit_finding_events
Revises: 0041_audit_findings
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0042_audit_finding_events"
down_revision = "0041_audit_findings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_finding_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["audit_findings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "event_type IN ('management_response', 'contradictory_response')",
            name="ck_audit_finding_events_type",
        ),
        sa.CheckConstraint("btrim(content) <> ''", name="ck_audit_finding_events_content_nonblank"),
    )
    op.create_index(
        "ix_audit_finding_events_finding_created",
        "audit_finding_events",
        ["finding_id", "created_at", "id"],
    )
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_finding_event_mutation()
        RETURNS trigger AS $finding_event$
        BEGIN
            RAISE EXCEPTION 'Audit finding events are append-only'
                USING ERRCODE = '55000';
        END;
        $finding_event$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_finding_events_append_only
        BEFORE UPDATE OR DELETE ON audit_finding_events
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_finding_event_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_finding_events_append_only ON audit_finding_events")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_finding_event_mutation()")
    op.drop_index("ix_audit_finding_events_finding_created", table_name="audit_finding_events")
    op.drop_table("audit_finding_events")
