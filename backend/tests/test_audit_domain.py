"""Regression guards for the initial business audit domain."""
from pathlib import Path
import ast
from uuid import uuid4
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.audit import (
    AuditEngagementCreate,
    AuditProgramCreate,
    AuditScopeItemCreate,
    AuditFindingEventCreate,
    AuditFindingDecisionCreate,
)
from app.utils.rbac import role_has_permission

ROOT = Path(__file__).resolve().parents[1]


def test_audit_program_rejects_invalid_period():
    with pytest.raises(ValidationError):
        AuditProgramCreate(
            code="AUD-2026",
            title="Programme annuel",
            period_start="2026-12-01",
            period_end="2026-01-01",
        )


def test_audit_engagement_rejects_invalid_period():
    with pytest.raises(ValidationError):
        AuditEngagementCreate(
            reference="AUD-M-001",
            title="Mission de revue",
            planned_start="2026-12-01",
            planned_end="2026-11-30",
        )


def test_audit_scope_rejects_blank_description_and_type():
    with pytest.raises(ValidationError):
        AuditScopeItemCreate(item_type=" ", description="Périmètre")
    with pytest.raises(ValidationError):
        AuditScopeItemCreate(item_type="application", description="  ")


def test_audit_scope_accepts_explicit_exclusion_and_supersession():
    from uuid import uuid4

    previous_id = uuid4()
    item = AuditScopeItemCreate(
        item_type="application",
        target_reference="APP-ERP",
        description="Application ERP",
        justification="Hors périmètre de cette mission",
        is_included=False,
        supersedes_scope_item_id=previous_id,
    )
    assert item.is_included is False
    assert item.supersedes_scope_item_id == previous_id


def test_audit_permissions_are_fail_closed_and_mutations_restrictive():
    assert role_has_permission("admin", "audits", "read")
    assert role_has_permission("auditor", "audits", "read")
    assert role_has_permission("admin", "audits", "create")
    assert role_has_permission("admin", "audits", "manage_scope")
    assert role_has_permission("admin", "audits", "submit_response")
    assert not role_has_permission("auditor", "audits", "submit_response")
    assert not role_has_permission("auditor", "audits", "create")
    assert not role_has_permission("viewer", "audits", "read")
    assert not role_has_permission("executive", "audits", "read")
    assert not role_has_permission("admin", "audits", "approve")


