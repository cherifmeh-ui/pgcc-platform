"""Add immutable links from audit records to controlled documents.

Revision ID: 0048_audit_evidence_links
Revises: 0047_audit_report_versions
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0048_audit_evidence_links"
down_revision = "0047_audit_report_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_evidence_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "finding_id IS NULL OR recommendation_id IS NULL",
            name="ck_audit_evidence_links_single_target",
        ),
        sa.CheckConstraint(
            "btrim(rationale) <> ''",
            name="ck_audit_evidence_links_rationale_nonblank",
        ),
        sa.CheckConstraint(
            "length(file_sha256) = 64",
            name="ck_audit_evidence_links_sha256_length",
        ),
        sa.ForeignKeyConstraint(["engagement_id"], ["audit_engagements.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["finding_id"], ["audit_findings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recommendation_id"], ["audit_recommendations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_audit_evidence_links_finding", "audit_evidence_links",
        ["document_id", "engagement_id", "finding_id"], unique=True,
        postgresql_where=sa.text("finding_id IS NOT NULL"),
    )
    op.create_index(
        "uq_audit_evidence_links_recommendation", "audit_evidence_links",
        ["document_id", "engagement_id", "recommendation_id"], unique=True,
        postgresql_where=sa.text("recommendation_id IS NOT NULL"),
    )
    op.create_index(
        "uq_audit_evidence_links_engagement", "audit_evidence_links",
        ["document_id", "engagement_id"], unique=True,
        postgresql_where=sa.text("finding_id IS NULL AND recommendation_id IS NULL"),
    )
    op.create_index(
        "ix_audit_evidence_links_engagement", "audit_evidence_links",
        ["engagement_id", "created_at"],
    )

    op.create_table(
        "audit_evidence_link_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evidence_link_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "sequence_number > 0",
            name="ck_audit_evidence_link_events_sequence_positive",
        ),
        sa.CheckConstraint(
            "status IN ('linked', 'revoked')",
            name="ck_audit_evidence_link_events_status",
        ),
        sa.CheckConstraint(
            "btrim(comment) <> ''",
            name="ck_audit_evidence_link_events_comment_nonblank",
        ),
        sa.ForeignKeyConstraint(["evidence_link_id"], ["audit_evidence_links.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_audit_evidence_link_events_sequence", "audit_evidence_link_events",
        ["evidence_link_id", "sequence_number"], unique=True,
    )
    op.create_index(
        "ix_audit_evidence_link_events_created", "audit_evidence_link_events",
        ["evidence_link_id", "created_at"],
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_validate_audit_evidence_link_target()
        RETURNS trigger AS $evidence_target$
        DECLARE target_engagement_id uuid;
        BEGIN
            IF NEW.finding_id IS NOT NULL THEN
                SELECT engagement_id INTO target_engagement_id
                FROM audit_findings WHERE id = NEW.finding_id;
                IF target_engagement_id IS NULL OR target_engagement_id IS DISTINCT FROM NEW.engagement_id THEN
                    RAISE EXCEPTION 'Evidence finding must belong to the linked engagement'
                        USING ERRCODE = '23514';
                END IF;
            ELSIF NEW.recommendation_id IS NOT NULL THEN
                SELECT f.engagement_id INTO target_engagement_id
                FROM audit_recommendations r
                JOIN audit_findings f ON f.id = r.finding_id
                WHERE r.id = NEW.recommendation_id;
                IF target_engagement_id IS NULL OR target_engagement_id IS DISTINCT FROM NEW.engagement_id THEN
                    RAISE EXCEPTION 'Evidence recommendation must belong to the linked engagement'
                        USING ERRCODE = '23514';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $evidence_target$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_evidence_links_target_consistency
        BEFORE INSERT ON audit_evidence_links
        FOR EACH ROW EXECUTE FUNCTION pgcc_validate_audit_evidence_link_target();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_evidence_link_mutation()
        RETURNS trigger AS $evidence_link$
        BEGIN
            RAISE EXCEPTION 'Audit evidence links are immutable; revoke through an event'
                USING ERRCODE = '55000';
        END;
        $evidence_link$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_evidence_links_immutable
        BEFORE UPDATE OR DELETE ON audit_evidence_links
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_evidence_link_mutation();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_evidence_link_event_mutation()
        RETURNS trigger AS $evidence_event$
        BEGIN
            RAISE EXCEPTION 'Audit evidence link events are append-only'
                USING ERRCODE = '55000';
        END;
        $evidence_event$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_evidence_link_events_append_only
        BEFORE UPDATE OR DELETE ON audit_evidence_link_events
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_evidence_link_event_mutation();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_evidence_link_events_append_only ON audit_evidence_link_events")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_evidence_link_event_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_evidence_links_immutable ON audit_evidence_links")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_evidence_link_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_evidence_links_target_consistency ON audit_evidence_links")
    op.execute("DROP FUNCTION IF EXISTS pgcc_validate_audit_evidence_link_target()")
    op.drop_index("ix_audit_evidence_link_events_created", table_name="audit_evidence_link_events")
    op.drop_index("uq_audit_evidence_link_events_sequence", table_name="audit_evidence_link_events")
    op.drop_table("audit_evidence_link_events")
    op.drop_index("ix_audit_evidence_links_engagement", table_name="audit_evidence_links")
    op.drop_index("uq_audit_evidence_links_engagement", table_name="audit_evidence_links")
    op.drop_index("uq_audit_evidence_links_recommendation", table_name="audit_evidence_links")
    op.drop_index("uq_audit_evidence_links_finding", table_name="audit_evidence_links")
    op.drop_table("audit_evidence_links")
