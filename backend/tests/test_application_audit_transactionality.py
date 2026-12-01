from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.apps import (
    AppCreate,
    AppUpdate,
    create_application,
    update_application,
    delete_application,
)


APP_ID = UUID("00000000-0000-0000-0000-000000000123")


def _app():
    return MagicMock(id=APP_ID, name="Application critique")


def _request():
    return MagicMock()


@pytest.mark.asyncio
async def test_create_application_enqueues_audit_before_commit(monkeypatch):
    db = AsyncMock()
    app_holder = {}

    def add(app):
        app.id = APP_ID
        app_holder["app"] = app

    db.add = MagicMock(side_effect=add)
    order = []
    db.flush.side_effect = lambda: order.append("flush")
    db.commit.side_effect = lambda: order.append("commit")
    db.refresh.side_effect = lambda app: order.append("refresh")
    enqueue = AsyncMock(side_effect=lambda *args, **kwargs: order.append("audit"))
    monkeypatch.setattr("app.api.v1.endpoints.apps.enqueue_audit_event", enqueue)

    result = await create_application(
        data=AppCreate(name="Application critique"),
        request=_request(),
        db=db,
        current_user=MagicMock(email="admin@example.test"),
    )

    assert result is app_holder["app"]
    assert order == ["flush", "audit", "commit", "refresh"]
    enqueue.assert_awaited_once()


@pytest.mark.asyncio
async def test_update_application_rolls_back_when_audit_enqueue_fails(monkeypatch):
    db = AsyncMock()
    app = _app()
    query_result = MagicMock()
    query_result.scalar_one_or_none.return_value = app
    db.execute.return_value = query_result
    enqueue = AsyncMock(side_effect=RuntimeError("audit outbox unavailable"))
    monkeypatch.setattr("app.api.v1.endpoints.apps.enqueue_audit_event", enqueue)

    with pytest.raises(RuntimeError, match="audit outbox unavailable"):
        await update_application(
            app_id=APP_ID,
            data=AppUpdate(name="Updated application"),
            request=_request(),
            db=db,
            current_user=MagicMock(email="admin@example.test"),
        )

    assert app.name == "Updated application"
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_application_keeps_application_when_audit_enqueue_fails(monkeypatch):
    db = AsyncMock()
    app = _app()
    query_result = MagicMock()
    query_result.scalar_one_or_none.return_value = app
    db.execute.return_value = query_result
    enqueue = AsyncMock(side_effect=RuntimeError("audit outbox unavailable"))
    monkeypatch.setattr("app.api.v1.endpoints.apps.enqueue_audit_event", enqueue)

    with pytest.raises(RuntimeError, match="audit outbox unavailable"):
        await delete_application(
            app_id=APP_ID,
            request=_request(),
            db=db,
            current_user=MagicMock(email="admin@example.test"),
        )

    db.delete.assert_awaited_once_with(app)
    db.commit.assert_not_awaited()
    db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_application_maps_referenced_assets_to_conflict(monkeypatch):
    from sqlalchemy.exc import IntegrityError

    db = AsyncMock()
    app = _app()
    query_result = MagicMock()
    query_result.scalar_one_or_none.return_value = app
    db.execute.return_value = query_result
    db.flush.side_effect = IntegrityError("delete", {}, Exception("foreign key"))
    enqueue = AsyncMock()
    monkeypatch.setattr("app.api.v1.endpoints.apps.enqueue_audit_event", enqueue)

    with pytest.raises(HTTPException) as exc:
        await delete_application(
            app_id=APP_ID,
            request=_request(),
            db=db,
            current_user=MagicMock(email="admin@example.test"),
        )

    assert exc.value.status_code == 409
    enqueue.assert_not_awaited()
    db.rollback.assert_awaited_once()


def test_application_name_is_normalized_and_blank_names_are_rejected():
    from pydantic import ValidationError

    assert AppCreate(name="  Application critique  ").name == "Application critique"
    with pytest.raises(ValidationError):
        AppCreate(name="   ")
