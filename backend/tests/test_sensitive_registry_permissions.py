"""Regression tests for least-privilege access to global GRC registries.

The viewer role represents ordinary employees and managers without a defined
record-level scope. It must not receive global read access until such a scope
is implemented and enforced server-side.
"""
import pytest

from app.utils.rbac import role_has_permission


@pytest.mark.parametrize(
    ("module", "action"),
    [
        ("risks", "read"),
        ("actions", "read"),
        ("apps", "read"),
        ("assets", "read"),
        ("iso27002", "read"),
        ("suppliers", "read"),
        ("suppliers", "read_contacts"),
        ("suppliers", "read_contracts"),
        ("suppliers", "read_assessments"),
        ("audits", "read"),
        ("security_log", "read"),
        ("reports", "read"),
    ],
)
def test_viewer_cannot_read_global_sensitive_registries(module, action):
    assert not role_has_permission("viewer", module, action)


@pytest.mark.parametrize(
    ("module", "action"),
    [
        ("risks", "read"),
        ("actions", "read"),
        ("apps", "read"),
        ("assets", "read"),
        ("iso27002", "read"),
        ("suppliers", "read"),
        ("audits", "read"),
        ("reports", "read"),
    ],
)
def test_authorized_professional_roles_keep_intended_read_access(module, action):
    assert role_has_permission("admin", module, action)
    assert role_has_permission("auditor", module, action)


def test_executive_visibility_is_limited_to_governance_views():
    assert role_has_permission("executive", "risks", "read")
    assert role_has_permission("executive", "actions", "read")
    assert role_has_permission("executive", "apps", "read")
    assert role_has_permission("executive", "assets", "read")
    assert role_has_permission("executive", "iso27002", "read")
    assert role_has_permission("executive", "reports", "read")
    assert not role_has_permission("executive", "audits", "read")
    assert not role_has_permission("executive", "security_log", "read")


def test_auditor_cannot_generate_executive_report():
    assert not role_has_permission("auditor", "reports", "generate")
    assert role_has_permission("executive", "reports", "generate")
    assert role_has_permission("admin", "reports", "generate")
