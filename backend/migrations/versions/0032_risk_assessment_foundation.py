"""Add versioned risk methodologies and immutable risk assessments.

Revision ID: 0032_risk_assessment_foundation
Revises: 0031_risk_action_restrict
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0032_risk_assessment_foundation"
down_revision = "0031_risk_action_restrict"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("risk_methodologies"):
        op.create_table(
            "risk_methodologies",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("code", sa.String(length=50), nullable=False),
            sa.Column("version", sa.String(length=30), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("scale_definition", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("scoring_rule", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
            sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name="ck_risk_methodologies_status"),
            sa.CheckConstraint("btrim(code) <> ''", name="ck_risk_methodologies_code_nonblank"),
            sa.CheckConstraint("btrim(name) <> ''", name="ck_risk_methodologies_name_nonblank"),
            sa.UniqueConstraint("code", "version", name="uq_risk_methodologies_code_version"),
            sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        )

    if not inspector.has_table("risk_assessments"):
        op.create_table(
            "risk_assessments",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("risk_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("methodology_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("assessment_kind", sa.String(length=20), nullable=False),
            sa.Column("impact", sa.Integer(), nullable=False),
            sa.Column("likelihood", sa.Integer(), nullable=False),
            sa.Column("score", sa.Integer(), nullable=False),
            sa.Column("rationale", sa.Text(), nullable=False),
            sa.Column("assessed_by_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("supersedes_assessment_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("source_kind", sa.String(length=30), server_default="direct", nullable=False),
            sa.Column("source_reference", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("assessment_kind IN ('inherent', 'residual')", name="ck_risk_assessments_kind"),
            sa.CheckConstraint("impact BETWEEN 1 AND 5", name="ck_risk_assessments_impact_range"),
            sa.CheckConstraint("likelihood BETWEEN 1 AND 5", name="ck_risk_assessments_likelihood_range"),
            sa.CheckConstraint("score BETWEEN 1 AND 25 AND score = impact * likelihood", name="ck_risk_assessments_score_consistency"),
            sa.CheckConstraint("btrim(rationale) <> ''", name="ck_risk_assessments_rationale_nonblank"),
            sa.ForeignKeyConstraint(["risk_id"], ["risks.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["methodology_id"], ["risk_methodologies.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["assessed_by_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["supersedes_assessment_id"], ["risk_assessments.id"], ondelete="RESTRICT"),
        )

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_assessments")}
    if "ix_risk_assessments_risk_assessed_at" not in indexes:
        op.create_index("ix_risk_assessments_risk_assessed_at", "risk_assessments", ["risk_id", "assessed_at"])
    if "ix_risk_assessments_methodology_id" not in indexes:
        op.create_index("ix_risk_assessments_methodology_id", "risk_assessments", ["methodology_id"])
    if "uq_risk_assessment_supersedes_once" not in indexes:
        op.create_index(
            "uq_risk_assessment_supersedes_once",
            "risk_assessments",
            ["supersedes_assessment_id"],
            unique=True,
            postgresql_where=sa.text("supersedes_assessment_id IS NOT NULL"),
        )

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_risk_assessment_mutation()
        RETURNS trigger AS $assessment$
        BEGIN
            RAISE EXCEPTION 'Risk assessments are immutable; create a superseding assessment'
                USING ERRCODE = '55000';
        END;
        $assessment$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_assessments_append_only ON risk_assessments")
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_published_risk_methodology_mutation()
        RETURNS trigger AS $pgcc$
        BEGIN
            IF OLD.status IN ('active', 'retired') THEN
                RAISE EXCEPTION 'Published risk methodologies are immutable; create a new version'
                    USING ERRCODE = '55000';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $pgcc$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_risk_methodologies_immutable ON risk_methodologies")
    op.execute("""
        CREATE TRIGGER trg_risk_methodologies_immutable
        BEFORE UPDATE OR DELETE ON risk_methodologies
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_published_risk_methodology_mutation()
    """)
    op.execute("""
        CREATE TRIGGER trg_risk_assessments_append_only
        BEFORE UPDATE OR DELETE ON risk_assessments
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_assessment_mutation()
    """)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("risk_assessments"):
        op.execute("DROP TRIGGER IF EXISTS trg_risk_assessments_append_only ON risk_assessments")
        indexes = {item["name"] for item in sa.inspect(bind).get_indexes("risk_assessments")}
        if "ix_risk_assessments_methodology_id" in indexes:
            op.drop_index("ix_risk_assessments_methodology_id", table_name="risk_assessments")
        if "ix_risk_assessments_risk_assessed_at" in indexes:
            op.drop_index("ix_risk_assessments_risk_assessed_at", table_name="risk_assessments")
        if "uq_risk_assessment_supersedes_once" in indexes:
            op.drop_index("uq_risk_assessment_supersedes_once", table_name="risk_assessments")
        op.drop_table("risk_assessments")
    if inspector.has_table("risk_methodologies"):
        op.execute("DROP TRIGGER IF EXISTS trg_risk_methodologies_immutable ON risk_methodologies")
        op.drop_table("risk_methodologies")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_risk_assessment_mutation()")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_published_risk_methodology_mutation()")
