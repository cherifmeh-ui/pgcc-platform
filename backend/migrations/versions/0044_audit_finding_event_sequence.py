"""Add monotonic per-finding sequence numbers to response events.

Revision ID: 0044_audit_finding_event_sequence
Revises: 0043_audit_finding_decisions
"""
from alembic import op
import sqlalchemy as sa

revision = "0044_audit_finding_event_sequence"
down_revision = "0043_audit_finding_decisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "audit_finding_events",
        sa.Column("sequence_number", sa.Integer(), nullable=True),
    )
    op.execute("""
        WITH ordered_events AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY finding_id
                       ORDER BY created_at ASC, id ASC
                   )::integer AS event_sequence
            FROM audit_finding_events
        )
        UPDATE audit_finding_events AS events
        SET sequence_number = ordered_events.event_sequence
        FROM ordered_events
        WHERE events.id = ordered_events.id
    """)
    op.alter_column("audit_finding_events", "sequence_number", nullable=False)
    op.create_check_constraint(
        "ck_audit_finding_events_sequence_positive",
        "audit_finding_events",
        "sequence_number > 0",
    )
    op.create_index(
        "uq_audit_finding_events_finding_sequence",
        "audit_finding_events",
        ["finding_id", "sequence_number"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_audit_finding_events_finding_sequence",
        table_name="audit_finding_events",
    )
    op.drop_constraint(
        "ck_audit_finding_events_sequence_positive",
        "audit_finding_events",
        type_="check",
    )
    op.drop_column("audit_finding_events", "sequence_number")
