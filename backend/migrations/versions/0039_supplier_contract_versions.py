"""Add immutable supplier contract version snapshots.

Revision ID: 0039_supplier_contract_versions
Revises: 0038_supplier_assessment_lock
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0039_supplier_contract_versions"
down_revision = "0038_supplier_assessment_lock"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "supplier_contract_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("change_type", sa.String(length=20), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("source_kind", sa.String(length=30), nullable=False),
        sa.Column("changed_by_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["contract_id"], ["supplier_contracts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["changed_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.UniqueConstraint("contract_id", "version_number", name="uq_supplier_contract_versions_number"),
        sa.CheckConstraint("version_number >= 1", name="ck_supplier_contract_versions_number"),
        sa.CheckConstraint("change_type IN ('Création', 'Modification')", name="ck_supplier_contract_versions_type"),
        sa.CheckConstraint(
            "source_kind IN ('create_api', 'patch_api', 'legacy_patch', 'migration_baseline')",
            name="ck_supplier_contract_versions_source",
        ),
    )
    op.create_index(
        "ix_supplier_contract_versions_contract_id",
        "supplier_contract_versions", ["contract_id"],
    )
    op.create_index(
        "ix_supplier_contract_versions_changed_by_id",
        "supplier_contract_versions", ["changed_by_id"],
    )

    # Preserve a truthful baseline for existing contracts. The migration does
    # not invent a historical actor or change reason that cannot be recovered.
    op.execute("""
        INSERT INTO supplier_contract_versions (
            id, contract_id, version_number, change_type, snapshot,
            change_reason, source_kind, changed_by_id, changed_at
        )
        SELECT
            gen_random_uuid(),
            c.id,
            1,
            'Création',
            jsonb_build_object(
                'reference', c.reference,
                'title', c.title,
                'contract_type', c.contract_type,
                'description', c.description,
                'start_date', c.start_date,
                'end_date', c.end_date,
                'notice_period_days', c.notice_period_days,
                'auto_renew', c.auto_renew,
                'status', c.status,
                'internal_owner_id', c.internal_owner_id,
                'document_id', c.document_id,
                'clause_confidentiality', c.clause_confidentiality,
                'clause_incident_notification', c.clause_incident_notification,
                'clause_audit_right', c.clause_audit_right,
                'clause_business_continuity', c.clause_business_continuity,
                'clause_reversibility', c.clause_reversibility,
                'clause_data_location', c.clause_data_location,
                'clause_subcontracting', c.clause_subcontracting,
                'clause_data_return_destruction', c.clause_data_return_destruction
            ),
            'État initial repris lors de la mise en place de l’historique; auteur historique non disponible.',
            'migration_baseline',
            NULL,
            c.created_at
        FROM supplier_contracts c
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_supplier_contract_version_mutation()
        RETURNS trigger AS $contract_version$
        BEGIN
            RAISE EXCEPTION 'Supplier contract versions are append-only'
                USING ERRCODE = '55000';
        END;
        $contract_version$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_supplier_contract_versions_append_only
        BEFORE UPDATE OR DELETE ON supplier_contract_versions
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_supplier_contract_version_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_contract_versions_append_only ON supplier_contract_versions")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_supplier_contract_version_mutation()")
    op.drop_table("supplier_contract_versions")
