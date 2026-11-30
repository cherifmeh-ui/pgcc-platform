"""Endpoint authorization coverage: require explicit module/role authorization."""
import ast
from pathlib import Path


ENDPOINTS_DIR = Path(__file__).parents[1] / "app" / "api" / "v1" / "endpoints"
AUTHENTICATION_ONLY_FILES = {"auth.py", "me.py"}


def _is_router_endpoint(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute):
            if isinstance(decorator.func.value, ast.Name) and decorator.func.value.id == "router":
                return decorator.func.attr in {"get", "post", "put", "patch", "delete"}
    return False


def _has_permission_dependency(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for default in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
        for child in ast.walk(default):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name):
                if child.func.id in {"require_permission", "require_role"}:
                    return True
            # Authentication alone is not authorization: every business
            # endpoint must declare an explicit module permission or role.
            if isinstance(child, ast.Name) and child.id in {
                "require_permission", "require_role"
            }:
                return True
    return False


def _has_authenticated_user_dependency(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for default in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
        for child in ast.walk(default):
            if isinstance(child, ast.Name) and child.id == "get_current_user":
                return True
    return False


def test_all_non_authentication_endpoints_have_backend_authorization_dependency():
    violations = []
    for endpoint_file in ENDPOINTS_DIR.glob("*.py"):
        if endpoint_file.name in AUTHENTICATION_ONLY_FILES:
            continue
        tree = ast.parse(endpoint_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_router_endpoint(node):
                if not _has_permission_dependency(node):
                    violations.append(f"{endpoint_file.name}:{node.name}")
    assert violations == [], (
        "Business endpoints must declare require_permission(...) or "
        f"require_role(...); missing explicit authorization: {violations}"
    )


def test_me_endpoints_always_require_authenticated_user():
    me_file = ENDPOINTS_DIR / "me.py"
    tree = ast.parse(me_file.read_text(encoding="utf-8"))
    protected = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and _is_router_endpoint(node)
        and _has_authenticated_user_dependency(node)
    }
    declared = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and _is_router_endpoint(node)
    }
    assert declared == {"my_profile", "my_permissions"}
    assert protected == declared, (
        "Every /me endpoint must depend on get_current_user; "
        f"unprotected endpoints: {sorted(declared - protected)}"
    )
