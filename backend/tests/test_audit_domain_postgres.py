"""PostgreSQL integration checks for immutable audit scope history."""
from __future__ import annotations

import os
from uuid import uuid4
import hashlib

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.audit import AuditEngagement, AuditFinding, AuditFindingDecision, AuditFindingEvent, AuditProgram, AuditScopeItem, AuditEvidenceLink, AuditEvidenceLinkEvent
from app.api.v1.endpoints.audits import create_engagement_evidence_link
from app.schemas.audit import AuditEvidenceLinkCreate
from app.models.user import User
from app.models.document import Document

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_audit_scope_is_append_only_and_supersession_is_single_use():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"audit-scope-{marker}@example.invalid",
                    full_name="Audit scope integration test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()

                program = AuditProgram(
                    code=f"AUD-{marker[:12]}",
                    title="Programme fixture",
                    created_by_id=actor.id,
                )
                session.add(program)
                await session.flush()

                engagement = AuditEngagement(
                    program_id=program.id,
                    reference=f"AUD-M-{marker[:12]}",
                    title="Mission fixture",
                    created_by_id=actor.id,
                )
                session.add(engagement)
                await session.flush()

                finding = AuditFinding(
                    engagement_id=engagement.id,
                    reference=f"F-{marker[:8]}",
                    title="Écart de maîtrise des accès",
                    severity="high",
                    criteria="Politique de contrôle des accès",
                    condition="Les revues périodiques ne sont pas tracées",
                    cause="Absence de procédure formalisée",
                    consequence="Maintien possible de droits excessifs",
                    created_by_id=actor.id,
                )
                session.add(finding)
                await session.flush()
                finding_id = finding.id

                response_event = AuditFindingEvent(
                    finding_id=finding_id,
                    event_type="management_response",
                    sequence_number=1,
                    content="La procédure corrective est en cours de formalisation.",
                    created_by_id=actor.id,
                )
                session.add(response_event)
                await session.flush()
                event_id = response_event.id

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditFindingEvent)
                            .where(AuditFindingEvent.id == event_id)
                            .values(content="Réponse altérée")
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditFindingEvent).where(AuditFindingEvent.id == event_id)
                        )

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditFinding)
                            .where(AuditFinding.id == finding_id)
                            .values(title="Constat altéré")
                        )

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditFinding).where(AuditFinding.id == finding_id)
                        )

                original = AuditScopeItem(
                    engagement_id=engagement.id,
                    item_type="application",
                    target_reference="APP-ERP",
                    description="Application ERP incluse",
                    is_included=True,
                    created_by_id=actor.id,
                )
                session.add(original)
                await session.flush()
                original_id = original.id

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditScopeItem)
                            .where(AuditScopeItem.id == original_id)
                            .values(description="Périmètre modifié sans historique")
                        )

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditScopeItem).where(AuditScopeItem.id == original_id)
                        )

                replacement = AuditScopeItem(
                    engagement_id=engagement.id,
                    item_type="application",
                    target_reference="APP-ERP",
                    description="Application ERP exclue après revue",
                    is_included=False,
                    supersedes_scope_item_id=original_id,
                    created_by_id=actor.id,
                )
                session.add(replacement)
                await session.flush()
                replacement_id = replacement.id

                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        session.add(AuditScopeItem(
                            engagement_id=engagement.id,
                            item_type="application",
                            target_reference="APP-ERP",
                            description="Deuxième remplacement interdit",
                            is_included=False,
                            supersedes_scope_item_id=original_id,
                            created_by_id=actor.id,
                        ))
                        await session.flush()

                persisted = await session.scalar(
                    select(AuditScopeItem).where(AuditScopeItem.id == original_id)
                )
                superseding = await session.scalar(
                    select(AuditScopeItem).where(AuditScopeItem.id == replacement_id)
                )
                assert persisted.description == "Application ERP incluse"
                assert superseding.supersedes_scope_item_id == original_id
                assert superseding.is_included is False

            await outer.rollback()
    finally:
        await engine.dispose()



