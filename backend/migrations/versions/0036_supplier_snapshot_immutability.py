"""Enforce immutability of monthly supplier risk snapshots.

Revision ID: 0036_supplier_snapshot_immutability
Revises: 0035_risk_acceptance_proposals
"""
from alembic import op

revision = "0036_supplier_snapshot_immutability"
down_revision = "0035_risk_acceptance_proposals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_supplier_risk_snapshot_mutation()
        RETURNS trigger AS $snapshot$
        BEGIN
            RAISE EXCEPTION 'Supplier risk snapshots are immutable'
                USING ERRCODE = '55000';
        END;
        $snapshot$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_risk_snapshots_immutable ON supplier_risk_snapshots")
    op.execute("""
        CREATE TRIGGER trg_supplier_risk_snapshots_immutable
        BEFORE UPDATE OR DELETE ON supplier_risk_snapshots
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_supplier_risk_snapshot_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_risk_snapshots_immutable ON supplier_risk_snapshots")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_supplier_risk_snapshot_mutation()")
