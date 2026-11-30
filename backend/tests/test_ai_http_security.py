"""HTTP security tests for AI provider failure handling."""
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.v1.endpoints import ai as ai_endpoint


def test_ai_generation_does_not_expose_provider_exception_details(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "AI_PROVIDER", "ollama")
    monkeypatch.setattr(settings, "OLLAMA_MODEL", "phi3:latest")
    monkeypatch.setattr(settings, "OLLAMA_FALLBACK_MODEL", "llama3:latest")
    generate = AsyncMock(
        side_effect=RuntimeError("internal-provider-secret-url-and-token")
    )
    monkeypatch.setattr(ai_endpoint.ai_service, "generate_text", generate)

    app = FastAPI()
    app.include_router(ai_endpoint.router, prefix="/api/v1")

    async def current_user():
        return MagicMock(
            id=uuid4(),
            email="auditor@example.invalid",
            role="auditor",
        )

    app.dependency_overrides[get_current_user] = current_user

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/ai/generate",
            json={"prompt": "Synthèse de test", "model": "phi3:latest"},
        )

    assert response.status_code == 503
    assert response.json()["detail"] == "Service IA indisponible. Réessayez ultérieurement."
    assert "internal-provider-secret-url-and-token" not in response.text
    generate.assert_awaited_once()
