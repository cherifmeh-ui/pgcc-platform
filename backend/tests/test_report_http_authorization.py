"""HTTP-level RBAC tests for executive reporting."""
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import get_db
from app.api.v1.endpoints import reports as reports_endpoint


def _client_for_role(role: str, db):
    app = FastAPI()
    app.include_router(reports_endpoint.router, prefix="/api/v1")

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


def _empty_scalar_result():
    result = MagicMock()
    result.scalars.return_value.all.return_value = []
    return result


def test_auditor_cannot_generate_executive_report_over_http():
    db = AsyncMock()

    with _client_for_role("auditor", db) as client:
        response = client.get("/api/v1/reports/dg-summary")

    assert response.status_code == 403
    db.execute.assert_not_awaited()


def test_executive_can_generate_report_over_http(monkeypatch):
    monkeypatch.setattr(reports_endpoint, "ai_service", None)
    db = AsyncMock()
    db.execute.side_effect = [
        _empty_scalar_result(),
        _empty_scalar_result(),
        _empty_scalar_result(),
    ]

    with _client_for_role("executive", db) as client:
        response = client.get("/api/v1/reports/dg-summary")

    assert response.status_code == 200
    body = response.json()
    assert body["total_risks"] == 0
    assert body["apps_critical"] == 0
    assert body["pac_stats"]["total"] == 0
    assert body["pac_completion_rate"] == 0.0
    assert db.execute.await_count == 3
