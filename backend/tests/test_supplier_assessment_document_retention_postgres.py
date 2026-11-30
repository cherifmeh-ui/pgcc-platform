"""PostgreSQL regression test for supplier assessment evidence retention."""
from __future__ import annotations

import hashlib
import os
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.endpoints.documents import delete_document
from app.api.v1.endpoints.suppliers import AssessmentAnswer, SupplierAssessmentAnswers, save_supplier_assessment_answers
from app.models.document import Document
from app.models.supplier import Supplier, SupplierAssessment
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


def _request() -> Request:
    return Request({
        "type": "http",
        "method": "DELETE",
        "path": "/documents/phase0-supplier-evidence",
        "headers": [(b"user-agent", b"phase0-supplier-evidence-postgres-test")],
        "client": ("127.0.0.1", 12345),
        "server": ("localhost", 80),
        "scheme": "http",
        "query_string": b"",
    })


@pytest.mark.asyncio
async def test_ged_delete_is_blocked_by_jsonb_supplier_assessment_evidence(monkeypatch):
    engine = create_async_engine(DATABASE_URL, pool_size=3, max_overflow=0)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = uuid4()
    document_id = uuid4()
    supplier = None
    assessment = None
    try:
        async with sessions() as setup:
            actor = User(
                id=actor_id,
                email=f"phase0-supplier-proof-{actor_id.hex}@example.invalid",
                full_name="Supplier evidence retention integration test",
                role="admin",
                password_hash="not-used",
                must_change_password=False,
                is_active=True,
                mfa_enabled=True,
            )
            supplier = Supplier(
                code=f"PH0-EV-{actor_id.hex[:12]}",
                legal_name="Phase 0 evidence retention supplier",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            document = Document(
                id=document_id,
                title="Supplier assessment evidence",
                doc_type="CONTRAT",
                filename=f"phase0-supplier-evidence-{actor_id.hex}.pdf",
                file_data=b"%PDF-1.7 test",
                file_sha256=hashlib.sha256(b"%PDF-1.7 test").hexdigest(),
            )
            setup.add_all([actor, supplier, document])
            await setup.flush()
            assessment = SupplierAssessment(
                supplier_id=supplier.id,
                assessment_type="Initiale",
                scope="Validation de la sécurité du fournisseur",
                questionnaire_version="phase0-test-v1",
                questionnaire_snapshot=[{
                    "id": "evidence",
                    "label": "Preuve documentaire",
                    "weight": 1,
                    "max_score": 5,
                    "required": True,
                }],
                answers=[],
                assessed_by_id=actor_id,
            )
            setup.add(assessment)
            await setup.commit()

        monkeypatch.setattr(
            "app.api.v1.endpoints.suppliers.enqueue_audit_event",
            AsyncMock(),
        )
        async with sessions() as db:
            actor = await db.get(User, actor_id)
            saved = await save_supplier_assessment_answers(
                supplier.id,
                assessment.id,
                SupplierAssessmentAnswers(answers=[
                    AssessmentAnswer(
                        question_id="evidence",
                        score=5,
                        comment="Preuve conservée",
                        evidence_document_id=document_id,
                    )
                ]),
                request=Request({
                    "type": "http",
                    "method": "PUT",
                    "path": f"/suppliers/{supplier.id}/assessments/{assessment.id}/answers",
                    "headers": [(b"user-agent", b"phase0-supplier-evidence-postgres-test")],
                    "client": ("127.0.0.1", 12345),
                    "server": ("localhost", 80),
                    "scheme": "http",
                    "query_string": b"",
                }),
                db=db,
                current_user=actor,
            )
            assert saved.answers[0]["evidence_document_id"] == str(document_id)

        async with sessions() as db:
            actor = await db.get(User, actor_id)
            with pytest.raises(HTTPException) as exc:
                await delete_document(
                    str(document_id),
                    request=_request(),
                    db=db,
                    current_user=actor,
                )
            assert exc.value.status_code == 409
            await db.rollback()

        async with sessions() as verify:
            assert await verify.get(Document, document_id) is not None
            stored = await verify.get(SupplierAssessment, assessment.id)
            assert stored is not None
            assert stored.answers[0]["evidence_document_id"] == str(document_id)
    finally:
        async with sessions() as cleanup:
            if assessment is not None:
                await cleanup.execute(delete(SupplierAssessment).where(SupplierAssessment.id == assessment.id))
            await cleanup.execute(delete(Document).where(Document.id == document_id))
            if supplier is not None:
                await cleanup.execute(delete(Supplier).where(Supplier.id == supplier.id))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.commit()
        await engine.dispose()
