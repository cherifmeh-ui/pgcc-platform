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



def test_production_accepts_valid_asyncpg_database_url():
    settings = make_settings(
        DATABASE_URL="postgresql+asyncpg://pgcc:secret@db.internal:5432/pgcc?ssl=require"
    )
    assert settings.DATABASE_URL.startswith("postgresql+asyncpg://")


@pytest.mark.parametrize(
    "database_url",
    [
        "sqlite+aiosqlite:///./pgcc.db",
        "postgresql+asyncpg:///pgcc",
        "postgresql+asyncpg://db.internal/pgcc",
        "postgresql+asyncpg://pgcc:secret@db.internal/",
        "postgresql+asyncpg://pgcc:secret@db.internal:invalid/pgcc",
        "postgresql+asyncpg://pgcc:secret@db.internal:70000/pgcc",
        "postgresql+asyncpg://pgcc:secret@db.internal/pgcc#fragment",
        "postgresql+asyncpg://pgcc:secret@db.internal/pgcc with-space",
    ],
)
def test_production_rejects_invalid_database_urls(database_url):
    with pytest.raises(ValidationError, match="DATABASE_URL"):
        make_settings(DATABASE_URL=database_url)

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



def test_production_accepts_internal_parser_dns_and_private_ip():
    assert make_settings(PARSER_BASE_URL="http://parser.internal:8090").PARSER_BASE_URL
    assert make_settings(PARSER_BASE_URL="http://10.20.0.15:8090").PARSER_BASE_URL


@pytest.mark.parametrize(
    "parser_url",
    [
        "https://parser.internal:8090",
        "http://attacker.example:8090",
        "http://127.0.0.1:8090",
        "http://8.8.8.8:8090",
        "http://user:secret@parser.internal:8090",
        "http://parser.internal:8090/v1",
        "http://parser.internal:invalid",
        "http://parser.internal:8090?target=attacker",
    ],
)
def test_production_rejects_external_or_malformed_parser_url(parser_url):
    with pytest.raises(ValidationError):
        make_settings(PARSER_BASE_URL=parser_url)
