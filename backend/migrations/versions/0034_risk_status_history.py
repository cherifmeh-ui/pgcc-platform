"""Add append-only risk status history.

Revision ID: 0034_risk_status_history
Revises: 0033_risk_treatment_proposals
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0034_risk_status_history"
down_revision = "0033_risk_treatment_proposals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("risk_status_events"):
        op.create_table(
            "risk_status_events",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("risk_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("from_status", sa.String(50), nullable=False),
            sa.Column("to_status", sa.String(50), nullable=False),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("source_kind", sa.String(30), nullable=False),
            sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "source_kind IN ('legacy_api', 'transition_api')",
                name="ck_risk_status_events_source_kind",
            ),
            sa.CheckConstraint("btrim(from_status) <> ''", name="ck_risk_status_events_from_status_nonblank"),
            sa.CheckConstraint("btrim(to_status) <> ''", name="ck_risk_status_events_to_status_nonblank"),
            sa.ForeignKeyConstraint(["risk_id"], ["risks.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT"),
        )
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_status_events")}
    if "ix_risk_status_events_risk_occurred_at" not in indexes:
        op.create_index(
            "ix_risk_status_events_risk_occurred_at",
            "risk_status_events",
            ["risk_id", "occurred_at", "id"],
        )
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_risk_status_event_mutation()
        RETURNS trigger AS $status$
        BEGIN
            RAISE EXCEPTION 'Risk status history is append-only'
                USING ERRCODE = '55000';
        END;
        $status$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_status_events_append_only ON risk_status_events")
    op.execute("""
        CREATE TRIGGER trg_risk_status_events_append_only
        BEFORE UPDATE OR DELETE ON risk_status_events
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_status_event_mutation()
    """)


def downgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("risk_status_events"):
        op.execute("DROP TRIGGER IF EXISTS trg_risk_status_events_append_only ON risk_status_events")
        indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_status_events")}
        if "ix_risk_status_events_risk_occurred_at" in indexes:
            op.drop_index("ix_risk_status_events_risk_occurred_at", table_name="risk_status_events")
        op.drop_table("risk_status_events")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_risk_status_event_mutation()")
