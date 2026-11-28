"""Enforce append-only supplier access review records.

Revision ID: 0037_supplier_review_lock
Revises: 0036_supplier_snapshots_lock
"""
from alembic import op

revision = "0037_supplier_review_lock"
down_revision = "0036_supplier_snapshots_lock"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_supplier_access_review_mutation()
        RETURNS trigger AS $review$
        BEGIN
            RAISE EXCEPTION 'Supplier access reviews are append-only'
                USING ERRCODE = '55000';
        END;
        $review$ LANGUAGE plpgsql;
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_access_reviews_append_only ON supplier_access_reviews")
    op.execute("""
        CREATE TRIGGER trg_supplier_access_reviews_append_only
        BEFORE UPDATE OR DELETE ON supplier_access_reviews
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_supplier_access_review_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_access_reviews_append_only ON supplier_access_reviews")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_supplier_access_review_mutation()")
