"""PostgreSQL regression for document ACLs in immutable audit report snapshots."""
from __future__ import annotations

import hashlib
import json
import os
from uuid import uuid4

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.endpoints.audits import get_report_version, list_report_version_events, add_report_version_event
from app.schemas.audit import AuditReportVersionEventCreate
from app.models.audit import AuditEngagement, AuditReportVersion
from app.models.document import Document
from app.models.user import User

DATABASE_URL = os.getenv("PGCC_INTEGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not DATABASE_URL,
    reason="PGCC_INTEGRATION_DATABASE_URL not configured; requires migrated PostgreSQL",
)


@pytest.mark.asyncio
async def test_audit_report_snapshot_enforces_source_document_acl():
    """A frozen report must not disclose restricted document metadata to a viewer."""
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
                creator = User(
                    email=f"audit-snapshot-acl-{marker}@example.invalid",
                    full_name="Audit snapshot ACL test",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                viewer = User(
                    email=f"audit-snapshot-viewer-{marker}@example.invalid",
                    full_name="Audit snapshot viewer",
                    role="viewer",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add_all([creator, viewer])
                await session.flush()

                engagement = AuditEngagement(
                    reference=f"AUD-SNAP-{marker[:10]}",
                    title="Mission de test ACL instantané",
                    created_by_id=creator.id,
                )
                session.add(engagement)
                await session.flush()

                restricted_bytes = b"%PDF-1.7 restricted audit contract"
                internal_bytes = b"%PDF-1.7 internal audit procedure"
                restricted = Document(
                    title="Contrat confidentiel",
                    doc_type="CONTRAT",
                    filename=f"audit-snapshot-restricted-{marker}.pdf",
                    file_data=restricted_bytes,
                    file_sha256=hashlib.sha256(restricted_bytes).hexdigest(),
                    file_size_kb=1,
                    mime_type="application/pdf",
                    is_indexed=False,
                )
                internal = Document(
                    title="Procedure interne",
                    doc_type="PROCEDURE",
                    filename=f"audit-snapshot-internal-{marker}.pdf",
                    file_data=internal_bytes,
                    file_sha256=hashlib.sha256(internal_bytes).hexdigest(),
                    file_size_kb=1,
                    mime_type="application/pdf",
                    is_indexed=False,
                )
                session.add_all([restricted, internal])
                await session.flush()

                restricted_snapshot = {
                    "evidence_links": [{"document_id": str(restricted.id)}]
                }
                internal_snapshot = {
                    "evidence_links": [{"document_id": str(internal.id)}]
                }

                def digest(snapshot: dict) -> str:
                    canonical = json.dumps(
                        snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    )
                    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

                restricted_version = AuditReportVersion(
                    engagement_id=engagement.id,
                    version_number=1,
                    snapshot=restricted_snapshot,
                    snapshot_sha256=digest(restricted_snapshot),
                    created_by_id=creator.id,
                )
                internal_version = AuditReportVersion(
                    engagement_id=engagement.id,
                    version_number=2,
                    snapshot=internal_snapshot,
                    snapshot_sha256=digest(internal_snapshot),
                    created_by_id=creator.id,
                )
                session.add_all([restricted_version, internal_version])
                await session.flush()

                with pytest.raises(HTTPException) as denied:
                    await get_report_version(
                        restricted_version.id,
                        db=session,
                        current_user=viewer,
                    )
                assert denied.value.status_code == 404

                with pytest.raises(HTTPException) as denied_events:
                    await list_report_version_events(
                        restricted_version.id, db=session, current_user=viewer
                    )
                assert denied_events.value.status_code == 404

                request = Request({
                    "type": "http", "method": "POST", "path": "/audits/report-versions/events",
                    "headers": [], "client": ("127.0.0.1", 1234),
                    "server": ("test", 80), "scheme": "http", "query_string": b"",
                })
                with pytest.raises(HTTPException) as denied_review:
                    await add_report_version_event(
                        restricted_version.id,
                        AuditReportVersionEventCreate(
                            status="changes_requested",
                            comment="Revue impossible sans accès aux documents sources.",
                        ),
                        request=request,
                        db=session,
                        current_user=viewer,
                    )
                assert denied_review.value.status_code == 404

                allowed = await get_report_version(
                    internal_version.id,
                    db=session,
                    current_user=viewer,
                )
                assert allowed["integrity_valid"] is True
                assert allowed["snapshot"]["evidence_links"][0]["document_id"] == str(internal.id)

            await outer.rollback()
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_audit_report_version_listing_filters_restricted_snapshot_documents():
    """Version listings must not leak metadata from inaccessible source documents."""
    from app.api.v1.endpoints.audits import list_engagement_report_versions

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
                creator = User(
                    email=f"audit-version-list-creator-{marker}@example.invalid",
                    full_name="Audit version list creator",
                    role="admin",
                    password_hash="not-used",
                    is_active=True,
                )
                viewer = User(
                    email=f"audit-version-list-viewer-{marker}@example.invalid",
                    full_name="Audit version list viewer",
                    role="viewer",
                    password_hash="not-used",
                    is_active=True,
                )
                session.add_all([creator, viewer])
                await session.flush()
                engagement = AuditEngagement(
                    reference=f"AUD-LIST-{marker[:10]}",
                    title="Mission de test ACL liste versions",
                    created_by_id=creator.id,
                )
                session.add(engagement)
                await session.flush()

                restricted_bytes = b"%PDF-1.7 restricted"
                internal_bytes = b"%PDF-1.7 internal"
                restricted = Document(
                    title="Contrat confidentiel liste",
                    doc_type="CONTRAT",
                    filename=f"audit-version-list-restricted-{marker}.pdf",
                    file_data=restricted_bytes,
                    file_sha256=hashlib.sha256(restricted_bytes).hexdigest(),
                    file_size_kb=1,
                    mime_type="application/pdf",
                    is_indexed=False,
                )
                internal = Document(
                    title="Procedure interne liste",
                    doc_type="PROCEDURE",
                    filename=f"audit-version-list-internal-{marker}.pdf",
                    file_data=internal_bytes,
                    file_sha256=hashlib.sha256(internal_bytes).hexdigest(),
                    file_size_kb=1,
                    mime_type="application/pdf",
                    is_indexed=False,
                )
                session.add_all([restricted, internal])
                await session.flush()

                snapshots = [
                    {"evidence_links": [{"document_id": str(restricted.id)}]},
                    {"evidence_links": [{"document_id": str(internal.id)}]},
                ]
                versions = []
                for number, snapshot in enumerate(snapshots, start=1):
                    canonical = json.dumps(
                        snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=False
                    )
                    versions.append(AuditReportVersion(
                        engagement_id=engagement.id,
                        version_number=number,
                        snapshot=snapshot,
                        snapshot_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                        created_by_id=creator.id,
                    ))
                session.add_all(versions)
                await session.flush()

                visible = await list_engagement_report_versions(
                    engagement_id=engagement.id,
                    limit=50,
                    offset=0,
                    db=session,
                    current_user=viewer,
                )

                assert [version.id for version in visible] == [versions[1].id]
                assert str(restricted.id) not in json.dumps(visible[0].snapshot)

            await outer.rollback()
    finally:
        await engine.dispose()