@pytest.mark.asyncio
async def test_audit_finding_decisions_are_append_only():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"audit-decision-{marker}@example.invalid",
                    full_name="Audit decision integration test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                finding_author = User(
                    email=f"audit-finding-author-{marker}@example.invalid",
                    full_name="Audit finding author",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                respondent = User(
                    email=f"audit-respondent-{marker}@example.invalid",
                    full_name="Audit response integration test",
                    role="viewer",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add_all([actor, finding_author, respondent])
                await session.flush()
                program = AuditProgram(
                    code=f"DEC-{marker[:12]}",
                    title="Decision fixture",
                    created_by_id=actor.id,
                )
                session.add(program)
                await session.flush()
                engagement = AuditEngagement(
                    program_id=program.id,
                    reference=f"DEC-M-{marker[:12]}",
                    title="Decision mission fixture",
                    created_by_id=actor.id,
                )
                session.add(engagement)
                await session.flush()
                finding = AuditFinding(
                    engagement_id=engagement.id,
                    reference=f"DEC-F-{marker[:8]}",
                    title="Constat pour décision indépendante",
                    severity="moderate",
                    condition="La réponse doit être évaluée indépendamment.",
                    created_by_id=finding_author.id,
                )
                session.add(finding)
                await session.flush()
                response = AuditFindingEvent(
                    finding_id=finding.id,
                    event_type="management_response",
                    sequence_number=1,
                    content="Une action corrective est planifiée.",
                    created_by_id=respondent.id,
                )
                session.add(response)
                await session.flush()
                decision = AuditFindingDecision(
                    finding_id=finding.id,
                    response_event_id=response.id,
                    decision="accepted",
                    rationale="La réponse est suffisamment étayée.",
                    created_by_id=actor.id,
                )
                session.add(decision)
                await session.flush()
                decision_id = decision.id

                with pytest.raises(IntegrityError):
                    async with session.begin_nested():
                        session.add(AuditFindingDecision(
                            finding_id=finding.id,
                            response_event_id=response.id,
                            decision="rejected",
                            rationale="Deuxième décision pour la même réponse interdite.",
                            created_by_id=finding_author.id,
                        ))
                        await session.flush()

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditFindingDecision)
                            .where(AuditFindingDecision.id == decision_id)
                            .values(rationale="Motif altéré")
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditFindingDecision).where(
                                AuditFindingDecision.id == decision_id
                            )
                        )
            await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_recommendations_and_follow_up_events_are_immutable():
    from app.models.audit import AuditRecommendation, AuditRecommendationEvent
    from app.models.action_item import ActionItem, ActionStatus, Priority
    from app.models.risk import Risk

    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"audit-recommendation-{marker}@example.invalid",
                    full_name="Audit recommendation integration test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()
                program = AuditProgram(
                    code=f"REC-{marker[:12]}",
                    title="Recommendation programme fixture",
                    created_by_id=actor.id,
                )
                session.add(program)
                await session.flush()
                engagement = AuditEngagement(
                    program_id=program.id,
                    reference=f"REC-M-{marker[:12]}",
                    title="Recommendation mission fixture",
                    created_by_id=actor.id,
                )
                session.add(engagement)
                await session.flush()
                finding = AuditFinding(
                    engagement_id=engagement.id,
                    reference=f"REC-F-{marker[:8]}",
                    title="Constat de contrôle",
                    severity="high",
                    condition="Les revues périodiques ne sont pas documentées.",
                    created_by_id=actor.id,
                )
                session.add(finding)
                await session.flush()
                risk = Risk(
                    ref=f"REC-R-{marker[:8]}",
                    title="Risque de droits excessifs",
                    impact=2,
                    likelihood=3,
                    risk_level=6,
                    owner_id=actor.id,
                )
                other_risk = Risk(
                    ref=f"REC-R2-{marker[:8]}",
                    title="Risque de rupture de service",
                    impact=1,
                    likelihood=4,
                    risk_level=4,
                    owner_id=actor.id,
                )
                session.add_all([risk, other_risk])
                await session.flush()
                action = ActionItem(
                    risk_id=risk.id,
                    title="Mettre en place la revue trimestrielle",
                    status=ActionStatus.TODO,
                    priority=Priority.MEDIUM,
                )
                session.add(action)
                await session.flush()

                with pytest.raises(DBAPIError, match="recommendation risk"):
                    async with session.begin_nested():
                        session.add(AuditRecommendation(
                            finding_id=finding.id,
                            reference=f"REC-BAD-{marker[:8]}",
                            title="Lien incohérent",
                            description="Cette recommandation doit être rejetée par le trigger.",
                            priority="high",
                            risk_id=other_risk.id,
                            action_item_id=action.id,
                            created_by_id=actor.id,
                        ))
                        await session.flush()

                recommendation = AuditRecommendation(
                    finding_id=finding.id,
                    reference=f"REC-{marker[:8]}",
                    title="Formaliser les revues d'accès",
                    description="Définir une revue périodique et conserver les preuves.",
                    priority="high",
                    owner_id=actor.id,
                    risk_id=risk.id,
                    action_item_id=action.id,
                    created_by_id=actor.id,
                )
                session.add(recommendation)
                await session.flush()
                event = AuditRecommendationEvent(
                    recommendation_id=recommendation.id,
                    sequence_number=1,
                    status="accepted",
                    comment="Plan de traitement accepté.",
                    created_by_id=actor.id,
                )
                session.add(event)
                await session.flush()
                recommendation_id = recommendation.id
                event_id = event.id

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditRecommendation)
                            .where(AuditRecommendation.id == recommendation_id)
                            .values(title="Recommandation altérée")
                        )

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditRecommendation).where(
                                AuditRecommendation.id == recommendation_id
                            )
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditRecommendationEvent)
                            .where(AuditRecommendationEvent.id == event_id)
                            .values(comment="Historique altéré")
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditRecommendationEvent).where(
                                AuditRecommendationEvent.id == event_id
                            )
                        )
            await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_report_versions_and_review_events_are_immutable():
    from app.models.audit import AuditReportVersion, AuditReportVersionEvent
    import hashlib
    import json

    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"audit-report-version-{marker}@example.invalid",
                    full_name="Audit report version integration test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()
                program = AuditProgram(
                    code=f"RPT-{marker[:12]}",
                    title="Report version programme fixture",
                    created_by_id=actor.id,
                )
                session.add(program)
                await session.flush()
                engagement = AuditEngagement(
                    program_id=program.id,
                    reference=f"RPT-M-{marker[:12]}",
                    title="Report version mission fixture",
                    created_by_id=actor.id,
                )
                session.add(engagement)
                await session.flush()

                snapshot = {
                    "engagement": {"reference": engagement.reference},
                    "findings": [],
                    "summary": {"findings_total": 0},
                }
                canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                version = AuditReportVersion(
                    engagement_id=engagement.id,
                    version_number=1,
                    snapshot=snapshot,
                    snapshot_sha256=digest,
                    created_by_id=actor.id,
                )
                session.add(version)
                await session.flush()
                event = AuditReportVersionEvent(
                    report_version_id=version.id,
                    sequence_number=1,
                    status="submitted_for_review",
                    comment="Version soumise à revue indépendante.",
                    created_by_id=actor.id,
                )
                session.add(event)
                await session.flush()
                version_id, event_id = version.id, event.id

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditReportVersion)
                            .where(AuditReportVersion.id == version_id)
                            .values(snapshot={"engagement": {"reference": "tampered"}})
                        )

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditReportVersion).where(AuditReportVersion.id == version_id)
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditReportVersionEvent)
                            .where(AuditReportVersionEvent.id == event_id)
                            .values(comment="Historique altéré")
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditReportVersionEvent).where(
                                AuditReportVersionEvent.id == event_id
                            )
                        )

                persisted = await session.scalar(
                    select(AuditReportVersion).where(AuditReportVersion.id == version_id)
                )
                assert persisted.snapshot_sha256 == digest
                assert persisted.snapshot == snapshot
            await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_evidence_links_enforce_target_consistency_and_immutability():
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"audit-evidence-{marker}@example.invalid",
                    full_name="Audit evidence integration test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()

                program = AuditProgram(
                    code=f"EVD-{marker[:12]}",
                    title="Evidence programme fixture",
                    created_by_id=actor.id,
                )
                session.add(program)
                await session.flush()

                engagement_a = AuditEngagement(
                    program_id=program.id,
                    reference=f"EVD-A-{marker[:10]}",
                    title="Evidence mission A",
                    created_by_id=actor.id,
                )
                engagement_b = AuditEngagement(
                    program_id=program.id,
                    reference=f"EVD-B-{marker[:10]}",
                    title="Evidence mission B",
                    created_by_id=actor.id,
                )
                session.add_all([engagement_a, engagement_b])
                await session.flush()

                finding = AuditFinding(
                    engagement_id=engagement_a.id,
                    reference=f"EVD-F-{marker[:8]}",
                    title="Evidence target finding",
                    severity="moderate",
                    criteria="Documented control",
                    condition="Evidence relation test",
                    created_by_id=actor.id,
                )
                session.add(finding)
                await session.flush()

                raw_file = b"immutable audit evidence fixture"
                document = Document(
                    title="Evidence fixture",
                    doc_type="PSSI",
                    filename=f"evidence-{marker[:12]}.pdf",
                    file_data=raw_file,
                    file_sha256=hashlib.sha256(raw_file).hexdigest(),
                    owner_id=actor.id,
                    file_size_kb=1,
                    mime_type="application/pdf",
                    is_indexed=False,
                )
                session.add(document)
                await session.flush()

                invalid_link = AuditEvidenceLink(
                    engagement_id=engagement_b.id,
                    document_id=document.id,
                    file_sha256=document.file_sha256,
                    finding_id=finding.id,
                    rationale="Must be rejected because target belongs to another mission",
                    created_by_id=actor.id,
                )
                with pytest.raises(DBAPIError, match="must belong to the linked engagement"):
                    async with session.begin_nested():
                        session.add(invalid_link)
                        await session.flush()

                valid_link = AuditEvidenceLink(
                    engagement_id=engagement_a.id,
                    document_id=document.id,
                    file_sha256=document.file_sha256,
                    finding_id=finding.id,
                    rationale="Evidence supports the finding",
                    created_by_id=actor.id,
                )
                session.add(valid_link)
                await session.flush()
                link_id = valid_link.id

                link_event = AuditEvidenceLinkEvent(
                    evidence_link_id=link_id,
                    sequence_number=1,
                    status="linked",
                    comment="Evidence attached to the finding",
                    created_by_id=actor.id,
                )
                session.add(link_event)
                await session.flush()
                event_id = link_event.id

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditEvidenceLink)
                            .where(AuditEvidenceLink.id == link_id)
                            .values(rationale="Tampered rationale")
                        )

                with pytest.raises(DBAPIError, match="immutable"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditEvidenceLink).where(AuditEvidenceLink.id == link_id)
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            update(AuditEvidenceLinkEvent)
                            .where(AuditEvidenceLinkEvent.id == event_id)
                            .values(comment="Tampered event")
                        )

                with pytest.raises(DBAPIError, match="append-only"):
                    async with session.begin_nested():
                        await session.execute(
                            delete(AuditEvidenceLinkEvent).where(
                                AuditEvidenceLinkEvent.id == event_id
                            )
                        )
            await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_evidence_cannot_link_finding_from_another_engagement(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.endpoints.audits.enqueue_audit_event",
        __import__("unittest.mock", fromlist=["AsyncMock"]).AsyncMock(),
    )
    engine = create_async_engine(DATABASE_URL, pool_size=2, max_overflow=0)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            sessions = async_sessionmaker(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            marker = uuid4().hex
            async with sessions() as session:
                actor = User(
                    email=f"audit-cross-scope-{marker}@example.invalid",
                    full_name="Audit cross-engagement scope test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()

                owner_engagement = AuditEngagement(
                    reference=f"AUD-A-{marker[:12]}",
                    title="Mission propriétaire du chemin",
                    created_by_id=actor.id,
                )
                foreign_engagement = AuditEngagement(
                    reference=f"AUD-B-{marker[:12]}",
                    title="Mission propriétaire du constat",
                    created_by_id=actor.id,
                )
                session.add_all([owner_engagement, foreign_engagement])
                await session.flush()

                finding = AuditFinding(
                    engagement_id=foreign_engagement.id,
                    reference=f"F-{marker[:8]}",
                    title="Constat d'une autre mission",
                    severity="high",
                    condition="Le constat appartient exclusivement à la mission B.",
                    created_by_id=actor.id,
                )
                document_bytes = b"%PDF-1.7 audit cross-engagement evidence"
                document = Document(
                    title="Preuve audit inter-missions",
                    doc_type="PSSI",
                    filename=f"audit-cross-scope-{marker}.pdf",
                    file_data=document_bytes,
                    file_sha256=hashlib.sha256(document_bytes).hexdigest(),
                )
                session.add_all([finding, document])
                await session.flush()

                request = Request({
                    "type": "http",
                    "method": "POST",
                    "path": f"/audits/engagements/{owner_engagement.id}/evidence",
                    "headers": [(b"user-agent", b"phase0-audit-cross-scope-postgres-test")],
                    "client": ("127.0.0.1", 12345),
                    "server": ("localhost", 80),
                    "scheme": "http",
                    "query_string": b"",
                })
                with pytest.raises(HTTPException) as exc:
                    await create_engagement_evidence_link(
                        owner_engagement.id,
                        AuditEvidenceLinkCreate(
                            document_id=document.id,
                            finding_id=finding.id,
                            rationale="Vérification du cloisonnement entre missions d'audit",
                        ),
                        request=request,
                        db=session,
                        current_user=actor,
                    )
                assert exc.value.status_code == 404
                assert "dans cette mission" in exc.value.detail

                linked = await session.scalar(
                    select(AuditEvidenceLink.id).where(
                        AuditEvidenceLink.engagement_id == owner_engagement.id,
                        AuditEvidenceLink.document_id == document.id,
                    )
                )
                assert linked is None
            await outer.rollback()
    finally:
        await engine.dispose()
