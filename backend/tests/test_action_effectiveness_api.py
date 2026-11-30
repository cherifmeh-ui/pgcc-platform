from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.actions import verify_action_effectiveness, ActionVerificationCreate
from app.models.action_item import ActionStatus
from app.utils.rbac import role_has_permission


@pytest.mark.asyncio
async def test_effectiveness_verification_rejected_before_action_completion():
    db = AsyncMock()
    result = MagicMock()
    action = MagicMock()
    action.status = ActionStatus.IN_PROGRESS
    result.scalar_one_or_none.return_value = action
    db.execute.return_value = result

    with pytest.raises(HTTPException) as exc:
        await verify_action_effectiveness(
            action_id=UUID("00000000-0000-0000-0000-000000000001"),
            data=ActionVerificationCreate(outcome="Effective", notes="Test"),
            request=MagicMock(),
            db=db,
            current_user=MagicMock(),
        )

    assert exc.value.status_code == 409
    db.commit.assert_not_awaited()



@pytest.mark.asyncio
async def test_action_assignee_cannot_verify_own_effectiveness():
    db = AsyncMock()
    result = MagicMock()
    action = MagicMock()
    action.status = ActionStatus.DONE
    action.assigned_to = "owner@example.com"
    action.id = UUID("00000000-0000-0000-0000-000000000001")
    result.scalar_one_or_none.return_value = action
    db.execute.return_value = result

    user = MagicMock()
    user.email = "OWNER@example.com"

    with pytest.raises(HTTPException) as exc:
        await verify_action_effectiveness(
            action_id=action.id,
            data=ActionVerificationCreate(outcome="Effective", notes="Evidence checked"),
            request=MagicMock(),
            db=db,
            current_user=user,
        )

    assert exc.value.status_code == 403
    assert "ne peut pas vérifier lui-même" in exc.value.detail
    db.commit.assert_not_awaited()



def test_effectiveness_verification_has_a_dedicated_restrictive_permission():
    assert role_has_permission("admin", "actions", "verify_effectiveness")
    assert not role_has_permission("executive", "actions", "verify_effectiveness")
    assert not role_has_permission("auditor", "actions", "verify_effectiveness")
    assert not role_has_permission("viewer", "actions", "verify_effectiveness")