def test_audit_models_are_registered_for_alembic_and_development():
    env = (ROOT / "migrations" / "env.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "audit" in env
    assert "audit" in main


def test_development_schema_enforces_the_same_scope_immutability_guard():
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "pgcc_prevent_audit_scope_item_mutation" in main
    assert "trg_audit_scope_items_append_only" in main
    assert "BEFORE UPDATE OR DELETE ON audit_scope_items" in main


def test_audit_migration_is_additive_linked_and_scope_append_only():
    path = ROOT / "migrations" / "versions" / "0040_audit_core.py"
    source = path.read_text(encoding="utf-8")
    ast.parse(source)
    assert 'revision = "0040_audit_core"' in source
    assert 'down_revision = "0039_supplier_contract_versions"' in source
    assert "ON DELETE RESTRICT" not in source  # FKs are expressed with Alembic ondelete declarations.
    assert 'ondelete="RESTRICT"' in source
    assert "trg_audit_scope_items_append_only" in source
    assert "uq_audit_scope_items_supersedes_once" in source
    upgrade = source.split("def upgrade() -> None:", 1)[1].split("def downgrade() -> None:", 1)[0]
    assert "op.drop_table" not in upgrade
    assert "INSERT INTO" not in upgrade


def test_audit_finding_schema_rejects_invalid_severity_and_blank_condition():
    from app.schemas.audit import AuditFindingCreate

    with pytest.raises(ValidationError):
        AuditFindingCreate(reference="F-001", title="Constat", severity="urgent", condition="Écart observé")
    with pytest.raises(ValidationError):
        AuditFindingCreate(reference="F-001", title="Constat", severity="high", condition="   ")


def test_audit_finding_migration_and_api_are_append_only_and_authorized():
    migration = (ROOT / "migrations" / "versions" / "0041_audit_findings.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    ast.parse(migration)
    assert 'revision = "0041_audit_findings"' in migration
    assert 'down_revision = "0040_audit_core"' in migration
    assert "trg_audit_findings_append_only" in migration
    assert "trg_audit_findings_append_only" in main
    assert 'require_permission("audits", "manage_findings")' in endpoint
    assert 'action="CREATE_FINDING"' in endpoint


def test_audit_api_is_registered_and_uses_transactional_outbox():
    router = (ROOT / "app" / "api" / "v1" / "router.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    assert "audits_router" in router
    assert "enqueue_audit_event" in endpoint
    assert "await db.commit()" in endpoint
    assert "await db.rollback()" in endpoint
    assert "require_permission(\"audits\", \"manage_scope\")" in endpoint


def test_audit_finding_response_event_schema_is_strict():
    assert AuditFindingEventCreate(
        event_type="management_response",
        content="Une procédure de revue des accès a été mise en place.",
    ).event_type == "management_response"
    assert AuditFindingEventCreate(
        event_type="contradictory_response",
        content="Le constat ne reflète pas le périmètre réel.",
    ).event_type == "contradictory_response"
    with pytest.raises(ValidationError):
        AuditFindingEventCreate(event_type="validation", content="Décision validée")
    with pytest.raises(ValidationError):
        AuditFindingEventCreate(event_type="management_response", content="   ")


def test_audit_finding_event_migration_api_and_development_guard():
    migration = (ROOT / "migrations" / "versions" / "0042_audit_finding_events.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    ast.parse(migration)
    assert 'revision = "0042_audit_finding_events"' in migration
    assert 'down_revision = "0041_audit_findings"' in migration
    assert "trg_audit_finding_events_append_only" in migration
    assert "trg_audit_finding_events_append_only" in main
    assert 'require_permission("audits", "submit_response")' in endpoint
    assert 'action="ADD_FINDING_EVENT"' in endpoint


def test_audit_finding_decision_schema_and_permission_are_restrictive():
    decision = AuditFindingDecisionCreate(
        response_event_id="10000000-0000-4000-8000-000000000043",
        decision="accepted",
        rationale="Réponse étayée par les éléments communiqués.",
    )
    assert decision.decision == "accepted"
    with pytest.raises(ValidationError):
        AuditFindingDecisionCreate(
            response_event_id="10000000-0000-4000-8000-000000000043",
            decision="closed",
            rationale="Décision",
        )
    with pytest.raises(ValidationError):
        AuditFindingDecisionCreate(
            response_event_id="10000000-0000-4000-8000-000000000043",
            decision="rejected",
            rationale="   ",
        )
    assert role_has_permission("admin", "audits", "validate_decision")
    assert not role_has_permission("auditor", "audits", "validate_decision")
    assert not role_has_permission("executive", "audits", "validate_decision")


def test_audit_finding_decision_migration_api_and_dev_guard():
    migration = (ROOT / "migrations" / "versions" / "0043_audit_finding_decisions.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    ast.parse(migration)
    assert 'revision = "0043_audit_finding_decisions"' in migration
    assert 'down_revision = "0042_audit_finding_events"' in migration
    assert "trg_audit_finding_decisions_append_only" in migration
    assert "trg_audit_finding_decisions_append_only" in main
    assert 'require_permission("audits", "validate_decision")' in endpoint
    assert ".with_for_update()" in endpoint
    assert "response_event.created_by_id" in endpoint
    assert "finding.created_by_id" in endpoint
    assert "latest_event.id != response_event.id" in endpoint
    response_submission = endpoint.split("async def add_finding_event", 1)[1].split("@router.get", 1)[0]
    assert ".with_for_update()" in response_submission
    assert 'action="DECIDE_FINDING_RESPONSE"' in endpoint


def test_audit_finding_event_sequence_migration_is_backfilled_and_unique():
    migration = (ROOT / "migrations" / "versions" / "0044_audit_finding_event_sequence.py").read_text(encoding="utf-8")
    model = (ROOT / "app" / "models" / "audit.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    ast.parse(migration)
    assert 'revision = "0044_finding_event_seq"' in migration
    assert 'down_revision = "0043_audit_finding_decisions"' in migration
    assert "ROW_NUMBER() OVER" in migration
    assert "uq_audit_finding_events_finding_sequence" in migration
    assert "ck_audit_finding_events_sequence_positive" in model
    assert "sequence_number=next_sequence" in endpoint
    assert "order_by(AuditFindingEvent.sequence_number.desc())" in endpoint


@pytest.mark.asyncio
async def test_audit_finding_decision_api_allows_only_independent_reviewer(monkeypatch):
    from app.api.v1.endpoints import audits
    from app.models.audit import AuditFinding, AuditFindingEvent
    from app.models.user import User

    finding_id = uuid4()
    author_id = uuid4()
    respondent_id = uuid4()
    reviewer_id = uuid4()
    finding = AuditFinding(
        id=finding_id,
        created_by_id=author_id,
        reference="F-API-001",
    )
    response = AuditFindingEvent(
        id=uuid4(),
        finding_id=finding_id,
        event_type="management_response",
        sequence_number=1,
        content="Réponse de la direction.",
        created_by_id=respondent_id,
    )
    reviewer = User(
        id=reviewer_id,
        email="reviewer@example.invalid",
        full_name="Reviewer",
        role="admin",
        password_hash="not-used",
        is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[finding, response, response])
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    result = await audits.decide_finding_response(
        finding_id=finding_id,
        payload=AuditFindingDecisionCreate(
            response_event_id=response.id,
            decision="accepted",
            rationale="La réponse est documentée.",
        ),
        request=None,
        db=db,
        current_user=reviewer,
    )

    assert result.finding_id == finding_id
    assert result.response_event_id == response.id
    assert result.created_by_id == reviewer_id
    db.add.assert_called_once()
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_audit_finding_decision_api_rejects_finding_author_and_response_author():
    from app.api.v1.endpoints import audits
    from app.models.audit import AuditFinding, AuditFindingEvent
    from app.models.user import User

    finding_id = uuid4()
    author_id = uuid4()
    respondent_id = uuid4()
    response = AuditFindingEvent(
        id=uuid4(),
        finding_id=finding_id,
        event_type="management_response",
        sequence_number=1,
        content="Réponse de la direction.",
        created_by_id=respondent_id,
    )
    payload = AuditFindingDecisionCreate(
        response_event_id=response.id,
        decision="accepted",
        rationale="Motif suffisamment détaillé.",
    )

    for actor_id, expected_message in (
        (author_id, "L'auteur du constat"),
        (respondent_id, "L'auteur de la réponse"),
    ):
        finding = AuditFinding(
            id=finding_id,
            created_by_id=author_id,
            reference="F-API-002",
        )
        actor = User(
            id=actor_id,
            email=f"{actor_id}@example.invalid",
            full_name="Actor",
            role="admin",
            password_hash="not-used",
            is_active=True,
        )
        db = Mock()
        db.scalar = AsyncMock(side_effect=[finding, response, response])
        db.add = Mock()
        db.flush = AsyncMock()
        db.commit = AsyncMock()
        db.rollback = AsyncMock()

        with pytest.raises(HTTPException) as error:
            await audits.decide_finding_response(
                finding_id=finding_id,
                payload=payload,
                request=None,
                db=db,
                current_user=actor,
            )
        assert error.value.status_code == 403
        assert expected_message in error.value.detail
        db.add.assert_not_called()
        db.commit.assert_not_awaited()


def test_audit_recommendation_contracts_permissions_and_migration():
    from app.schemas.audit import AuditRecommendationCreate, AuditRecommendationEventCreate
    from pydantic import ValidationError

    recommendation = AuditRecommendationCreate(
        reference="REC-001",
        title="Formaliser les revues des accès",
        description="Définir une revue périodique nominative et conserver les preuves.",
        priority="high",
    )
    assert recommendation.priority == "high"
    with pytest.raises(ValidationError):
        AuditRecommendationCreate(
            reference="REC-002",
            title="Recommandation",
            description="Texte",
            priority="urgent",
        )
    with pytest.raises(ValidationError):
        AuditRecommendationCreate(
            reference="REC-003",
            title="Recommandation",
            description="Texte",
            priority="high",
            action_item_id=uuid4(),
        )
    with pytest.raises(ValidationError):
        AuditRecommendationEventCreate(status="closed", comment="   ")
    assert AuditRecommendationEventCreate(
        status="accepted", comment="Plan de traitement validé par la direction."
    ).status == "accepted"
    assert role_has_permission("admin", "audits", "manage_recommendations")
    assert not role_has_permission("auditor", "audits", "manage_recommendations")
    assert not role_has_permission("executive", "audits", "manage_recommendations")

    migration = (ROOT / "migrations" / "versions" / "0046_audit_recommendations.py").read_text(encoding="utf-8")
    model = (ROOT / "app" / "models" / "audit.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    ast.parse(migration)
    assert 'revision = "0046_audit_recommendations"' in migration
    assert 'down_revision = "0045_action_verif_append"' in migration
    assert "trg_audit_recommendations_immutable" in migration
    assert "trg_audit_recommendation_events_append_only" in migration
    assert "trg_audit_recommendations_action_risk_consistency" in migration
    assert "trg_audit_recommendations_immutable" in main
    assert "trg_audit_recommendation_events_append_only" in main
    assert "trg_audit_recommendations_action_risk_consistency" in main
    assert "class AuditRecommendation(Base)" in model
    assert "class AuditRecommendationEvent(Base)" in model
    assert 'require_permission("audits", "manage_recommendations")' in endpoint
    assert "allowed_transitions" in endpoint
    assert '"reopened": {"accepted", "rejected", "in_progress"}' in endpoint
    assert 'action="CREATE_AUDIT_RECOMMENDATION"' in endpoint
    assert 'action="UPDATE_AUDIT_RECOMMENDATION_STATUS"' in endpoint


@pytest.mark.asyncio
async def test_recommendation_status_transition_is_serialized_and_validated(monkeypatch):
    from app.api.v1.endpoints import audits
    from app.models.audit import AuditRecommendation
    from app.models.user import User
    from app.schemas.audit import AuditRecommendationEventCreate

    recommendation_id = uuid4()
    recommendation = AuditRecommendation(
        id=recommendation_id,
        reference="REC-API-001",
    )
    actor = User(
        id=uuid4(),
        email="audit-manager@example.invalid",
        full_name="Audit manager",
        role="admin",
        password_hash="not-used",
        is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[recommendation, None, 1])
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    result = await audits.add_recommendation_event(
        recommendation_id=recommendation_id,
        payload=AuditRecommendationEventCreate(
            status="accepted",
            comment="Le plan de traitement est formellement accepté.",
        ),
        request=None,
        db=db,
        current_user=actor,
    )
    assert result.recommendation_id == recommendation_id
    assert result.sequence_number == 1
    assert result.status == "accepted"
    db.commit.assert_awaited_once()



@pytest.mark.asyncio
async def test_audit_engagement_report_returns_empty_mission_summary():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    engagement_id = uuid4()
    engagement = SimpleNamespace(
        id=engagement_id,
        program_id=None,
        reference="AUD-REPORT-001",
        title="Revue de sécurité",
        audit_type="Interne",
        objectives=None,
        criteria=None,
        methodology=None,
        planned_start=None,
        planned_end=None,
        lead_auditor_id=None,
        created_by_id=uuid4(),
        status="in_progress",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    empty_result = Mock()
    empty_result.scalars.return_value.all.return_value = []
    empty_result.all.return_value = []
    db = Mock()
    db.scalar = AsyncMock(return_value=engagement)
    db.execute = AsyncMock(side_effect=[empty_result, empty_result, empty_result])
    actor = User(
        id=uuid4(),
        email="auditor@example.invalid",
        full_name="Auditor",
        role="auditor",
        password_hash="not-used",
        is_active=True,
    )

    report = await audits.get_engagement_report(
        engagement_id=engagement_id,
        db=db,
        current_user=actor,
    )

    assert report["engagement"].id == engagement_id
    assert report["scope_items"] == []
    assert report["findings"] == []
    assert report["summary"] == {
        "findings_total": 0,
        "findings_by_severity": {"low": 0, "moderate": 0, "high": 0, "critical": 0},
        "recommendations_total": 0,
        "recommendations_by_status": {
            "open": 0, "accepted": 0, "rejected": 0, "in_progress": 0,
            "implemented": 0, "verified": 0, "closed": 0, "reopened": 0,
        },
        "overdue_recommendations": 0,
        "evidence_links_total": 0,
    }
    assert report["evidence_links"] == []
    assert report["generated_at"].tzinfo is not None


@pytest.mark.asyncio
async def test_audit_engagement_report_consolidates_recommendations_and_overdue_state():
    from datetime import date, datetime, timedelta, timezone
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    now = datetime.now(timezone.utc)
    engagement_id, finding_id, recommendation_id = uuid4(), uuid4(), uuid4()
    engagement = SimpleNamespace(
        id=engagement_id, program_id=None, reference="AUD-REPORT-002",
        title="Audit sécurité", audit_type="Réglementaire", objectives="Vérifier les contrôles",
        criteria="Référentiel ANCS", methodology="Entretiens et tests", planned_start=None,
        planned_end=None, lead_auditor_id=None, created_by_id=uuid4(), status="in_progress",
        created_at=now, updated_at=now,
    )
    finding = SimpleNamespace(
        id=finding_id, engagement_id=engagement_id, reference="F-001",
        title="Revue des accès", severity="critical", criteria="Contrôle des accès",
        condition="Les comptes ne font pas l'objet de revues périodiques.",
        cause=None, consequence=None, created_by_id=uuid4(), created_at=now,
    )
    response = SimpleNamespace(
        id=uuid4(), finding_id=finding_id, event_type="management_response",
        sequence_number=1, content="Une revue trimestrielle sera instaurée.",
        created_by_id=uuid4(), created_at=now,
    )
    recommendation = SimpleNamespace(
        id=recommendation_id, finding_id=finding_id, reference="REC-001",
        title="Formaliser la revue", description="Définir et tracer la revue trimestrielle.",
        priority="high", owner_id=None, due_date=date.today() - timedelta(days=1),
        risk_id=None, action_item_id=None, created_by_id=uuid4(), created_at=now,
    )
    recommendation_event = SimpleNamespace(
        id=uuid4(), recommendation_id=recommendation_id, sequence_number=1,
        status="in_progress", comment="Plan de traitement lancé.",
        created_by_id=uuid4(), created_at=now,
    )

    def result(items):
        mocked = Mock()
        mocked.scalars.return_value.all.return_value = items
        mocked.all.return_value = items
        return mocked

    db = Mock()
    db.scalar = AsyncMock(return_value=engagement)
    db.execute = AsyncMock(side_effect=[
        result([]), result([]), result([finding]), result([response]), result([]),
        result([recommendation]), result([recommendation_event]),
    ])
    actor = User(
        id=uuid4(), email="auditor@example.invalid", full_name="Auditor",
        role="auditor", password_hash="not-used", is_active=True,
    )

    report = await audits.get_engagement_report(
        engagement_id=engagement_id, db=db, current_user=actor
    )

    assert report["summary"]["findings_total"] == 1
    assert report["summary"]["findings_by_severity"]["critical"] == 1
    assert report["summary"]["recommendations_total"] == 1
    assert report["summary"]["recommendations_by_status"]["in_progress"] == 1
    assert report["summary"]["overdue_recommendations"] == 1
    assert report["summary"]["evidence_links_total"] == 0
    assert report["evidence_links"] == []
    assert report["findings"][0]["events"][0]["sequence_number"] == 1
    assert report["findings"][0]["recommendations"][0]["events"][0]["status"] == "in_progress"


def test_audit_report_version_contracts_permissions_and_migration():
    from app.schemas.audit import AuditReportVersionEventCreate
    from pydantic import ValidationError

    assert AuditReportVersionEventCreate(
        status="approved", comment="Rapport relu et approuvé."
    ).status == "approved"
    with pytest.raises(ValidationError):
        AuditReportVersionEventCreate(status="approved", comment="   ")
    with pytest.raises(ValidationError):
        AuditReportVersionEventCreate(status="pending", comment="État inconnu.")

    assert role_has_permission("admin", "audits", "manage_report_versions")
    assert role_has_permission("admin", "audits", "review_report_versions")
    assert not role_has_permission("auditor", "audits", "manage_report_versions")
    assert not role_has_permission("auditor", "audits", "review_report_versions")

    migration = (ROOT / "migrations" / "versions" / "0047_audit_report_versions.py").read_text(encoding="utf-8")
    model = (ROOT / "app" / "models" / "audit.py").read_text(encoding="utf-8")
    endpoint = (ROOT / "app" / "api" / "v1" / "endpoints" / "audits.py").read_text(encoding="utf-8")
    main = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    workflow = (ROOT / ".." / ".github" / "workflows" / "backend-checks.yml").read_text(encoding="utf-8")
    ast.parse(migration)
    assert 'revision = "0047_audit_report_versions"' in migration
    assert 'down_revision = "0046_audit_recommendations"' in migration
    assert "JSONB" in migration
    assert "trg_audit_report_versions_immutable" in migration
    assert "trg_audit_report_version_events_append_only" in migration
    assert "class AuditReportVersion(Base)" in model
    assert "class AuditReportVersionEvent(Base)" in model
    assert "snapshot_sha256" in endpoint
    assert "report_contract = AuditEngagementReportResponse.model_validate(report)" in endpoint
    assert "L'approbateur doit être différent de l'auteur" in endpoint
    assert "trg_audit_report_versions_immutable" in main
    assert "trg_audit_report_version_events_append_only" in main
    assert '0048_audit_evidence_links' in workflow


@pytest.mark.asyncio
async def test_audit_report_approval_requires_independent_reviewer(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User
    from app.schemas.audit import AuditReportVersionEventCreate

    author_id = uuid4()
    version_id = uuid4()
    version = SimpleNamespace(id=version_id, version_number=1, created_by_id=author_id, snapshot={}, snapshot_sha256="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a")
    submitted = SimpleNamespace(status="submitted_for_review", sequence_number=1)
    actor = User(
        id=author_id, email="author@example.invalid", full_name="Author",
        role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[version, submitted])
    db.add = Mock()
    db.commit = AsyncMock()

    with pytest.raises(HTTPException) as error:
        await audits.add_report_version_event(
            report_version_id=version_id,
            payload=AuditReportVersionEventCreate(
                status="approved", comment="Approbation du rapport."
            ),
            request=None,
            db=db,
            current_user=actor,
        )
    assert error.value.status_code == 403
    assert "différent de l'auteur" in error.value.detail
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_audit_report_can_be_approved_by_an_independent_reviewer(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User
    from app.schemas.audit import AuditReportVersionEventCreate

    version_id = uuid4()
    version = SimpleNamespace(id=version_id, version_number=2, created_by_id=uuid4(), snapshot={}, snapshot_sha256="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a")
    submitted = SimpleNamespace(status="submitted_for_review", sequence_number=1)
    reviewer = User(
        id=uuid4(), email="reviewer@example.invalid", full_name="Reviewer",
        role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[version, submitted, 2])
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    result = await audits.add_report_version_event(
        report_version_id=version_id,
        payload=AuditReportVersionEventCreate(
            status="approved", comment="Rapport contrôlé et approuvé indépendamment."
        ),
        request=None,
        db=db,
        current_user=reviewer,
    )
    assert result.report_version_id == version_id
    assert result.sequence_number == 2
    assert result.status == "approved"
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_audit_report_version_freezes_validated_snapshot_and_hash(monkeypatch):
    import hashlib
    import json
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    engagement_id = uuid4()
    now = datetime.now(timezone.utc)
    engagement = SimpleNamespace(id=engagement_id, reference="AUD-SNAPSHOT-001")
    report = {
        "generated_at": now,
        "engagement": {
            "id": engagement_id, "program_id": None, "reference": "AUD-SNAPSHOT-001",
            "title": "Mission de test", "audit_type": "Interne", "objectives": None,
            "criteria": None, "methodology": None, "planned_start": None, "planned_end": None,
            "lead_auditor_id": None, "created_by_id": uuid4(), "status": "in_progress",
            "created_at": now, "updated_at": now,
        },
        "scope_items": [],
        "findings": [],
        "summary": {
            "findings_total": 0,
            "findings_by_severity": {"low": 0, "moderate": 0, "high": 0, "critical": 0},
            "recommendations_total": 0,
            "recommendations_by_status": {
                "open": 0, "accepted": 0, "rejected": 0, "in_progress": 0,
                "implemented": 0, "verified": 0, "closed": 0, "reopened": 0,
            },
            "overdue_recommendations": 0,
        },
    }
    actor = User(
        id=uuid4(), email="snapshot-author@example.invalid", full_name="Snapshot author",
        role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[engagement, 1])
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "get_engagement_report", AsyncMock(return_value=report))
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    version = await audits.create_engagement_report_version(
        engagement_id=engagement_id,
        request=None,
        db=db,
        current_user=actor,
    )

    created_version = db.add.call_args_list[0].args[0]
    created_event = db.add.call_args_list[1].args[0]
    canonical = json.dumps(
        created_version.snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    assert created_version.version_number == 1
    assert created_version.snapshot_sha256 == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert created_event.status == "submitted_for_review"
    assert created_event.sequence_number == 1
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_audit_report_version_integrity_endpoint_detects_snapshot_tampering():
    import hashlib
    import json
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    snapshot = {"engagement": {"reference": "AUD-INTEGRITY-001"}, "findings": []}
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    version = SimpleNamespace(
        id=uuid4(), engagement_id=uuid4(), version_number=1, snapshot=snapshot,
        snapshot_sha256=digest, created_by_id=uuid4(), created_at=datetime.now(timezone.utc),
    )
    actor = User(
        id=uuid4(), email="integrity-reader@example.invalid", full_name="Integrity reader",
        role="auditor", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(return_value=version)

    valid = await audits.get_report_version(
        report_version_id=version.id, db=db, current_user=actor
    )
    assert valid["integrity_valid"] is True

    version.snapshot = {"engagement": {"reference": "TAMPERED"}, "findings": []}
    invalid = await audits.get_report_version(
        report_version_id=version.id, db=db, current_user=actor
    )
    assert invalid["integrity_valid"] is False


def test_audit_report_pdf_renderer_creates_readable_pdf_bytes():
    from app.services.audit_report_pdf import render_audit_report_pdf

    snapshot = {
        "generated_at": "2026-11-30T10:00:00Z",
        "engagement": {
            "reference": "CTF-AUD-2026-001",
            "title": "Audit de sécurité du système d'information",
            "audit_type": "Réglementaire",
            "status": "in_progress",
            "objectives": "Évaluer la gouvernance SSI et les contrôles.",
            "criteria": "Référentiel ANCS et ISO/IEC 27001",
            "methodology": "Entretiens, examen documentaire et tests.",
            "planned_start": "2026-11-01",
            "planned_end": "2026-11-30",
        },
        "summary": {
            "findings_total": 1,
            "findings_by_severity": {"critical": 1},
            "recommendations_total": 1,
            "overdue_recommendations": 0,
            "evidence_links_total": 1,
        },
        "evidence_links": [{
            "document_title": "PSSI CTF",
            "filename": "pssi.pdf",
            "doc_type": "PSSI",
            "current_status": "linked",
            "rationale": "Référentiel de sécurité applicable",
            "file_sha256": "b" * 64,
            "document_integrity_valid": True,
            "events": [{"status": "linked", "comment": "Preuve examinée."}],
        }],
        "scope_items": [{
            "item_type": "application", "description": "ERP central",
            "is_included": True, "justification": "Criticité métier",
        }],
        "findings": [{
            "reference": "F-001", "title": "Absence de revue des accès",
            "severity": "critical", "criteria": "Contrôle des accès",
            "condition": "Aucune preuve de revue périodique.",
            "cause": "Procédure non formalisée", "consequence": "Droits excessifs",
            "events": [{"event_type": "management_response", "content": "Plan d'action transmis."}],
            "decisions": [{"decision": "accepted", "rationale": "Réponse documentée."}],
            "recommendations": [{
                "reference": "R-001", "title": "Formaliser la revue",
                "priority": "high", "due_date": "2027-03-31", "owner_id": "owner-1",
                "events": [{"status": "accepted", "comment": "Échéance validée."}],
            }],
        }],
    }
    pdf = render_audit_report_pdf(
        snapshot, 3, "a" * 64,
        [{
            "status": "approved", "comment": "Approuvé après revue indépendante.",
            "created_at": "2026-11-30T12:00:00+00:00",
            "created_by": "Auditeur indépendant",
        }],
    )
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1200


@pytest.mark.asyncio
async def test_audit_report_pdf_requires_approval_and_valid_integrity(monkeypatch):
    import hashlib
    import json
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    snapshot = {
        "generated_at": "2026-11-30T10:00:00Z",
        "engagement": {"reference": "CTF-AUD-001", "title": "Rapport de test"},
        "scope_items": [], "findings": [],
        "summary": {"findings_total": 0, "recommendations_total": 0},
    }
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    version = SimpleNamespace(
        id=uuid4(), snapshot=snapshot, version_number=1, snapshot_sha256=digest,
    )
    actor = User(
        id=uuid4(), email="pdf-reader@example.invalid", full_name="PDF reader",
        role="auditor", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[
        version, SimpleNamespace(status="submitted_for_review", sequence_number=1)
    ])
    with pytest.raises(HTTPException) as pending:
        await audits.download_approved_report_pdf(
            report_version_id=version.id, request=None, db=db, current_user=actor
        )
    assert pending.value.status_code == 409

    version.snapshot = {**snapshot, "engagement": {"reference": "TAMPERED"}}
    db.scalar = AsyncMock(side_effect=[
        version, SimpleNamespace(status="approved", sequence_number=2)
    ])
    with pytest.raises(HTTPException) as tampered:
        await audits.download_approved_report_pdf(
            report_version_id=version.id, request=None, db=db, current_user=actor
        )
    assert tampered.value.status_code == 409

    version.snapshot = snapshot
    db.scalar = AsyncMock(side_effect=[
        version, SimpleNamespace(status="approved", sequence_number=2)
    ])
    monkeypatch.setattr(
        "app.services.audit_report_pdf.render_audit_report_pdf",
        lambda *_args: b"%PDF-1.4 test",
    )
    approved_event = SimpleNamespace(
        status="approved", sequence_number=2, comment="Approbation indépendante.",
        created_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        created_by_id=uuid4(),
    )
    db.execute = AsyncMock(return_value=Mock(all=Mock(return_value=[
        (approved_event, "Auditeur indépendant", "reviewer@example.invalid")
    ])))
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())
    response = await audits.download_approved_report_pdf(
        report_version_id=version.id, request=None, db=db, current_user=actor
    )
    db.commit.assert_awaited_once()
    assert response.media_type == "application/pdf"
    assert response.body.startswith(b"%PDF-")
    assert response.headers["cache-control"] == "no-store"
    assert "audit-report-CTF-AUD-001-v1.pdf" in response.headers["content-disposition"]


@pytest.mark.asyncio
async def test_report_version_with_requested_changes_is_terminal_and_requires_new_version():
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User
    from app.schemas.audit import AuditReportVersionEventCreate

    version_id = uuid4()
    version = SimpleNamespace(id=version_id, version_number=1, created_by_id=uuid4(), snapshot={}, snapshot_sha256="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a")
    changes_requested = SimpleNamespace(status="changes_requested", sequence_number=2)
    author = User(
        id=version.created_by_id, email="report-author@example.invalid",
        full_name="Report author", role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[version, changes_requested])
    db.add = Mock()
    db.commit = AsyncMock()

    with pytest.raises(HTTPException) as error:
        await audits.add_report_version_event(
            report_version_id=version_id,
            payload=AuditReportVersionEventCreate(
                status="submitted_for_review", comment="Nouvelle soumission de la même version."
            ),
            request=None,
            db=db,
            current_user=author,
        )
    assert error.value.status_code == 409
    assert "Transition impossible" in error.value.detail
    db.add.assert_not_called()
    db.commit.assert_not_awaited()


def test_audit_evidence_link_contract_and_permissions():
    from pydantic import ValidationError
    from app.schemas.audit import AuditEvidenceLinkCreate

    document_id = uuid4()
    finding_id = uuid4()
    valid = AuditEvidenceLinkCreate(
        document_id=document_id,
        finding_id=finding_id,
        rationale="Preuve de contrôle examinée pendant l'entretien.",
    )
    assert valid.finding_id == finding_id
    with pytest.raises(ValidationError):
        AuditEvidenceLinkCreate(
            document_id=document_id,
            finding_id=finding_id,
            recommendation_id=uuid4(),
            rationale="Rattachement ambigu.",
        )
    with pytest.raises(ValidationError):
        AuditEvidenceLinkCreate(document_id=document_id, rationale="   ")

    assert role_has_permission("admin", "audits", "manage_evidence")
    assert not role_has_permission("auditor", "audits", "manage_evidence")
    migration = (ROOT / "migrations" / "versions" / "0048_audit_evidence_links.py").read_text(encoding="utf-8")
    assert 'revision = "0048_audit_evidence_links"' in migration
    assert "trg_audit_evidence_links_target_consistency" in migration
    assert "trg_audit_evidence_links_immutable" in migration
    assert "trg_audit_evidence_link_events_append_only" in migration


@pytest.mark.asyncio
async def test_audit_evidence_link_requires_readable_intact_document(monkeypatch):
    import hashlib
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User
    from app.schemas.audit import AuditEvidenceLinkCreate

    engagement_id, document_id, finding_id = uuid4(), uuid4(), uuid4()
    raw = b"verified evidence bytes"
    document = SimpleNamespace(
        id=document_id, file_data=raw, file_sha256=hashlib.sha256(raw).hexdigest(),
        title="PSSI CTF", filename="pssi.pdf", doc_type="PSSI",
    )
    engagement = SimpleNamespace(id=engagement_id, reference="AUD-EVID-001")
    actor = User(
        id=uuid4(), email="evidence-admin@example.invalid", full_name="Evidence admin",
        role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[engagement, document, finding_id, None])
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    result = await audits.create_engagement_evidence_link(
        engagement_id=engagement_id,
        payload=AuditEvidenceLinkCreate(
            document_id=document_id,
            finding_id=finding_id,
            rationale="Le document décrit la règle de contrôle applicable.",
        ),
        request=None,
        db=db,
        current_user=actor,
    )
    created_link = db.add.call_args_list[0].args[0]
    created_event = db.add.call_args_list[1].args[0]
    assert result["document_title"] == "PSSI CTF"
    assert result["current_status"] == "linked"
    assert created_link.engagement_id == engagement_id
    assert created_link.finding_id == finding_id
    assert created_link.file_sha256 == document.file_sha256
    assert created_event.status == "linked"
    assert created_event.sequence_number == 1
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_audit_evidence_link_rejects_corrupted_document_bytes():
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User
    from app.schemas.audit import AuditEvidenceLinkCreate

    engagement_id, document_id = uuid4(), uuid4()
    document = SimpleNamespace(
        id=document_id, file_data=b"tampered bytes", file_sha256="0" * 64,
        title="Contrat", filename="contrat.pdf", doc_type="CONTRAT",
    )
    engagement = SimpleNamespace(id=engagement_id, reference="AUD-EVID-002")
    actor = User(
        id=uuid4(), email="evidence-admin@example.invalid", full_name="Evidence admin",
        role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[engagement, document])
    db.add = Mock()

    with pytest.raises(HTTPException) as error:
        await audits.create_engagement_evidence_link(
            engagement_id=engagement_id,
            payload=AuditEvidenceLinkCreate(
                document_id=document_id,
                rationale="Preuve de contrat contrôlée.",
            ),
            request=None,
            db=db,
            current_user=actor,
        )
    assert error.value.status_code == 409
    db.add.assert_not_called()


@pytest.mark.asyncio
async def test_audit_evidence_link_revocation_is_append_only(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User
    from app.schemas.audit import AuditEvidenceLinkEventCreate

    link_id = uuid4()
    link = SimpleNamespace(id=link_id, document_id=uuid4())
    latest = SimpleNamespace(status="linked", sequence_number=1)
    actor = User(
        id=uuid4(), email="evidence-admin@example.invalid", full_name="Evidence admin",
        role="admin", password_hash="not-used", is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(side_effect=[link, latest, 2])
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    event = await audits.add_audit_evidence_link_event(
        evidence_link_id=link_id,
        payload=AuditEvidenceLinkEventCreate(
            status="revoked", comment="La preuve a été remplacée par une version plus récente."
        ),
        request=None,
        db=db,
        current_user=actor,
    )
    created_event = db.add.call_args.args[0]
    assert event.status == "revoked"
    assert created_event.sequence_number == 2
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_audit_engagement_report_includes_documentary_evidence_and_integrity():
    import hashlib
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    now = datetime.now(timezone.utc)
    engagement_id, document_id, link_id = uuid4(), uuid4(), uuid4()
    raw = b"evidence report fixture"
    document = SimpleNamespace(
        id=document_id, title="PSSI CTF", filename="pssi.pdf", doc_type="PSSI",
        file_data=raw, file_sha256=hashlib.sha256(raw).hexdigest(),
    )
    link = SimpleNamespace(
        id=link_id, engagement_id=engagement_id, document_id=document_id,
        finding_id=None, recommendation_id=None, rationale="Référentiel applicable",
        file_sha256=document.file_sha256, created_by_id=uuid4(), created_at=now,
    )
    event = SimpleNamespace(
        id=uuid4(), evidence_link_id=link_id, sequence_number=1, status="linked",
        comment="Preuve vérifiée et rattachée.", created_by_id=uuid4(), created_at=now,
    )
    engagement = SimpleNamespace(
        id=engagement_id, program_id=None, reference="AUD-EVID-REPORT",
        title="Audit avec preuves", audit_type="Interne", objectives=None, criteria=None,
        methodology=None, planned_start=None, planned_end=None, lead_auditor_id=None,
        created_by_id=uuid4(), status="in_progress", created_at=now, updated_at=now,
    )

    def scalar_result(items):
        result = Mock()
        result.scalars.return_value.all.return_value = items
        return result

    evidence_result = Mock()
    evidence_result.all.return_value = [(link, document)]
    db = Mock()
    db.scalar = AsyncMock(return_value=engagement)
    db.execute = AsyncMock(side_effect=[
        scalar_result([]), evidence_result, scalar_result([event]), scalar_result([]),
    ])
    actor = User(
        id=uuid4(), email="auditor@example.invalid", full_name="Auditor",
        role="auditor", password_hash="not-used", is_active=True,
    )

    report = await audits.get_engagement_report(
        engagement_id=engagement_id, db=db, current_user=actor
    )
    assert report["summary"]["evidence_links_total"] == 1
    assert report["evidence_links"][0]["document_title"] == "PSSI CTF"
    assert report["evidence_links"][0]["document_integrity_valid"] is True
    assert report["evidence_links"][0]["events"][0]["status"] == "linked"


@pytest.mark.asyncio
async def test_approved_pdf_is_blocked_when_linked_document_changes_after_snapshot():
    import hashlib
    import json
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    document_id = uuid4()
    original_bytes = b"approved evidence"
    original_digest = hashlib.sha256(original_bytes).hexdigest()
    snapshot = {
        "engagement": {"reference": "AUD-EVIDENCE-PDF"},
        "evidence_links": [{
            "document_id": str(document_id),
            "file_sha256": original_digest,
            "current_status": "linked",
        }],
    }
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    version = SimpleNamespace(
        id=uuid4(), snapshot=snapshot, version_number=1,
        snapshot_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    )
    approved_event = SimpleNamespace(status="approved", sequence_number=2)
    changed_document = SimpleNamespace(
        id=document_id, file_data=b"changed evidence", file_sha256=original_digest,
    )
    document_result = Mock()
    document_result.scalars.return_value.all.return_value = [changed_document]
    db = Mock()
    db.scalar = AsyncMock(side_effect=[version, approved_event])
    db.execute = AsyncMock(return_value=document_result)
    actor = User(
        id=uuid4(), email="pdf-reader@example.invalid", full_name="PDF reader",
        role="auditor", password_hash="not-used", is_active=True,
    )

    with pytest.raises(HTTPException) as error:
        await audits.download_approved_report_pdf(
            report_version_id=version.id, request=None, db=db, current_user=actor
        )
    assert error.value.status_code == 409
    assert "preuve documentaire active" in error.value.detail


@pytest.mark.asyncio
async def test_report_snapshot_does_not_bypass_restricted_document_acl(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    document_id = uuid4()
    version = SimpleNamespace(
        id=uuid4(),
        engagement_id=uuid4(),
        version_number=1,
        snapshot={"evidence_links": [{"document_id": str(document_id)}]},
        snapshot_sha256="not-relevant-to-this-access-check",
        created_by_id=uuid4(),
        created_at=None,
    )
    document = SimpleNamespace(id=document_id)
    rows = Mock()
    rows.scalars.return_value.all.return_value = [document]
    db = Mock()
    db.scalar = AsyncMock(return_value=version)
    db.execute = AsyncMock(return_value=rows)
    actor = User(
        id=uuid4(),
        email="auditor@example.invalid",
        full_name="Auditor",
        role="auditor",
        password_hash="not-used",
        is_active=True,
    )
    monkeypatch.setattr(audits, "can_read_document", lambda _user, _document: False)

    with pytest.raises(HTTPException) as error:
        await audits.get_report_version(
            report_version_id=version.id,
            db=db,
            current_user=actor,
        )

    assert error.value.status_code == 404
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_report_pdf_does_not_bypass_restricted_document_acl(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    document_id = uuid4()
    version = SimpleNamespace(
        id=uuid4(),
        snapshot={"evidence_links": [{"document_id": str(document_id)}]},
    )
    document = SimpleNamespace(id=document_id)
    rows = Mock()
    rows.scalars.return_value.all.return_value = [document]
    db = Mock()
    db.scalar = AsyncMock(return_value=version)
    db.execute = AsyncMock(return_value=rows)
    actor = User(
        id=uuid4(),
        email="auditor@example.invalid",
        full_name="Auditor",
        role="auditor",
        password_hash="not-used",
        is_active=True,
    )
    monkeypatch.setattr(audits, "can_read_document", lambda _user, _document: False)

    with pytest.raises(HTTPException) as error:
        await audits.download_approved_report_pdf(
            report_version_id=version.id,
            request=None,
            db=db,
            current_user=actor,
        )

    assert error.value.status_code == 404
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_restricted_document_acl_also_protects_audit_evidence_history(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.models.user import User

    evidence_link_id = uuid4()
    link = SimpleNamespace(id=evidence_link_id)
    document = SimpleNamespace(id=uuid4())
    link_result = Mock()
    link_result.first.return_value = (link, document)
    db = Mock()
    db.execute = AsyncMock(return_value=link_result)
    actor = User(
        id=uuid4(),
        email="auditor@example.invalid",
        full_name="Auditor",
        role="auditor",
        password_hash="not-used",
        is_active=True,
    )
    monkeypatch.setattr(audits, "can_read_document", lambda _user, _document: False)

    with pytest.raises(HTTPException) as error:
        await audits.list_audit_evidence_link_events(
            evidence_link_id=evidence_link_id,
            db=db,
            current_user=actor,
        )

    assert error.value.status_code == 404
    db.execute.assert_awaited_once()



@pytest.mark.asyncio
async def test_report_version_review_rejects_tampered_snapshot(monkeypatch):
    from types import SimpleNamespace
    from app.api.v1.endpoints import audits
    from app.schemas.audit import AuditReportVersionEventCreate
    from app.models.user import User

    version = SimpleNamespace(
        id=uuid4(),
        version_number=1,
        snapshot={"engagement": {"reference": "AUD-TAMPERED"}, "evidence_links": []},
        snapshot_sha256="0" * 64,
        created_by_id=uuid4(),
    )
    reviewer = User(
        id=uuid4(),
        email="reviewer@example.invalid",
        full_name="Independent reviewer",
        role="admin",
        password_hash="not-used",
        is_active=True,
    )
    db = Mock()
    db.scalar = AsyncMock(return_value=version)
    db.add = Mock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    monkeypatch.setattr(audits, "enqueue_audit_event", AsyncMock())

    with pytest.raises(HTTPException) as exc:
        await audits.add_report_version_event(
            report_version_id=version.id,
            payload=AuditReportVersionEventCreate(
                status="approved",
                comment="Revue indépendante et validation du rapport.",
            ),
            request=None,
            db=db,
            current_user=reviewer,
        )

    assert exc.value.status_code == 409
    db.add.assert_not_called()
    db.commit.assert_not_awaited()
