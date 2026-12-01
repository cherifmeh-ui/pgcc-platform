"""Least-privilege tests for the risk-owner directory endpoint."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.api.v1.endpoints.risks import list_risk_owners


def _db_with_owners(rows):
    result = MagicMock()
    result.all.return_value = rows
    db = AsyncMock()
    db.execute.return_value = result
    return db


@pytest.mark.asyncio
async def test_admin_can_list_all_active_users_for_risk_assignment():
    owner_id = uuid4()
    db = _db_with_owners([SimpleNamespace(id=owner_id, full_name="Responsable CTF", department="DI")])

    response = await list_risk_owners(
        db=db, current_user=MagicMock(role="admin")
    )

    assert response == [{
        "id": str(owner_id),
        "full_name": "Responsable CTF",
        "department": "DI",
    }]
    statement = str(db.execute.await_args.args[0]).lower()
    assert "join risks" not in statement


@pytest.mark.parametrize("role", ["executive", "auditor", "viewer"])
@pytest.mark.asyncio
async def test_non_admin_directory_is_limited_to_assigned_risk_owners(role):
    owner_id = uuid4()
    db = _db_with_owners([SimpleNamespace(id=owner_id, full_name="Responsable désigné", department="DI")])

    response = await list_risk_owners(
        db=db, current_user=MagicMock(role=role)
    )

    assert response == [{
        "id": str(owner_id),
        "full_name": "Responsable désigné",
        "department": "DI",
    }]
    statement = str(db.execute.await_args.args[0]).lower()
    assert "join risks" in statement
    assert "distinct" in statement


@pytest.mark.asyncio
async def test_non_admin_receives_empty_directory_when_no_risk_has_an_owner():
    db = _db_with_owners([])

    response = await list_risk_owners(
        db=db, current_user=MagicMock(role="auditor")
    )

    assert response == []
    statement = str(db.execute.await_args.args[0]).lower()
    assert "join risks" in statement
