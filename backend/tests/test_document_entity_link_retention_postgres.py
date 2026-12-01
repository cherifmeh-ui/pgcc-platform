"""PostgreSQL regression test for generic EntityLink document references."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1.endpoints.documents import delete_document
from app.models.document import Document
from app.models.entity_link import EntityLink, EntityType, LinkType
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
        "path": "/documents/phase0-entity-link-retention",
        "headers": [(b"user-agent", b"phase0-entity-link-retention-postgres-test")],
        "client": ("127.0.0.1", 12345),
        "server": ("localhost", 80),
        "scheme": "http",
        "query_string": b"",
    })


@pytest.mark.asyncio
async def test_ged_delete_is_blocked_by_generic_entity_link_document_reference():
    engine = create_async_engine(DATABASE_URL, pool_size=3, max_overflow=0)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    actor_id = uuid4()
    document_id = uuid4()
    entity_link_id = uuid4()
    target_entity_link_id = uuid4()
    try:
        async with sessions() as setup:
            actor = User(
                id=actor_id,
                email=f"phase0-entity-link-{actor_id.hex}@example.invalid",
                full_name="Entity link retention integration test",
                role="admin",
                password_hash="not-used",
                must_change_password=False,
                is_active=True,
                mfa_enabled=True,
            )
            document = Document(
                id=document_id,
                title="Document referenced by generic entity link",
                doc_type="PSSI",
                filename=f"phase0-entity-link-{actor_id.hex}.pdf",
                file_data=b"%PDF-1.7 entity link",
                file_sha256="3" * 64,
            )
            source_link = EntityLink(
                id=entity_link_id,
                source_id=document_id,
                source_type=EntityType.DOCUMENT,
                target_id=uuid4(),
                target_type=EntityType.RISK,
                link_type=LinkType.REFERENCES,
                confidence_score=100,
            )
            target_link = EntityLink(
                id=target_entity_link_id,
                source_id=uuid4(),
                source_type=EntityType.RISK,
                target_id=document_id,
                target_type=EntityType.DOCUMENT,
                link_type=LinkType.REFERENCES,
                confidence_score=100,
            )
            setup.add_all([actor, document, source_link, target_link])
            await setup.commit()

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
            assert "relation inter-entités" in exc.value.detail
            await db.rollback()

        async with sessions() as verify:
            assert await verify.get(Document, document_id) is not None
            assert await verify.get(EntityLink, entity_link_id) is not None
            assert await verify.get(EntityLink, target_entity_link_id) is not None
    finally:
        async with sessions() as cleanup:
            await cleanup.execute(delete(EntityLink).where(EntityLink.id.in_([entity_link_id, target_entity_link_id])))
            await cleanup.execute(delete(Document).where(Document.id == document_id))
            await cleanup.execute(delete(User).where(User.id == actor_id))
            await cleanup.commit()
        await engine.dispose()
