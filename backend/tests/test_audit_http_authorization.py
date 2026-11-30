"""HTTP-level RBAC regression tests for the audit API."""
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.api.v1.endpoints import audits as audits_endpoint


def _client_for_role(role: str, db):
    app = FastAPI()
    app.include_router(audits_endpoint.router, prefix="/api/v1")

    async def current_user():
        return MagicMock(
            id=uuid4(),
            email=f"{role}@example.invalid",
            role=role,
        )

    async def database():
        yield db

    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_db] = database
    return TestClient(app)


def test_viewer_cannot_read_audit_programs_over_http_before_database_access():
    db = AsyncMock()

    with _client_for_role("viewer", db) as client:
        response = client.get("/api/v1/audits/programs")

    assert response.status_code == 403
    db.execute.assert_not_awaited()


def test_auditor_can_read_audit_programs_over_http():
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    db = AsyncMock()
    db.execute.return_value = result

    with _client_for_role("auditor", db) as client:
        response = client.get("/api/v1/audits/programs")

    assert response.status_code == 200
    assert response.json() == []
    db.execute.assert_awaited_once()


def test_auditor_cannot_create_audit_program_over_http_without_mutation():
    db = AsyncMock()
    payload = {
        "code": "PHASE0-HTTP-AUDIT",
        "title": "Audit authorization regression test",
        "description": "An auditor may consult but not administer audit programs.",
    }

    with _client_for_role("auditor", db) as client:
        response = client.post("/api/v1/audits/programs", json=payload)

    assert response.status_code == 403
    db.add.assert_not_called()
    db.execute.assert_not_awaited()
    db.commit.assert_not_awaited()
