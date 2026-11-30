"""Protect corrective-action effectiveness verification history.

Revision ID: 0045_action_verifications_append_only
Revises: 0044_finding_event_seq
"""
from alembic import op

revision = "0045_action_verifications_append_only"
down_revision = "0044_finding_event_seq"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE OR REPLACE FUNCTION pgcc_prevent_action_verification_mutation()
        RETURNS trigger AS $action_verification$
        BEGIN
            RAISE EXCEPTION 'Action effectiveness verifications are append-only'
                USING ERRCODE = '55000';
        END;
        $action_verification$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_action_verifications_append_only
        BEFORE UPDATE OR DELETE ON action_verifications
        FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_action_verification_mutation();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_action_verifications_append_only ON action_verifications")
    op.execute("DROP FUNCTION IF EXISTS pgcc_prevent_action_verification_mutation()")
