"""Exhaustive role × route-permission matrix for FastAPI permission dependencies."""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.deps import require_permission
from app.utils.rbac import PERMISSIONS, Role, role_has_permission


ENDPOINTS_DIR = Path(__file__).parents[1] / "app" / "api" / "v1" / "endpoints"
AUTHENTICATION_ONLY_FILES = {"auth.py", "me.py"}


def _router_endpoints(tree: ast.Module):
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if any(
            isinstance(decorator, ast.Call)
            and isinstance(decorator.func, ast.Attribute)
            and isinstance(decorator.func.value, ast.Name)
            and decorator.func.value.id == "router"
            and decorator.func.attr in {"get", "post", "put", "patch", "delete"}
            for decorator in node.decorator_list
        ):
            yield node


def _permission_pairs(endpoint) -> set[tuple[str, str]]:
    pairs = set()
    defaults = endpoint.args.defaults + [
        default for default in endpoint.args.kw_defaults if default is not None
    ]
    for default in defaults:
        for node in ast.walk(default):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "require_permission"
            ):
                continue
            if not node.args or not isinstance(node.args[0], ast.Constant):
                continue
            module = node.args[0].value
            action = (
                node.args[1].value
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant)
                else "read"
            )
            if isinstance(module, str) and isinstance(action, str):
                pairs.add((module, action))
    return pairs


def _route_permission_inventory():
    inventory = []
    missing_permissions = []
    for endpoint_file in sorted(ENDPOINTS_DIR.glob("*.py")):
        if endpoint_file.name in AUTHENTICATION_ONLY_FILES:
            continue
        tree = ast.parse(endpoint_file.read_text(encoding="utf-8"))
        for endpoint in _router_endpoints(tree):
            pairs = _permission_pairs(endpoint)
            if not pairs:
                missing_permissions.append(f"{endpoint_file.name}:{endpoint.name}")
                continue
            for module, action in pairs:
                inventory.append((endpoint_file.name, endpoint.name, module, action))
    assert not missing_permissions, (
        "Every non-authentication API route must declare an explicit require_permission dependency; "
        f"missing: {', '.join(missing_permissions)}"
    )
    return inventory


@pytest.mark.asyncio
async def test_every_declared_route_permission_matches_all_known_roles():
    """Exercise each route's actual Depends factory against every defined role."""
    inventory = _route_permission_inventory()
    assert inventory, "No route permission dependencies discovered; matrix test must not pass vacuously"

    for filename, endpoint_name, module, action in inventory:
        assert module in PERMISSIONS, f"{filename}:{endpoint_name} uses unknown RBAC module {module!r}"
        assert action in PERMISSIONS[module], (
            f"{filename}:{endpoint_name} uses undeclared permission {module}.{action}"
        )

        dependency = require_permission(module, action).dependency
        for role in Role:
            user = SimpleNamespace(role=role.value)
            if role_has_permission(role.value, module, action):
                assert await dependency(current_user=user) is user, (
                    f"{filename}:{endpoint_name} unexpectedly denied {role.value} "
                    f"for {module}.{action}"
                )
            else:
                with pytest.raises(HTTPException) as exc:
                    await dependency(current_user=user)
                assert exc.value.status_code == 403, (
                    f"{filename}:{endpoint_name} did not deny {role.value} "
                    f"for {module}.{action}"
                )
