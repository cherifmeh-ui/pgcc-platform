"""HTTP regression tests for employee-scoped PAC visibility."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.deps import get_current_user
from app.core.database import get_db
from app.api.v1.endpoints import actions as actions_endpoint


def _client_for_viewer(db, email="Employee@ctf.example"):
    app = FastAPI()
    app.include_router(actions_endpoint.router, prefix="/api/v1")

    async def current_user():
        return SimpleNamespace(id=uuid4(), email=email, role="viewer")

    async def database():
        yield db

    app.dependency_overrides[get_current_user] = current_user
    app.dependency_overrides[get_db] = database
    return TestClient(app)


def test_viewer_can_only_retrieve_actions_bound_to_authenticated_email():
    assigned_action = SimpleNamespace(
        id=uuid4(),
        risk_id=uuid4(),
        iso_control_id=None,
        iso_assessment_id=None,
        title="Action assigned to employee",
        description=None,
        status="À faire",
        priority="Moyenne",
        assigned_to="employee@ctf.example",
        due_date=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    scalar_result = MagicMock()
    scalar_result.scalars.return_value.all.return_value = [assigned_action]
    db = AsyncMock()
    db.execute.return_value = scalar_result

    with _client_for_viewer(db) as client:
        response = client.get("/api/v1/actions/mine")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["title"] == "Action assigned to employee"
    statement = db.execute.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled).lower()
    assert "lower(trim(action_items.assigned_to))" in sql
    assert "employee@ctf.example" in compiled.params.values()


def test_viewer_cannot_supply_another_employee_identity():
    db = AsyncMock()
    scalar_result = MagicMock()
    scalar_result.scalars.return_value.all.return_value = []
    db.execute.return_value = scalar_result

    with _client_for_viewer(db) as client:
        response = client.get(
            "/api/v1/actions/mine",
            params={"email": "other.employee@ctf.example"},
        )

    assert response.status_code == 200
    statement = db.execute.await_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "employee@ctf.example" in compiled.params.values()
    assert "other.employee@ctf.example" not in compiled.params.values()


def test_viewer_cannot_query_global_action_register():
    db = AsyncMock()

    with _client_for_viewer(db) as client:
        response = client.get("/api/v1/actions/")

    assert response.status_code == 403
    db.execute.assert_not_awaited()


def test_assigned_action_endpoint_rejects_missing_authenticated_email():
    db = AsyncMock()

    with _client_for_viewer(db, email="   ") as client:
        response = client.get("/api/v1/actions/mine")

    assert response.status_code == 403
    db.execute.assert_not_awaited()
