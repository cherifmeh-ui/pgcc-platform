"""Add immutable audit recommendations and append-only follow-up history.

Revision ID: 0046_audit_recommendations
Revises: 0045_action_verif_append
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0046_audit_recommendations"
down_revision = "0045_action_verif_append"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_recommendations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("finding_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reference", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("risk_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("btrim(reference) <> ''", name="ck_audit_recommendations_reference_nonblank"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_audit_recommendations_title_nonblank"),
        sa.CheckConstraint("btrim(description) <> ''", name="ck_audit_recommendations_description_nonblank"),
        sa.CheckConstraint("priority IN ('low', 'moderate', 'high', 'critical')", name="ck_audit_recommendations_priority"),
        sa.ForeignKeyConstraint(["finding_id"], ["audit_findings.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["risk_id"], ["risks.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["action_item_id"], ["action_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_audit_recommendations_finding_reference_ci",
        "audit_recommendations",
        ["finding_id", sa.text("lower(btrim(reference))")],
        unique=True,
    )
    op.create_index("ix_audit_recommendations_owner_due", "audit_recommendations", ["owner_id", "due_date"])
    op.create_index("ix_audit_recommendations_risk", "audit_recommendations", ["risk_id"])
    op.create_index("ix_audit_recommendations_action", "audit_recommendations", ["action_item_id"])

    op.create_table(
        "audit_recommendation_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('accepted', 'rejected', 'in_progress', 'implemented', 'verified', 'closed', 'reopened')",
            name="ck_audit_recommendation_events_status",
        ),
        sa.CheckConstraint("sequence_number > 0", name="ck_audit_recommendation_events_sequence_positive"),
        sa.CheckConstraint("btrim(comment) <> ''", name="ck_audit_recommendation_events_comment_nonblank"),
        sa.ForeignKeyConstraint(["recommendation_id"], ["audit_recommendations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_audit_recommendation_events_recommendation_sequence",
        "audit_recommendation_events",
        ["recommendation_id", "sequence_number"],
        unique=True,
    )
    op.create_index(
        "ix_audit_recommendation_events_recommendation_created",
        "audit_recommendation_events",
        ["recommendation_id", "created_at"],
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_recommendation_mutation()
        RETURNS trigger AS $recommendation$
        BEGIN
            RAISE EXCEPTION 'Audit recommendations are immutable; append a follow-up event'
                USING ERRCODE = '55000';
        END;
        $recommendation$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_recommendations_immutable
        BEFORE UPDATE OR DELETE ON audit_recommendations
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_recommendation_mutation();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_validate_audit_recommendation_action_risk()
        RETURNS trigger AS $recommendation_link$
        DECLARE linked_risk_id uuid;
        BEGIN
            IF NEW.action_item_id IS NOT NULL THEN
                SELECT risk_id INTO linked_risk_id
                FROM action_items
                WHERE id = NEW.action_item_id;
                IF linked_risk_id IS NULL OR linked_risk_id IS DISTINCT FROM NEW.risk_id THEN
                    RAISE EXCEPTION 'Linked corrective action must belong to the recommendation risk'
                        USING ERRCODE = '23514';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $recommendation_link$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_recommendations_action_risk_consistency
        BEFORE INSERT ON audit_recommendations
        FOR EACH ROW EXECUTE FUNCTION pgcc_validate_audit_recommendation_action_risk();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_recommendation_event_mutation()
        RETURNS trigger AS $recommendation_event$
        BEGIN
            RAISE EXCEPTION 'Audit recommendation events are append-only'
                USING ERRCODE = '55000';
        END;
        $recommendation_event$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_recommendation_events_append_only
        BEFORE UPDATE OR DELETE ON audit_recommendation_events
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_recommendation_event_mutation();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_recommendation_events_append_only ON audit_recommendation_events")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_recommendation_event_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_recommendations_action_risk_consistency ON audit_recommendations")
    op.execute("DROP FUNCTION IF EXISTS pgcc_validate_audit_recommendation_action_risk()")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_recommendations_immutable ON audit_recommendations")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_recommendation_mutation()")
    op.drop_index("ix_audit_recommendation_events_recommendation_created", table_name="audit_recommendation_events")
    op.drop_index("uq_audit_recommendation_events_recommendation_sequence", table_name="audit_recommendation_events")
    op.drop_table("audit_recommendation_events")
    op.drop_index("ix_audit_recommendations_action", table_name="audit_recommendations")
    op.drop_index("ix_audit_recommendations_risk", table_name="audit_recommendations")
    op.drop_index("ix_audit_recommendations_owner_due", table_name="audit_recommendations")
    op.drop_index("uq_audit_recommendations_finding_reference_ci", table_name="audit_recommendations")
    op.drop_table("audit_recommendations")
