"""Add immutable residual-risk acceptance proposals.

Revision ID: 0035_risk_acceptance_proposals
Revises: 0034_risk_status_history
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0035_risk_acceptance_proposals"
down_revision = "0034_risk_status_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("risk_acceptances"):
        op.create_table(
            "risk_acceptances",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("risk_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("residual_assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("justification", sa.Text(), nullable=False),
            sa.Column("acceptance_status", sa.String(20), nullable=False, server_default="proposed"),
            sa.Column("proposed_by_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("proposed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("source_reference", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("acceptance_status = 'proposed'", name="ck_risk_acceptances_proposed_only"),
            sa.CheckConstraint("btrim(justification) <> ''", name="ck_risk_acceptances_justification_nonblank"),
            sa.ForeignKeyConstraint(["risk_id"], ["risks.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["residual_assessment_id"], ["risk_assessments.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["proposed_by_id"], ["users.id"], ondelete="RESTRICT"),
        )
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_acceptances")}
    if "ix_risk_acceptances_risk_proposed_at" not in indexes:
        op.create_index("ix_risk_acceptances_risk_proposed_at", "risk_acceptances", ["risk_id", "proposed_at"])
    if "ix_risk_acceptances_residual_assessment" not in indexes:
        op.create_index("ix_risk_acceptances_residual_assessment", "risk_acceptances", ["residual_assessment_id"])
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_risk_acceptance_mutation()
        RETURNS trigger AS $acceptance$
        BEGIN
            RAISE EXCEPTION 'Risk acceptance proposals are append-only'
                USING ERRCODE = '55000';
        END;
        $acceptance$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_acceptances_append_only ON risk_acceptances")
    op.execute("""
        CREATE TRIGGER trg_risk_acceptances_append_only
        BEFORE UPDATE OR DELETE ON risk_acceptances
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_acceptance_mutation()
    """)


def downgrade() -> None:
    bind = op.get_bind()
    if sa.inspect(bind).has_table("risk_acceptances"):
        op.execute("DROP TRIGGER IF EXISTS trg_risk_acceptances_append_only ON risk_acceptances")
        indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_acceptances")}
        if "ix_risk_acceptances_residual_assessment" in indexes:
            op.drop_index("ix_risk_acceptances_residual_assessment", table_name="risk_acceptances")
        if "ix_risk_acceptances_risk_proposed_at" in indexes:
            op.drop_index("ix_risk_acceptances_risk_proposed_at", table_name="risk_acceptances")
        op.drop_table("risk_acceptances")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_risk_acceptance_mutation()")
