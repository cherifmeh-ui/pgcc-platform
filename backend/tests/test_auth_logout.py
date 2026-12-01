import pytest
from uuid import uuid4
from starlette.requests import Request
from fastapi import Response
from unittest.mock import AsyncMock, MagicMock

from app.api.v1.endpoints import auth as auth_endpoint


@pytest.mark.asyncio
async def test_logout_invalid_token_is_idempotent(monkeypatch):
    db = AsyncMock()
    monkeypatch.setattr(auth_endpoint, "decode_token", lambda token, expected_type: (_ for _ in ()).throw(ValueError("invalid")))
    result = await auth_endpoint.logout(
        request=Request({
            "type": "http", "method": "POST", "path": "/auth/logout",
            "headers": [(b"origin", b"http://localhost:5173")],
            "client": ("127.0.0.1", 1234), "server": ("test", 80),
            "scheme": "http", "query_string": b"",
        }), response=Response(), db=db, refresh_cookie="invalid"
    )
    assert result is None
    db.execute.assert_not_awaited()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_logout_revokes_refresh_session_by_jti_hash(monkeypatch):
    db = AsyncMock()
    user_id = uuid4()
    session = MagicMock(id=uuid4(), user_id=user_id, revoked_at=None)
    session_result = MagicMock()
    session_result.scalar_one_or_none.return_value = session
    user = MagicMock(id=user_id, email="logout@example.test")
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = user
    locked_session_result = MagicMock()
    locked_session_result.scalar_one_or_none.return_value = session
    db.execute.side_effect = [session_result, user_result, locked_session_result]
    audit = AsyncMock()
    monkeypatch.setattr(auth_endpoint, "decode_token", lambda token, expected_type: {"jti": "logout-jti", "type": expected_type})
    monkeypatch.setattr(auth_endpoint, "enqueue_audit_event", audit)
    request = Request({
        "type": "http", "method": "POST", "path": "/auth/logout",
        "headers": [(b"origin", b"http://localhost:5173"), (b"cookie", b"pgcc_refresh=refresh-jwt")],
        "client": ("127.0.0.1", 1234), "server": ("test", 80),
        "scheme": "http", "query_string": b"",
    })
    response = Response()
    result = await auth_endpoint.logout(
        request=request, response=response, db=db,
        refresh_cookie="refresh-jwt",
    )
    assert result is None
    assert session.revoked_at is not None
    assert db.execute.await_count == 3
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["action"] == "REFRESH_SESSION_LOGOUT"
    db.commit.assert_awaited_once()
    assert "Max-Age=0" in response.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_logout_remains_idempotent_for_revoked_non_rotated_session(monkeypatch):
    from datetime import datetime, timezone

    db = AsyncMock()
    user_id = uuid4()
    session = MagicMock(
        id=uuid4(), user_id=user_id, revoked_at=datetime.now(timezone.utc),
        replaced_by_jti_hash=None,
    )
    candidate_result = MagicMock()
    candidate_result.scalar_one_or_none.return_value = session
    user_result = MagicMock()
    user_result.scalar_one_or_none.return_value = MagicMock(
        id=user_id, email="logout@example.test"
    )
    locked_result = MagicMock()
    locked_result.scalar_one_or_none.return_value = session
    db.execute.side_effect = [candidate_result, user_result, locked_result]
    audit = AsyncMock()
    monkeypatch.setattr(
        auth_endpoint, "decode_token",
        lambda token, expected_type: {"jti": "already-logged-out", "type": expected_type},
    )
    monkeypatch.setattr(auth_endpoint, "enqueue_audit_event", audit)
    request = Request({
        "type": "http", "method": "POST", "path": "/auth/logout",
        "headers": [(b"origin", b"http://localhost:5173")],
        "client": ("127.0.0.1", 1234), "server": ("test", 80),
        "scheme": "http", "query_string": b"",
    })

    result = await auth_endpoint.logout(
        request=request, response=Response(), db=db,
        refresh_cookie="old-refresh",
    )

    assert result is None
    assert db.execute.await_count == 3
    db.commit.assert_not_awaited()
    audit.assert_not_awaited()
