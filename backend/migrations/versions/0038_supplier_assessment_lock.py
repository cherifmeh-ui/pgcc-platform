"""Freeze supplier assessment content after submission.

Revision ID: 0038_supplier_assessment_lock
Revises: 0037_supplier_review_lock
"""
from alembic import op

revision = "0038_supplier_assessment_lock"
down_revision = "0037_supplier_review_lock"
branch_labels = None
depends_on = None


TRIGGER_FUNCTION = """
CREATE OR REPLACE FUNCTION pgcc_guard_supplier_assessment_mutation()
RETURNS trigger AS $assessment$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.status <> 'Brouillon' THEN
            RAISE EXCEPTION 'Submitted supplier assessments cannot be deleted'
                USING ERRCODE = '55000';
        END IF;
        RETURN OLD;
    END IF;

    IF OLD.status = 'Brouillon' THEN
        IF NEW.status NOT IN ('Brouillon', 'À valider') THEN
            RAISE EXCEPTION 'Supplier assessments must be submitted before validation'
                USING ERRCODE = '55000';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.supplier_id IS DISTINCT FROM OLD.supplier_id
        OR NEW.assessment_type IS DISTINCT FROM OLD.assessment_type
        OR NEW.scope IS DISTINCT FROM OLD.scope
        OR NEW.questionnaire_version IS DISTINCT FROM OLD.questionnaire_version
        OR NEW.questionnaire_snapshot IS DISTINCT FROM OLD.questionnaire_snapshot
        OR NEW.answers IS DISTINCT FROM OLD.answers
        OR NEW.assessed_by_id IS DISTINCT FROM OLD.assessed_by_id
        OR NEW.submitted_at IS DISTINCT FROM OLD.submitted_at
        OR NEW.score IS DISTINCT FROM OLD.score
        OR NEW.risk_level IS DISTINCT FROM OLD.risk_level
        OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'Submitted supplier assessment content is immutable'
            USING ERRCODE = '55000';
    END IF;

    IF OLD.status = 'À valider' THEN
        IF NEW.status = 'Validée' THEN
            IF NEW.validated_by_id IS NULL OR NEW.validated_at IS NULL OR NEW.decision IS NULL THEN
                RAISE EXCEPTION 'Supplier assessment validation metadata is required'
                    USING ERRCODE = '55000';
            END IF;
            IF NEW.validated_by_id = NEW.assessed_by_id THEN
                RAISE EXCEPTION 'Supplier assessment evaluator cannot validate their own assessment'
                    USING ERRCODE = '55000';
            END IF;
            IF NEW.decision NOT IN ('Approuvé', 'Approuvé sous conditions', 'Refusé') THEN
                RAISE EXCEPTION 'Supplier assessment decision is invalid'
                    USING ERRCODE = '55000';
            END IF;
            IF NEW.decision = 'Approuvé' AND NEW.risk_level IN ('Élevé', 'Critique') THEN
                RAISE EXCEPTION 'High-risk supplier assessments cannot be approved unconditionally'
                    USING ERRCODE = '55000';
            END IF;
        ELSIF NEW.status IS DISTINCT FROM OLD.status
            OR NEW.decision IS DISTINCT FROM OLD.decision
            OR NEW.validated_by_id IS DISTINCT FROM OLD.validated_by_id
            OR NEW.validated_at IS DISTINCT FROM OLD.validated_at
            OR NEW.next_review_at IS DISTINCT FROM OLD.next_review_at THEN
            RAISE EXCEPTION 'Supplier assessment may only be changed by its validation transition'
                USING ERRCODE = '55000';
        END IF;
    ELSE
        RAISE EXCEPTION 'Validated or closed supplier assessments are immutable'
            USING ERRCODE = '55000';
    END IF;

    RETURN NEW;
END;
$assessment$ LANGUAGE plpgsql;
"""


def upgrade() -> None:
    op.execute(TRIGGER_FUNCTION)
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_assessments_immutable_after_submission ON supplier_assessments")
    op.execute("""
        CREATE TRIGGER trg_supplier_assessments_immutable_after_submission
        BEFORE UPDATE OR DELETE ON supplier_assessments
        FOR EACH ROW EXECUTE FUNCTION pgcc_guard_supplier_assessment_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_supplier_assessments_immutable_after_submission ON supplier_assessments")
    op.execute("DROP FUNCTION IF EXISTS pgcc_guard_supplier_assessment_mutation()")
