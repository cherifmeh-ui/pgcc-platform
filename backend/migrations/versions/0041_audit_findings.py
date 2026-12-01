"""Add immutable audit findings.

Revision ID: 0041_audit_findings
Revises: 0040_audit_core
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0041_audit_findings"
down_revision = "0040_audit_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_findings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reference", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("criteria", sa.Text(), nullable=True),
        sa.Column("condition", sa.Text(), nullable=False),
        sa.Column("cause", sa.Text(), nullable=True),
        sa.Column("consequence", sa.Text(), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["engagement_id"], ["audit_engagements.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("btrim(reference) <> ''", name="ck_audit_findings_reference_nonblank"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_audit_findings_title_nonblank"),
        sa.CheckConstraint("btrim(condition) <> ''", name="ck_audit_findings_condition_nonblank"),
        sa.CheckConstraint(
            "severity IN ('low', 'moderate', 'high', 'critical')",
            name="ck_audit_findings_severity",
        ),
    )
    op.create_index(
        "uq_audit_findings_engagement_reference_ci",
        "audit_findings",
        ["engagement_id", sa.text("lower(btrim(reference))")],
        unique=True,
    )
    op.create_index(
        "ix_audit_findings_engagement_severity",
        "audit_findings",
        ["engagement_id", "severity"],
    )
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_finding_mutation()
        RETURNS trigger AS $audit_finding$
        BEGIN
            RAISE EXCEPTION 'Audit findings are immutable; record a separate lifecycle event'
                USING ERRCODE = '55000';
        END;
        $audit_finding$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_findings_append_only
        BEFORE UPDATE OR DELETE ON audit_findings
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_finding_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_findings_append_only ON audit_findings")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_finding_mutation()")
    op.drop_index("ix_audit_findings_engagement_severity", table_name="audit_findings")
    op.drop_index("uq_audit_findings_engagement_reference_ci", table_name="audit_findings")
    op.drop_table("audit_findings")
