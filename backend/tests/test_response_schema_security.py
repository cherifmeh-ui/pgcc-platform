"""Response projection guards against accidental sensitive-field disclosure."""
from types import SimpleNamespace

import pytest

from app.api.v1.endpoints.admin_users import AdminUserResponse
from app.api.v1.endpoints.auth import TokenPairResponse
from app.api.v1.endpoints.documents import DocumentResponse
from app.api.v1.endpoints.me import my_profile


def test_document_response_schema_never_exposes_binary_file_content():
    assert "file_data" not in DocumentResponse.model_fields
    assert "content" not in DocumentResponse.model_fields


def test_admin_user_response_schema_never_exposes_authentication_secrets():
    forbidden = {
        "password_hash",
        "mfa_secret",
        "refresh_token",
        "refresh_token_hash",
        "recovery_codes",
        "backup_codes",
    }
    assert forbidden.isdisjoint(AdminUserResponse.model_fields)


def test_token_pair_response_keeps_refresh_token_out_of_json_body():
    assert "access_token" in TokenPairResponse.model_fields
    assert "refresh_token" not in TokenPairResponse.model_fields


@pytest.mark.asyncio
async def test_current_user_profile_is_an_explicit_non_secret_projection():
    user = SimpleNamespace(
        email="phase0-profile@example.invalid",
        full_name="Phase 0 Profile Test",
        department="SSI",
        role="admin",
        mfa_enabled=True,
        must_change_password=False,
        last_login_at=None,
        password_hash="must-not-leak",
        mfa_secret="must-not-leak",
        refresh_token_hash="must-not-leak",
        recovery_codes=["must-not-leak"],
    )

    profile = await my_profile(user)

    assert set(profile) == {
        "email",
        "full_name",
        "department",
        "role",
        "mfa_enabled",
        "must_change_password",
        "last_login_at",
    }
    assert "password_hash" not in profile
    assert "mfa_secret" not in profile
    assert "refresh_token_hash" not in profile
    assert "recovery_codes" not in profile
