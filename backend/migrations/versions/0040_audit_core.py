"""Create the first business audit domain entities.

Revision ID: 0040_audit_core
Revises: 0039_supplier_contract_versions
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0040_audit_core"
down_revision = "0039_supplier_contract_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_programs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("btrim(code) <> ''", name="ck_audit_programs_code_nonblank"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_audit_programs_title_nonblank"),
        sa.CheckConstraint(
            "period_end IS NULL OR period_start IS NULL OR period_end >= period_start",
            name="ck_audit_programs_period_order",
        ),
        sa.CheckConstraint("status IN ('draft', 'active', 'closed')", name="ck_audit_programs_status"),
    )
    op.create_index("uq_audit_programs_code_ci", "audit_programs", [sa.text("lower(btrim(code))")], unique=True)
    op.create_index("ix_audit_programs_status_period", "audit_programs", ["status", "period_start"])

    op.create_table(
        "audit_engagements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("program_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reference", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("audit_type", sa.String(length=80), nullable=True),
        sa.Column("objectives", sa.Text(), nullable=True),
        sa.Column("criteria", sa.Text(), nullable=True),
        sa.Column("methodology", sa.Text(), nullable=True),
        sa.Column("planned_start", sa.Date(), nullable=True),
        sa.Column("planned_end", sa.Date(), nullable=True),
        sa.Column("lead_auditor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["program_id"], ["audit_programs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lead_auditor_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("btrim(reference) <> ''", name="ck_audit_engagements_reference_nonblank"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_audit_engagements_title_nonblank"),
        sa.CheckConstraint(
            "planned_end IS NULL OR planned_start IS NULL OR planned_end >= planned_start",
            name="ck_audit_engagements_planned_period_order",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'planned', 'in_progress', 'suspended', 'closed', 'cancelled')",
            name="ck_audit_engagements_status",
        ),
    )
    op.create_index("uq_audit_engagements_reference_ci", "audit_engagements", [sa.text("lower(btrim(reference))")], unique=True)
    op.create_index("ix_audit_engagements_program_status", "audit_engagements", ["program_id", "status"])
    op.create_index("ix_audit_engagements_lead_auditor", "audit_engagements", ["lead_auditor_id"])

    op.create_table(
        "audit_scope_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("item_type", sa.String(length=80), nullable=False),
        sa.Column("target_reference", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("supersedes_scope_item_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("is_included", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["engagement_id"], ["audit_engagements.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["supersedes_scope_item_id"], ["audit_scope_items.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint("btrim(item_type) <> ''", name="ck_audit_scope_items_type_nonblank"),
        sa.CheckConstraint("btrim(description) <> ''", name="ck_audit_scope_items_description_nonblank"),
    )
    op.create_index("ix_audit_scope_items_engagement", "audit_scope_items", ["engagement_id"])
    op.create_index(
        "uq_audit_scope_items_supersedes_once", "audit_scope_items", ["supersedes_scope_item_id"],
        unique=True, postgresql_where=sa.text("supersedes_scope_item_id IS NOT NULL"),
    )

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_audit_scope_item_mutation()
        RETURNS trigger AS $audit_scope$
        BEGIN
            RAISE EXCEPTION 'Audit scope entries are immutable; add a superseding entry'
                USING ERRCODE = '55000';
        END;
        $audit_scope$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_scope_items_append_only
        BEFORE UPDATE OR DELETE ON audit_scope_items
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_scope_item_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_audit_scope_items_append_only ON audit_scope_items")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_audit_scope_item_mutation()")
    op.drop_index("uq_audit_scope_items_supersedes_once", table_name="audit_scope_items")
    op.drop_index("ix_audit_scope_items_engagement", table_name="audit_scope_items")
    op.drop_table("audit_scope_items")
    op.drop_index("ix_audit_engagements_lead_auditor", table_name="audit_engagements")
    op.drop_index("ix_audit_engagements_program_status", table_name="audit_engagements")
    op.drop_index("uq_audit_engagements_reference_ci", table_name="audit_engagements")
    op.drop_table("audit_engagements")
    op.drop_index("ix_audit_programs_status_period", table_name="audit_programs")
    op.drop_index("uq_audit_programs_code_ci", table_name="audit_programs")
    op.drop_table("audit_programs")
