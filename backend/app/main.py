# backend/app/main.py
import asyncio
from contextlib import asynccontextmanager, suppress

from sqlalchemy import text

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.security import get_signing_key, get_verification_key
from app.core.database import AsyncSessionLocal, Base, engine
from app.api.v1.router import api_router
from app.api.v1.endpoints.auth import router as auth_router
from app.services.security_logger import audit_outbox_worker
from app.services.auth_rate_limiter import auth_rate_limit_cleanup_worker
from app.services.mfa_encryption import assert_no_plaintext_mfa_secrets


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail fast: invalid or mismatched RS256 keys must prevent the API from
    # becoming healthy rather than surfacing as a 500 on the first login.
    get_signing_key()
    get_verification_key()

    from app.models import user, security_log, audit, audit_outbox, risk, risk_lifecycle, asset, supplier, refresh_token_session, auth_rate_limit_bucket, action_verification, iso_control_evidence  # noqa: F401

    if settings.ENVIRONMENT.lower() == "development":
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.run_sync(Base.metadata.create_all)
            # Keep disposable development schemas aligned with the append-only
            # audit-scope protection enforced by the production Alembic migration.
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_scope_item_mutation()
                RETURNS trigger AS $audit_scope$
                BEGIN
                    RAISE EXCEPTION 'Audit scope entries are immutable; add a superseding entry'
                        USING ERRCODE = '55000';
                END;
                $audit_scope$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_scope_items_append_only ON audit_scope_items"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_scope_items_append_only
                BEFORE UPDATE OR DELETE ON audit_scope_items
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_scope_item_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_finding_mutation()
                RETURNS trigger AS $audit_finding$
                BEGIN
                    RAISE EXCEPTION 'Audit findings are immutable; record a separate lifecycle event'
                        USING ERRCODE = '55000';
                END;
                $audit_finding$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_findings_append_only ON audit_findings"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_findings_append_only
                BEFORE UPDATE OR DELETE ON audit_findings
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_finding_mutation()
            """))

            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_finding_event_mutation()
                RETURNS trigger AS $finding_event$
                BEGIN
                    RAISE EXCEPTION 'Audit finding events are append-only'
                        USING ERRCODE = '55000';
                END;
                $finding_event$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_finding_events_append_only ON audit_finding_events"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_finding_events_append_only
                BEFORE UPDATE OR DELETE ON audit_finding_events
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_finding_event_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_finding_decision_mutation()
                RETURNS trigger AS $finding_decision$
                BEGIN
                    RAISE EXCEPTION 'Audit finding decisions are append-only'
                        USING ERRCODE = '55000';
                END;
                $finding_decision$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_finding_decisions_append_only ON audit_finding_decisions"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_finding_decisions_append_only
                BEFORE UPDATE OR DELETE ON audit_finding_decisions
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_finding_decision_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_action_verification_mutation()
                RETURNS trigger AS $action_verification$
                BEGIN
                    RAISE EXCEPTION 'Action effectiveness verifications are append-only'
                        USING ERRCODE = '55000';
                END;
                $action_verification$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_action_verifications_append_only ON action_verifications"))
            await conn.execute(text("""
                CREATE TRIGGER trg_action_verifications_append_only
                BEFORE UPDATE OR DELETE ON action_verifications
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_action_verification_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_recommendation_mutation()
                RETURNS trigger AS $recommendation$
                BEGIN
                    RAISE EXCEPTION 'Audit recommendations are immutable; append a follow-up event'
                        USING ERRCODE = '55000';
                END;
                $recommendation$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_recommendations_immutable ON audit_recommendations"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_recommendations_immutable
                BEFORE UPDATE OR DELETE ON audit_recommendations
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_recommendation_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_validate_audit_recommendation_action_risk()
                RETURNS trigger AS $recommendation_link$
                DECLARE linked_risk_id uuid;
                BEGIN
                    IF NEW.action_item_id IS NOT NULL THEN
                        SELECT risk_id INTO linked_risk_id
                        FROM action_items
                        WHERE id = NEW.action_item_id;
                        IF linked_risk_id IS NULL OR linked_risk_id IS DISTINCT FROM NEW.risk_id THEN
                            RAISE EXCEPTION 'Linked corrective action must belong to the recommendation risk'
                                USING ERRCODE = '23514';
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $recommendation_link$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_recommendations_action_risk_consistency ON audit_recommendations"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_recommendations_action_risk_consistency
                BEFORE INSERT ON audit_recommendations
                FOR EACH ROW EXECUTE FUNCTION pgcc_validate_audit_recommendation_action_risk()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_recommendation_event_mutation()
                RETURNS trigger AS $recommendation_event$
                BEGIN
                    RAISE EXCEPTION 'Audit recommendation events are append-only'
                        USING ERRCODE = '55000';
                END;
                $recommendation_event$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_recommendation_events_append_only ON audit_recommendation_events"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_recommendation_events_append_only
                BEFORE UPDATE OR DELETE ON audit_recommendation_events
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_recommendation_event_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_report_version_mutation()
                RETURNS trigger AS $report$
                BEGIN
                    RAISE EXCEPTION 'Audit report versions are immutable; create a new version'
                        USING ERRCODE = '55000';
                END;
                $report$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_report_versions_immutable ON audit_report_versions"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_report_versions_immutable
                BEFORE UPDATE OR DELETE ON audit_report_versions
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_report_version_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_report_version_event_mutation()
                RETURNS trigger AS $report_event$
                BEGIN
                    RAISE EXCEPTION 'Audit report version events are append-only'
                        USING ERRCODE = '55000';
                END;
                $report_event$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_report_version_events_append_only ON audit_report_version_events"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_report_version_events_append_only
                BEFORE UPDATE OR DELETE ON audit_report_version_events
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_report_version_event_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_validate_audit_evidence_link_target()
                RETURNS trigger AS $evidence_target$
                DECLARE target_engagement_id uuid;
                BEGIN
                    IF NEW.finding_id IS NOT NULL THEN
                        SELECT engagement_id INTO target_engagement_id
                        FROM audit_findings WHERE id = NEW.finding_id;
                        IF target_engagement_id IS NULL OR target_engagement_id IS DISTINCT FROM NEW.engagement_id THEN
                            RAISE EXCEPTION 'Evidence finding must belong to the linked engagement'
                                USING ERRCODE = '23514';
                        END IF;
                    ELSIF NEW.recommendation_id IS NOT NULL THEN
                        SELECT f.engagement_id INTO target_engagement_id
                        FROM audit_recommendations r
                        JOIN audit_findings f ON f.id = r.finding_id
                        WHERE r.id = NEW.recommendation_id;
                        IF target_engagement_id IS NULL OR target_engagement_id IS DISTINCT FROM NEW.engagement_id THEN
                            RAISE EXCEPTION 'Evidence recommendation must belong to the linked engagement'
                                USING ERRCODE = '23514';
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $evidence_target$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_evidence_links_target_consistency ON audit_evidence_links"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_evidence_links_target_consistency
                BEFORE INSERT ON audit_evidence_links
                FOR EACH ROW EXECUTE FUNCTION pgcc_validate_audit_evidence_link_target()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_evidence_link_mutation()
                RETURNS trigger AS $evidence_link$
                BEGIN
                    RAISE EXCEPTION 'Audit evidence links are immutable; revoke through an event'
                        USING ERRCODE = '55000';
                END;
                $evidence_link$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_evidence_links_immutable ON audit_evidence_links"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_evidence_links_immutable
                BEFORE UPDATE OR DELETE ON audit_evidence_links
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_evidence_link_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_audit_evidence_link_event_mutation()
                RETURNS trigger AS $evidence_event$
                BEGIN
                    RAISE EXCEPTION 'Audit evidence link events are append-only'
                        USING ERRCODE = '55000';
                END;
                $evidence_event$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_audit_evidence_link_events_append_only ON audit_evidence_link_events"))
            await conn.execute(text("""
                CREATE TRIGGER trg_audit_evidence_link_events_append_only
                BEFORE UPDATE OR DELETE ON audit_evidence_link_events
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_audit_evidence_link_event_mutation()
            """))
            # create_all does not manage PostgreSQL triggers; mirror the Alembic
            # append-only guards in disposable development schemas.
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_risk_assessment_mutation()
                RETURNS trigger AS $pgcc$
                BEGIN
                    RAISE EXCEPTION 'Risk assessments are immutable; create a superseding assessment'
                        USING ERRCODE = '55000';
                END;
                $pgcc$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_risk_assessments_append_only ON risk_assessments"))
            await conn.execute(text("""
                CREATE TRIGGER trg_risk_assessments_append_only
                BEFORE UPDATE OR DELETE ON risk_assessments
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_assessment_mutation()
            """))
            await conn.execute(text("""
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
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_risk_methodologies_immutable ON risk_methodologies"))
            await conn.execute(text("""
                CREATE TRIGGER trg_risk_methodologies_immutable
                BEFORE UPDATE OR DELETE ON risk_methodologies
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_published_risk_methodology_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_risk_status_event_mutation()
                RETURNS trigger AS $pgcc$
                BEGIN
                    RAISE EXCEPTION 'Risk status history is append-only'
                        USING ERRCODE = '55000';
                END;
                $pgcc$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_risk_status_events_append_only ON risk_status_events"))
            await conn.execute(text("""
                CREATE TRIGGER trg_risk_status_events_append_only
                BEFORE UPDATE OR DELETE ON risk_status_events
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_status_event_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_risk_acceptance_mutation()
                RETURNS trigger AS $acceptance$
                BEGIN
                    RAISE EXCEPTION 'Risk acceptance proposals are append-only'
                        USING ERRCODE = '55000';
                END;
                $acceptance$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_risk_acceptances_append_only ON risk_acceptances"))
            await conn.execute(text("""
                CREATE TRIGGER trg_risk_acceptances_append_only
                BEFORE UPDATE OR DELETE ON risk_acceptances
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_risk_acceptance_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_supplier_risk_snapshot_mutation()
                RETURNS trigger AS $snapshot$
                BEGIN
                    RAISE EXCEPTION 'Supplier risk snapshots are immutable'
                        USING ERRCODE = '55000';
                END;
                $snapshot$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_supplier_risk_snapshots_immutable ON supplier_risk_snapshots"))
            await conn.execute(text("""
                CREATE TRIGGER trg_supplier_risk_snapshots_immutable
                BEFORE UPDATE OR DELETE ON supplier_risk_snapshots
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_supplier_risk_snapshot_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_supplier_access_review_mutation()
                RETURNS trigger AS $review$
                BEGIN
                    RAISE EXCEPTION 'Supplier access reviews are append-only'
                        USING ERRCODE = '55000';
                END;
                $review$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_supplier_access_reviews_append_only ON supplier_access_reviews"))
            await conn.execute(text("""
                CREATE TRIGGER trg_supplier_access_reviews_append_only
                BEFORE UPDATE OR DELETE ON supplier_access_reviews
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_supplier_access_review_mutation()
            """))
            await conn.execute(text("""
                CREATE OR REPLACE FUNCTION pgcc_prevent_supplier_contract_version_mutation()
                RETURNS trigger AS $contract_version$
                BEGIN
                    RAISE EXCEPTION 'Supplier contract versions are append-only'
                        USING ERRCODE = '55000';
                END;
                $contract_version$ LANGUAGE plpgsql;
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_supplier_contract_versions_append_only ON supplier_contract_versions"))
            await conn.execute(text("""
                CREATE TRIGGER trg_supplier_contract_versions_append_only
                BEFORE UPDATE OR DELETE ON supplier_contract_versions
                FOR EACH ROW EXECUTE FUNCTION pgcc_prevent_supplier_contract_version_mutation()
            """))
            await conn.execute(text("""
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
            """))
            await conn.execute(text("DROP TRIGGER IF EXISTS trg_supplier_assessments_immutable_after_submission ON supplier_assessments"))
            await conn.execute(text("""
                CREATE TRIGGER trg_supplier_assessments_immutable_after_submission
                BEFORE UPDATE OR DELETE ON supplier_assessments
                FOR EACH ROW EXECUTE FUNCTION pgcc_guard_supplier_assessment_mutation()
            """))
        print("PGCC | development schema ensured via create_all")
    else:
        print("PGCC | production schema must be managed through Alembic migrations")
        async with AsyncSessionLocal() as db:
            await assert_no_plaintext_mfa_secrets(db)
            # Fail startup if the distributed auth limiter migration is missing.
            await db.execute(text("SELECT bucket_key FROM auth_rate_limit_buckets LIMIT 0"))
    audit_worker = asyncio.create_task(audit_outbox_worker())
    rate_limit_cleanup_worker = asyncio.create_task(auth_rate_limit_cleanup_worker())
    try:
        yield
    finally:
        audit_worker.cancel()
        rate_limit_cleanup_worker.cancel()
        with suppress(asyncio.CancelledError):
            await audit_worker
        with suppress(asyncio.CancelledError):
            await rate_limit_cleanup_worker
    print("🛑 PGCC | arrêt")


app = FastAPI(
    title="PGCC API - Plateforme de Gouvernance Cyber CTF",
    version=settings.APP_VERSION,
    description=(
        "Socle de gouvernance cyber interne pour la Compagnie Tunisienne de Forage. "
        "Phase 4 : Audit immuable + Module Risques CRUD."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Toutes les routes API sont préfixées par /api/v1
app.include_router(api_router, prefix="/api/v1")


@app.get("/", include_in_schema=False)
async def root():
    return {
        "message": "🛡️ PGCC API - Plateforme de Gouvernance Cyber CTF",
        "status": "OK",
        "version": settings.APP_VERSION,
        "phase": "2 - RBAC backend",
    }


@app.get("/health", include_in_schema=False)
async def health():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        db_status = "unavailable"
    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": "pgcc-backend",
        "phase": 4,
        "environment": settings.ENVIRONMENT,
        "ai_enabled": settings.AI_ENABLED,
        "db": db_status,
    }
