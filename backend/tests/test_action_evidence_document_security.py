from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request

from app.api.v1.endpoints.actions import (
    ActionVerificationCreate,
    list_action_verifications,
    verify_action_effectiveness,
)
from app.models.action_item import ActionStatus


def _request():
    return Request({"type": "http", "method": "POST", "path": "/", "headers": []})


def _user(role="viewer", user_id=None):
    return SimpleNamespace(
        id=user_id or uuid4(),
        email="reviewer@example.test",
        role=role,
        department="SSI",
    )


def _document(owner_id, *, doc_type="Contrat", data=b"evidence", digest="auto"):
    return SimpleNamespace(
        id=uuid4(),
        owner_id=owner_id,
        department="SSI",
        doc_type=doc_type,
        file_data=data,
        file_sha256=sha256(data).hexdigest() if digest == "auto" else digest,
    )


def _db(*results):
    db = MagicMock()
    db.execute = AsyncMock(side_effect=list(results))
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.rollback = AsyncMock()
    return db


def _scalar_result(value):
    return SimpleNamespace(scalar_one_or_none=lambda: value)


def _verification_data(document_id):
    return ActionVerificationCreate(
        outcome="Effective",
        notes="Contrôle effectué indépendamment.",
        evidence_document_id=document_id,
    )


@pytest.mark.asyncio
async def test_action_verification_rejects_restricted_evidence_document(monkeypatch):
    user = _user()
    action = SimpleNamespace(id=uuid4(), status=ActionStatus.DONE, assigned_to=None)
    document = _document(owner_id=uuid4())
    db = _db(_scalar_result(action), _scalar_result(document))
    enqueue = AsyncMock()
    monkeypatch.setattr("app.api.v1.endpoints.actions.enqueue_audit_event", enqueue)

    with pytest.raises(HTTPException) as exc:
        await verify_action_effectiveness(
            action.id, _verification_data(document.id), _request(), db, user
        )

    assert exc.value.status_code == 404
    db.add.assert_not_called()
    db.commit.assert_not_awaited()
    enqueue.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data,digest",
    [
        (b"evidence", None),
        (b"tampered evidence", sha256(b"original evidence").hexdigest()),
    ],
)
async def test_action_verification_rejects_missing_or_tampered_evidence_digest(
    monkeypatch, data, digest
):
    user = _user(role="admin")
    action = SimpleNamespace(id=uuid4(), status=ActionStatus.DONE, assigned_to=None)
    document = _document(owner_id=uuid4(), data=data, digest=digest)
    db = _db(_scalar_result(action), _scalar_result(document))
    enqueue = AsyncMock()
    monkeypatch.setattr("app.api.v1.endpoints.actions.enqueue_audit_event", enqueue)

    with pytest.raises(HTTPException) as exc:
        await verify_action_effectiveness(
            action.id, _verification_data(document.id), _request(), db, user
        )

    assert exc.value.status_code == 409
    db.add.assert_not_called()
    db.commit.assert_not_awaited()
    enqueue.assert_not_awaited()


@pytest.mark.asyncio
async def test_action_verification_accepts_readable_intact_evidence(monkeypatch):
    user = _user()
    document = _document(owner_id=user.id)
    action = SimpleNamespace(id=uuid4(), status=ActionStatus.DONE, assigned_to=None)
    db = _db(_scalar_result(action), _scalar_result(document))
    enqueue = AsyncMock()
    monkeypatch.setattr("app.api.v1.endpoints.actions.enqueue_audit_event", enqueue)

    result = await verify_action_effectiveness(
        action.id, _verification_data(document.id), _request(), db, user
    )

    assert result.evidence_document_id == document.id
    db.add.assert_called_once()
    db.flush.assert_awaited_once()
    db.commit.assert_awaited_once()
    db.refresh.assert_awaited_once_with(result)
    enqueue.assert_awaited_once()


@pytest.mark.asyncio
async def test_action_verification_history_hides_restricted_evidence_link():
    user = _user()
    action = SimpleNamespace(id=uuid4())
    document = _document(owner_id=uuid4())
    verification = SimpleNamespace(evidence_document_id=document.id)
    rows = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [verification]))
    documents = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [document]))
    db = _db(_scalar_result(action), rows, documents)

    with pytest.raises(HTTPException) as exc:
        await list_action_verifications(action.id, db, user)

    assert exc.value.status_code == 404



@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data,digest",
    [
        (b"", sha256(b"evidence").hexdigest()),
        (b"tampered evidence", sha256(b"original evidence").hexdigest()),
        (b"evidence", None),
    ],
)
async def test_action_verification_history_hides_missing_or_invalid_evidence_integrity(
    data, digest
):
    user = _user(role="admin")
    action = SimpleNamespace(id=uuid4())
    document = _document(owner_id=uuid4(), data=data, digest=digest)
    verification = SimpleNamespace(evidence_document_id=document.id)
    rows = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [verification]))
    documents = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [document]))
    db = _db(_scalar_result(action), rows, documents)

    with pytest.raises(HTTPException) as exc:
        await list_action_verifications(action.id, db, user)

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_action_verification_history_returns_intact_readable_evidence():
    user = _user(role="admin")
    action = SimpleNamespace(id=uuid4())
    document = _document(owner_id=uuid4())
    verification = SimpleNamespace(evidence_document_id=document.id)
    rows = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [verification]))
    documents = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [document]))
    db = _db(_scalar_result(action), rows, documents)

    result = await list_action_verifications(action.id, db, user)

    assert result == [verification]
