import pytest
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.utils.rbac import get_effective_permissions, role_has_permission


def test_rbac_normalizes_role_module_and_action_inputs():
    assert role_has_permission(" ADMIN ", " ASSETS ", " READ ")
    assert role_has_permission("Auditor", "assets", "export")
    assert get_effective_permissions(" ADMIN ") == get_effective_permissions("admin")


def test_rbac_denies_unknown_roles_modules_and_actions():
    assert not role_has_permission(None, "assets", "read")
    assert not role_has_permission("unknown", "assets", "read")
    assert not role_has_permission("admin", "unknown", "read")
    assert not role_has_permission("admin", "assets", "unknown")


def test_rbac_permissions_are_explicit_and_role_specific():
    assert role_has_permission("admin", "suppliers", "manage_assets")
    assert not role_has_permission("auditor", "suppliers", "manage_assets")
    assert not role_has_permission("viewer", "security_log", "read")

@pytest.mark.asyncio
async def test_get_current_user_enforces_mfa_for_case_variant_privileged_role(monkeypatch):
    from app.api import deps

    user = MagicMock(
        email="admin@example.test", role=" ADMIN ", is_active=True,
        must_change_password=False, mfa_enabled=False, auth_version=0,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute.return_value = result
    monkeypatch.setattr(
        deps, "decode_token",
        lambda token, expected_type: {"sub": user.email, "role": "admin", "auth_version": 0},
    )

    with pytest.raises(HTTPException) as exc:
        await deps.get_current_user(
            credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
            db=db,
        )
    assert exc.value.status_code == 403
    assert "MFA" in exc.value.detail


@pytest.mark.asyncio
@pytest.mark.parametrize("token_role", [None, "", "admin", 7])
async def test_get_current_user_rejects_missing_or_mismatched_role_claim(monkeypatch, token_role):
    from app.api import deps

    user = MagicMock(
        email="viewer@example.test", role="viewer", is_active=True,
        must_change_password=False, mfa_enabled=False, auth_version=0,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute.return_value = result
    monkeypatch.setattr(
        deps, "decode_token",
        lambda token, expected_type: {"sub": user.email, "role": token_role, "auth_version": 0},
    )

    with pytest.raises(HTTPException) as exc:
        await deps.get_current_user(
            credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
            db=db,
        )
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_get_current_user_accepts_normalized_matching_role(monkeypatch):
    from app.api import deps

    user = MagicMock(
        email="viewer@example.test", role=" VIEWER ", is_active=True,
        must_change_password=False, mfa_enabled=False, auth_version=0,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute.return_value = result
    monkeypatch.setattr(
        deps, "decode_token",
        lambda token, expected_type: {"sub": user.email, "role": "viewer", "auth_version": 0},
    )

    current = await deps.get_current_user(
        credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
        db=db,
    )
    assert current is user


@pytest.mark.asyncio
@pytest.mark.parametrize("token_version", [None, True, -1, 1, "0"])
async def test_get_current_user_rejects_stale_auth_version(monkeypatch, token_version):
    from app.api import deps

    user = MagicMock(
        email="viewer@example.test", role="viewer", is_active=True,
        must_change_password=False, mfa_enabled=False, auth_version=0,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute.return_value = result
    monkeypatch.setattr(
        deps, "decode_token",
        lambda token, expected_type: {
            "sub": user.email, "role": "viewer", "auth_version": token_version,
        },
    )

    with pytest.raises(HTTPException) as exc:
        await deps.get_current_user(
            credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
            db=db,
        )
    assert exc.value.status_code == 401
    assert "Session révoquée" in exc.value.detail


@pytest.mark.asyncio
async def test_get_current_user_accepts_matching_auth_version(monkeypatch):
    from app.api import deps

    user = MagicMock(
        email="viewer@example.test", role="viewer", is_active=True,
        must_change_password=False, mfa_enabled=False, auth_version=4,
    )
    result = MagicMock()
    result.scalar_one_or_none.return_value = user
    db = AsyncMock()
    db.execute.return_value = result
    monkeypatch.setattr(
        deps, "decode_token",
        lambda token, expected_type: {
            "sub": user.email, "role": "viewer", "auth_version": 4,
        },
    )

    current = await deps.get_current_user(
        credentials=HTTPAuthorizationCredentials(scheme="Bearer", credentials="token"),
        db=db,
    )
    assert current is user


@pytest.mark.asyncio
async def test_require_role_normalizes_persisted_and_allowed_role_whitespace():
    from app.api.deps import require_role

    dependency = require_role(" ADMIN ").dependency

    class User:
        role = " admin "

    assert await dependency(current_user=User()) is not None


@pytest.mark.asyncio
async def test_require_role_rejects_unknown_and_empty_roles():
    from app.api.deps import require_role

    dependency = require_role("admin", " ").dependency

    class User:
        role = " "

    with pytest.raises(HTTPException) as exc:
        await dependency(current_user=User())
    assert exc.value.status_code == 403


def test_rbac_matrix_contains_only_known_roles_and_explicit_nonempty_actions():
    from app.utils.rbac import PERMISSIONS, Role

    known_roles = {role.value for role in Role}
    assert known_roles == {"admin", "executive", "auditor", "viewer"}
    assert PERMISSIONS
    for module, actions in PERMISSIONS.items():
        assert module and module == module.strip().lower()
        assert actions, f"{module} must define at least one action"
        for action, allowed_roles in actions.items():
            assert action and action == action.strip().lower()
            assert allowed_roles, f"{module}.{action} must not be implicitly open or unusable"
            assert len(allowed_roles) == len(set(allowed_roles)), (
                f"Duplicate role in permission {module}.{action}"
            )
            assert set(allowed_roles) <= known_roles, (
                f"Unknown role in permission {module}.{action}"
            )


@pytest.mark.parametrize(
    ("module", "action", "expected_roles"),
    [
        ("users", "manage", {"admin"}),
        ("risks", "read", {"admin", "executive", "auditor"}),
        ("actions", "read", {"admin", "executive", "auditor"}),
        ("apps", "read", {"admin", "executive", "auditor"}),
        ("iso27002", "read", {"admin", "executive", "auditor"}),
        ("pam", "read", {"admin"}),
        ("settings", "update", {"admin"}),
        ("security_log", "read", {"admin", "auditor"}),
        ("audits", "manage_evidence", {"admin"}),
        ("audits", "review_report_versions", {"admin"}),
        ("suppliers", "manage_contracts", {"admin"}),
        ("reports", "generate", {"admin", "executive"}),
    ],
)
def test_sensitive_rbac_permissions_have_explicit_least_privilege(
    module, action, expected_roles
):
    from app.utils.rbac import Role

    for role in Role:
        assert role_has_permission(role.value, module, action) is (
            role.value in expected_roles
        )
