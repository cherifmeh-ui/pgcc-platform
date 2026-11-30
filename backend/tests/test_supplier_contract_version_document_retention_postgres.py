"""PostgreSQL regression test for historical supplier contract document retention."""
from __future__ import annotations

import hashlib
import os
from datetime import date
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.endpoints.documents import delete_document
from app.api.v1.endpoints.suppliers import SupplierContractUpdate, update_supplier_contract
from app.models.document import Document
from app.models.supplier import Supplier, SupplierContract, SupplierContractVersion
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


def _request(method: str = "DELETE", path: str = "/documents/phase0-supplier-contract-version") -> Request:
    return Request({
        "type": "http",
        "method": method,
        "path": path,
        "headers": [(b"user-agent", b"phase0-contract-version-retention-postgres-test")],
        "client": ("127.0.0.1", 12345),
        "server": ("localhost", 80),
        "scheme": "http",
        "query_string": b"",
    })


@pytest.mark.asyncio
async def test_ged_delete_is_blocked_by_historical_supplier_contract_version_snapshot(monkeypatch):
    monkeypatch.setattr("app.api.v1.endpoints.suppliers.enqueue_audit_event", AsyncMock())
    engine = create_async_engine(DATABASE_URL, pool_size=3, max_overflow=0)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = uuid4()
    historical_document_id = uuid4()
    current_document_id = uuid4()
    supplier = None
    contract = None
    version = None
    try:
        async with sessions() as setup:
            actor = User(
                id=actor_id,
                email=f"phase0-contract-history-{actor_id.hex}@example.invalid",
                full_name="Supplier contract history retention integration test",
                role="admin",
                password_hash="not-used",
                must_change_password=False,
                is_active=True,
                mfa_enabled=True,
            )
            supplier = Supplier(
                code=f"PH0-CH-{actor_id.hex[:12]}",
                legal_name="Phase 0 contract history supplier",
                status="Approuvé",
                criticality="Moyenne",
                dependency_level="Moyenne",
            )
            historical_document = Document(
                id=historical_document_id,
                title="Superseded supplier contract",
                doc_type="CONTRAT",
                filename=f"phase0-contract-old-{actor_id.hex}.pdf",
                file_data=b"%PDF-1.7 historical",
                file_sha256=hashlib.sha256(b"%PDF-1.7 historical").hexdigest(),
            )
            current_document = Document(
                id=current_document_id,
                title="Current supplier contract",
                doc_type="CONTRAT",
                filename=f"phase0-contract-current-{actor_id.hex}.pdf",
                file_data=b"%PDF-1.7 current",
                file_sha256=hashlib.sha256(b"%PDF-1.7 current").hexdigest(),
            )
            setup.add_all([actor, supplier, historical_document, current_document])
            await setup.flush()

            contract = SupplierContract(
                supplier_id=supplier.id,
                reference=f"PH0-CONTRACT-{actor_id.hex[:12]}",
                title="Supplier master services agreement",
                contract_type="Service",
                start_date=date(2026, 1, 1),
                document_id=historical_document_id,
            )
            setup.add(contract)
            await setup.flush()

            version = SupplierContractVersion(
                contract_id=contract.id,
                version_number=1,
                change_type="Création",
                snapshot={
                    "reference": contract.reference,
                    "title": contract.title,
                    "document_id": str(historical_document_id),
                },
                source_kind="create_api",
                changed_by_id=actor_id,
            )
            setup.add(version)
            await setup.commit()

        async with sessions() as db:
            actor = await db.get(User, actor_id)
            updated_contract = await update_supplier_contract(
                supplier.id,
                contract.id,
                SupplierContractUpdate(
                    document_id=current_document_id,
                    change_reason="Remplacement du document contractuel",
                ),
                request=_request("PATCH", f"/suppliers/{supplier.id}/contracts/{contract.id}"),
                db=db,
                current_user=actor,
            )
            assert updated_contract.document_id == current_document_id

            with pytest.raises(HTTPException) as exc:
                await delete_document(
                    str(historical_document_id),
                    request=_request(),
                    db=db,
                    current_user=actor,
                )
            assert exc.value.status_code == 409
            assert "historique d'un contrat fournisseur" in exc.value.detail
            await db.rollback()

        async with sessions() as verify:
            assert await verify.get(Document, historical_document_id) is not None
            stored_version = await verify.get(SupplierContractVersion, version.id)
            assert stored_version is not None
            assert stored_version.snapshot["document_id"] == str(historical_document_id)
            versions = (
                await verify.execute(
                    select(SupplierContractVersion)
                    .where(SupplierContractVersion.contract_id == contract.id)
                    .order_by(SupplierContractVersion.version_number)
                )
            ).scalars().all()
            assert len(versions) == 2
            assert versions[1].snapshot["document_id"] == str(current_document_id)
            stored_contract = await verify.get(SupplierContract, contract.id)
            assert stored_contract is not None
            assert stored_contract.document_id == current_document_id
    finally:
        async with sessions() as cleanup:
            # This isolated PostgreSQL test role owns the test schema. Bypass
            # append-only triggers only inside this cleanup transaction so
            # immutable history can be removed after assertions without
            # weakening production/application deletion paths.
            await cleanup.execute(text("SET LOCAL session_replication_role = replica"))
            if contract is not None:
                await cleanup.execute(
                    delete(SupplierContractVersion).where(SupplierContractVersion.contract_id == contract.id)
                )
                await cleanup.execute(delete(SupplierContract).where(SupplierContract.id == contract.id))
            await cleanup.execute(delete(Document).where(Document.id.in_([historical_document_id, current_document_id])))
            if supplier is not None:
                await cleanup.execute(delete(Supplier).where(Supplier.id == supplier.id))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.commit()
        await engine.dispose()
