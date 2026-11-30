"""PostgreSQL IDOR regression tests for supplier-scoped child resources."""
from __future__ import annotations

import os
from datetime import date
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.endpoints.suppliers import (
    SupplierAssessmentAnswers,
    SupplierContactUpdate,
    SupplierContractUpdate,
    list_supplier_contract_versions,
    save_supplier_assessment_answers,
    update_supplier_contact,
    update_supplier_contract,
)
from app.models.supplier import (
    Supplier,
    SupplierAssessment,
    SupplierContact,
    SupplierContract,
    SupplierContractVersion,
)
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


def _request(method: str, path: str) -> Request:
    return Request({
        "type": "http",
        "method": method,
        "path": path,
        "headers": [(b"user-agent", b"phase0-supplier-child-scope-postgres-test")],
        "client": ("127.0.0.1", 12345),
        "server": ("localhost", 80),
        "scheme": "http",
        "query_string": b"",
    })


@pytest.mark.asyncio
async def test_supplier_child_resources_cannot_be_accessed_through_another_supplier(monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.endpoints.suppliers.enqueue_audit_event",
        AsyncMock(),
    )
    engine = create_async_engine(DATABASE_URL, pool_size=3, max_overflow=0)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = uuid4()
    suffix = uuid4().hex
    owner_supplier = None
    foreign_supplier = None
    contact = None
    contract = None
    assessment = None
    try:
        async with sessions() as setup:
            actor = User(
                id=actor_id,
                email=f"phase0-child-scope-{suffix}@example.invalid",
                full_name="Supplier child scope integration test",
                role="admin",
                password_hash="not-used",
                must_change_password=False,
                is_active=True,
                mfa_enabled=True,
            )
            owner_supplier = Supplier(
                code=f"PH0-SCOPE-A-{suffix[:10]}",
                legal_name="Supplier owning the parent URL",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            foreign_supplier = Supplier(
                code=f"PH0-SCOPE-B-{suffix[:10]}",
                legal_name="Supplier owning the child resources",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            setup.add_all([actor, owner_supplier, foreign_supplier])
            await setup.flush()

            contact = SupplierContact(
                supplier_id=foreign_supplier.id,
                full_name="Contact belonging to supplier B",
                contact_type="Sécurité",
                is_active=True,
            )
            contract = SupplierContract(
                supplier_id=foreign_supplier.id,
                reference=f"PH0-SCOPE-CONTRACT-{suffix[:10]}",
                title="Contract belonging to supplier B",
                contract_type="Service",
                start_date=date(2026, 1, 1),
            )
            assessment = SupplierAssessment(
                supplier_id=foreign_supplier.id,
                assessment_type="Initiale",
                scope="Contrôle d'accès inter-fournisseurs",
                questionnaire_version="phase0-scope-test-v1",
                questionnaire_snapshot=[{
                    "id": "scope",
                    "label": "Contrôle de périmètre fournisseur",
                    "weight": 1,
                    "max_score": 5,
                    "required": True,
                }],
                answers=[],
                assessed_by_id=actor_id,
            )
            setup.add_all([contact, contract, assessment])
            await setup.commit()

        async with sessions() as db:
            actor = await db.get(User, actor_id)

            with pytest.raises(HTTPException) as contact_error:
                await update_supplier_contact(
                    owner_supplier.id,
                    contact.id,
                    SupplierContactUpdate(full_name="Unauthorized cross-supplier change"),
                    request=_request("PATCH", f"/suppliers/{owner_supplier.id}/contacts/{contact.id}"),
                    db=db,
                    current_user=actor,
                )
            assert contact_error.value.status_code == 404

            with pytest.raises(HTTPException) as contract_error:
                await update_supplier_contract(
                    owner_supplier.id,
                    contract.id,
                    SupplierContractUpdate(
                        title="Unauthorized cross-supplier contract change",
                        change_reason="Cross-supplier scope regression test",
                    ),
                    request=_request("PATCH", f"/suppliers/{owner_supplier.id}/contracts/{contract.id}"),
                    db=db,
                    current_user=actor,
                )
            assert contract_error.value.status_code == 404

            with pytest.raises(HTTPException) as versions_error:
                await list_supplier_contract_versions(
                    owner_supplier.id,
                    contract.id,
                    db=db,
                    current_user=actor,
                )
            assert versions_error.value.status_code == 404

            with pytest.raises(HTTPException) as assessment_error:
                await save_supplier_assessment_answers(
                    owner_supplier.id,
                    assessment.id,
                    SupplierAssessmentAnswers(answers=[]),
                    request=_request(
                        "PUT",
                        f"/suppliers/{owner_supplier.id}/assessments/{assessment.id}/answers",
                    ),
                    db=db,
                    current_user=actor,
                )
            assert assessment_error.value.status_code == 404
            await db.rollback()

        async with sessions() as verify:
            stored_contact = await verify.get(SupplierContact, contact.id)
            assert stored_contact is not None
            assert stored_contact.supplier_id == foreign_supplier.id
            assert stored_contact.full_name == "Contact belonging to supplier B"

            stored_contract = await verify.get(SupplierContract, contract.id)
            assert stored_contract is not None
            assert stored_contract.supplier_id == foreign_supplier.id
            assert stored_contract.title == "Contract belonging to supplier B"

            stored_assessment = await verify.get(SupplierAssessment, assessment.id)
            assert stored_assessment is not None
            assert stored_assessment.supplier_id == foreign_supplier.id
            assert stored_assessment.answers == []
            versions = (
                await verify.execute(
                    select(SupplierContractVersion)
                    .where(SupplierContractVersion.contract_id == contract.id)
                )
            ).scalars().all()
            assert versions == []
    finally:
        async with sessions() as cleanup:
            # Isolate fixture teardown from append-only history triggers.
            await cleanup.execute(text("SET LOCAL session_replication_role = replica"))
            if contract is not None:
                await cleanup.execute(
                    delete(SupplierContractVersion).where(SupplierContractVersion.contract_id == contract.id)
                )
                await cleanup.execute(delete(SupplierContract).where(SupplierContract.id == contract.id))
            if contact is not None:
                await cleanup.execute(delete(SupplierContact).where(SupplierContact.id == contact.id))
            if assessment is not None:
                await cleanup.execute(delete(SupplierAssessment).where(SupplierAssessment.id == assessment.id))
            if owner_supplier is not None:
                await cleanup.execute(delete(Supplier).where(Supplier.id == owner_supplier.id))
            if foreign_supplier is not None:
                await cleanup.execute(delete(Supplier).where(Supplier.id == foreign_supplier.id))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.commit()
        await engine.dispose()
