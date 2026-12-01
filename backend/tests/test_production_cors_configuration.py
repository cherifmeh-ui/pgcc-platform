import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides):
    values = {
        "DATABASE_URL": "postgresql+asyncpg://pgcc:secret@db.internal/pgcc",
        "JWT_SECRET": "a-ci-only-secret-that-is-longer-than-thirty-two-characters",
        "ENVIRONMENT": "production",
        "MFA_ENCRYPTION_KEYS": "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
        "AUTH_RATE_LIMIT_HMAC_KEY": "rate-limit-hmac-key-that-is-long-enough-for-ci",
        "CLAMAV_HOST": "clamav.internal",
        "PARSER_BASE_URL": "http://parser.internal:8080",
        "PARSER_SHARED_TOKEN": "parser-shared-token-that-is-long-enough-for-ci",
        "CORS_ORIGINS": "https://pgcc.example.test",
    }
    values.update(overrides)
    return Settings(**values)


def test_production_accepts_explicit_https_origin():
    settings = make_settings()
    assert settings.cors_origins_list == ["https://pgcc.example.test"]


def test_production_accepts_explicit_internal_dns_origin():
    settings = make_settings(CORS_ORIGINS="https://pgcc.intra.ctf")
    assert settings.cors_origins_list == ["https://pgcc.intra.ctf"]


@pytest.mark.parametrize(
    "origins",
    [
        "",
        "   ",
        "*",
        "http://pgcc.example.test",
        "https://localhost:5173",
        "https://admin.localhost",
        "https://127.0.0.1",
        "https://[::1]",
        "https://pgcc.example.test/admin",
        "https://pgcc.example.test/",
        "https://user:password@pgcc.example.test",
        "https://pgcc.example.test?debug=1",
        "https://pgcc.example.test:invalid",
    ],
)
def test_production_rejects_unsafe_or_malformed_cors_origins(origins):
    with pytest.raises(ValidationError):
        make_settings(CORS_ORIGINS=origins)


def test_production_rejects_mixed_dev_and_public_origins():
    with pytest.raises(ValidationError, match="localhost"):
        make_settings(CORS_ORIGINS="https://pgcc.example.test,http://localhost:5173")
