"""Add immutable audit report snapshots and append-only approval events.

Revision ID: 0047_audit_report_versions
Revises: 0046_audit_recommendations
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0047_audit_report_versions"
down_revision = "0046_audit_recommendations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_report_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("snapshot_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("version_number > 0", name="ck_audit_report_versions_number_positive"),
        sa.CheckConstraint("length(snapshot_sha256) = 64", name="ck_audit_report_versions_sha256_length"),
        sa.ForeignKeyConstraint(["engagement_id"], ["audit_engagements.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_audit_report_versions_engagement_number", "audit_report_versions", ["engagement_id", "version_number"], unique=True)
    op.create_index("ix_audit_report_versions_engagement_created", "audit_report_versions", ["engagement_id", "created_at"])

    op.create_table(
        "audit_report_version_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("report_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("sequence_number > 0", name="ck_audit_report_version_events_sequence_positive"),
        sa.CheckConstraint("status IN ('submitted_for_review', 'changes_requested', 'approved', 'rejected', 'archived')", name="ck_audit_report_version_events_status"),
        sa.CheckConstraint("btrim(comment) <> ''", name="ck_audit_report_version_events_comment_nonblank"),
        sa.ForeignKeyConstraint(["report_version_id"], ["audit_report_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_audit_report_version_events_version_sequence", "audit_report_version_events", ["report_version_id", "sequence_number"], unique=True)
    op.create_index("ix_audit_report_version_events_version_created", "audit_report_version_events", ["report_version_id", "created_at"])

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_report_version_mutation()
        RETURNS trigger AS $report$
        BEGIN
            RAISE EXCEPTION 'Audit report versions are immutable; create a new version'
                USING ERRCODE = '55000';
        END;
        $report$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_report_versions_immutable
        BEFORE UPDATE OR DELETE ON audit_report_versions
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_report_version_mutation();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_report_version_event_mutation()
        RETURNS trigger AS $report_event$
        BEGIN
            RAISE EXCEPTION 'Audit report version events are append-only'
                USING ERRCODE = '55000';
        END;
        $report_event$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_report_version_events_append_only
        BEFORE UPDATE OR DELETE ON audit_report_version_events
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_report_version_event_mutation();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_report_version_events_append_only ON audit_report_version_events")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_report_version_event_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_report_versions_immutable ON audit_report_versions")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_report_version_mutation()")
    op.drop_index("ix_audit_report_version_events_version_created", table_name="audit_report_version_events")
    op.drop_index("uq_audit_report_version_events_version_sequence", table_name="audit_report_version_events")
    op.drop_table("audit_report_version_events")
    op.drop_index("ix_audit_report_versions_engagement_created", table_name="audit_report_versions")
    op.drop_index("uq_audit_report_versions_engagement_number", table_name="audit_report_versions")
    op.drop_table("audit_report_versions")
