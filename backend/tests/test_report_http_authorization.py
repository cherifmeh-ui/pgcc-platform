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

def test_ai_provider_exception_details_are_not_returned_to_report_client(monkeypatch):
    class FailingAIService:
        async def generate_text(self, prompt, model=None):
            raise RuntimeError("internal-provider-secret-url-and-token")

    monkeypatch.setattr(reports_endpoint, "ai_service", FailingAIService())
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
    assert "internal-provider-secret-url-and-token" not in body["ai_summary"]
    assert "synthèse IA est indisponible" in body["ai_summary"]
    assert "données chiffrées restent valides" in body["ai_summary"]

