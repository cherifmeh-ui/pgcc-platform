"""PostgreSQL IDOR regression for audit recommendation evidence scope."""
from __future__ import annotations

import hashlib
import os
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.endpoints.audits import create_engagement_evidence_link
from app.models.audit import (
    AuditEngagement,
    AuditEvidenceLink,
    AuditFinding,
    AuditRecommendation,
)
from app.models.document import Document
from app.models.user import User
from app.schemas.audit import AuditEvidenceLinkCreate

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_audit_evidence_cannot_link_recommendation_from_another_engagement():
    """A recommendation ID from engagement B must not be accepted under engagement A."""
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
                    email=f"audit-recommendation-scope-{marker}@example.invalid",
                    full_name="Audit recommendation scope test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add(actor)
                await session.flush()

                owner_engagement = AuditEngagement(
                    reference=f"AUD-REC-A-{marker[:10]}",
                    title="Mission propriétaire du chemin",
                    created_by_id=actor.id,
                )
                foreign_engagement = AuditEngagement(
                    reference=f"AUD-REC-B-{marker[:10]}",
                    title="Mission propriétaire de la recommandation",
                    created_by_id=actor.id,
                )
                session.add_all([owner_engagement, foreign_engagement])
                await session.flush()

                finding = AuditFinding(
                    engagement_id=foreign_engagement.id,
                    reference=f"F-REC-{marker[:8]}",
                    title="Constat d'une autre mission",
                    severity="high",
                    condition="La recommandation appartient exclusivement à la mission B.",
                    created_by_id=actor.id,
                )
                session.add(finding)
                await session.flush()

                recommendation = AuditRecommendation(
                    finding_id=finding.id,
                    reference=f"R-REC-{marker[:8]}",
                    title="Recommandation hors périmètre",
                    description="Cette recommandation ne doit pas être rattachée à la mission A.",
                    priority="high",
                    created_by_id=actor.id,
                )
                document_bytes = b"%PDF-1.7 audit cross-engagement recommendation evidence"
                document = Document(
                    title="Preuve audit inter-missions",
                    doc_type="PSSI",
                    filename=f"audit-recommendation-scope-{marker}.pdf",
                    file_data=document_bytes,
                    file_sha256=hashlib.sha256(document_bytes).hexdigest(),
                )
                session.add_all([recommendation, document])
                await session.flush()

                request = Request({
                    "type": "http",
                    "method": "POST",
                    "path": f"/audits/engagements/{owner_engagement.id}/evidence",
                    "headers": [(b"user-agent", b"phase0-audit-recommendation-scope-test")],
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
                            recommendation_id=recommendation.id,
                            rationale="Vérification du cloisonnement des recommandations entre missions",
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
