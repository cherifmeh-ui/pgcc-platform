"""Add immutable risk treatment proposals and action links.

Revision ID: 0033_risk_treatment_proposals
Revises: 0032_risk_assessment_foundation
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0033_risk_treatment_proposals"
down_revision = "0032_risk_assessment_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("risk_treatment_decisions"):
        op.create_table(
            "risk_treatment_decisions",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("risk_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("strategy_code", sa.String(50), nullable=False),
            sa.Column("strategy_label", sa.String(255), nullable=False),
            sa.Column("scope", sa.Text(), nullable=True),
            sa.Column("rationale", sa.Text(), nullable=False),
            sa.Column("decision_status", sa.String(20), server_default="proposed", nullable=False),
            sa.Column("proposed_by_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("supersedes_decision_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("source_reference", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("decision_status = 'proposed'", name="ck_risk_treatment_decisions_proposed_only"),
            sa.CheckConstraint("btrim(strategy_code) <> ''", name="ck_risk_treatment_decisions_strategy_code_nonblank"),
            sa.CheckConstraint("btrim(strategy_label) <> ''", name="ck_risk_treatment_decisions_strategy_label_nonblank"),
            sa.CheckConstraint("btrim(rationale) <> ''", name="ck_risk_treatment_decisions_rationale_nonblank"),
            sa.ForeignKeyConstraint(["risk_id"], ["risks.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["proposed_by_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["supersedes_decision_id"], ["risk_treatment_decisions.id"], ondelete="RESTRICT"),
        )

    if not inspector.has_table("risk_treatment_action_links"):
        op.create_table(
            "risk_treatment_action_links",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("decision_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("action_item_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["decision_id"], ["risk_treatment_decisions.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["action_item_id"], ["action_items.id"], ondelete="RESTRICT"),
            sa.UniqueConstraint("decision_id", "action_item_id", name="uq_risk_treatment_action_links_decision_action"),
        )

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_treatment_decisions")}
    if "ix_risk_treatment_decisions_risk_proposed_at" not in indexes:
        op.create_index(
            "ix_risk_treatment_decisions_risk_proposed_at",
            "risk_treatment_decisions", ["risk_id", "proposed_at"],
        )
    if "uq_risk_treatment_decision_supersedes_once" not in indexes:
        op.create_index(
            "uq_risk_treatment_decision_supersedes_once",
            "risk_treatment_decisions", ["supersedes_decision_id"],
            unique=True,
            postgresql_where=sa.text("supersedes_decision_id IS NOT NULL"),
        )

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_risk_treatment_mutation()
        RETURNS trigger AS $treatment$
        BEGIN
            RAISE EXCEPTION 'Risk treatment proposals and action links are immutable'
                USING ERRCODE = '55000';
        END;
        $treatment$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_treatment_decisions_append_only ON risk_treatment_decisions")
    op.execute("""
        CREATE TRIGGER trg_risk_treatment_decisions_append_only
        BEFORE UPDATE OR DELETE ON risk_treatment_decisions
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_treatment_mutation()
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_treatment_action_links_append_only ON risk_treatment_action_links")
    op.execute("""
        CREATE TRIGGER trg_risk_treatment_action_links_append_only
        BEFORE UPDATE OR DELETE ON risk_treatment_action_links
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_treatment_mutation()
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_validate_risk_treatment_action_link_scope()
        RETURNS trigger AS $scope$
        DECLARE
            decision_risk UUID;
            action_risk UUID;
        BEGIN
            SELECT risk_id INTO decision_risk
              FROM risk_treatment_decisions WHERE id = NEW.decision_id;
            SELECT risk_id INTO action_risk
              FROM action_items WHERE id = NEW.action_item_id;
            IF decision_risk IS NULL OR action_risk IS NULL OR decision_risk <> action_risk THEN
                RAISE EXCEPTION 'A treatment proposal can only link actions belonging to the same risk'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $scope$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_treatment_action_link_scope ON risk_treatment_action_links")
    op.execute("""
        CREATE TRIGGER trg_risk_treatment_action_link_scope
        BEFORE INSERT ON risk_treatment_action_links
        FOR EACH ROW EXECUTE FUNCTION pgcc_validate_risk_treatment_action_link_scope()
    """)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("risk_treatment_action_links"):
        op.execute("DROP TRIGGER IF EXISTS trg_risk_treatment_action_links_append_only ON risk_treatment_action_links")
        op.execute("DROP TRIGGER IF EXISTS trg_risk_treatment_action_link_scope ON risk_treatment_action_links")
        op.drop_table("risk_treatment_action_links")
    if inspector.has_table("risk_treatment_decisions"):
        op.execute("DROP TRIGGER IF EXISTS trg_risk_treatment_decisions_append_only ON risk_treatment_decisions")
        indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_treatment_decisions")}
        if "uq_risk_treatment_decision_supersedes_once" in indexes:
            op.drop_index("uq_risk_treatment_decision_supersedes_once", table_name="risk_treatment_decisions")
        if "ix_risk_treatment_decisions_risk_proposed_at" in indexes:
            op.drop_index("ix_risk_treatment_decisions_risk_proposed_at", table_name="risk_treatment_decisions")
        op.drop_table("risk_treatment_decisions")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_risk_treatment_mutation()")
    op.execute("DROP FUNCTION IF EXISTS pgcc_validate_risk_treatment_action_link_scope()")
