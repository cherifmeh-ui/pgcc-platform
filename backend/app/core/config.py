# backend/app/core/config.py
import base64
import hashlib
import ipaddress
from functools import lru_cache
from typing import List
from urllib.parse import urlparse, urlunparse

from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PGCC"
    APP_VERSION: str = "0.2.0"
    ENVIRONMENT: str = Field(default="development")
    DEBUG: bool = False

    # --- Database ---
    DATABASE_URL: str = Field(default="")

    # --- JWT ---
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_SECRET: str = Field(default="")
    JWT_PRIVATE_KEY_PATH: str = Field(default="")
    JWT_PUBLIC_KEY_PATH: str = Field(default="")

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    PRE_AUTH_TOKEN_EXPIRE_MINUTES: int = 5
    CHANGE_PASSWORD_TOKEN_EXPIRE_MINUTES: int = 10

    # --- MFA ---
    MFA_ISSUER_NAME: str = "CTF PGCC"
    MFA_VALID_WINDOW: int = 1
    MFA_ENCRYPTION_KEYS: str = ""

    # --- Brute-force protection ---
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCK_MINUTES: int = 15
    AUTH_RATE_LIMIT_HMAC_KEY: str = ""
    AUTH_TRUSTED_PROXY_IPS: str = ""

    # --- Antivirus (ClamAV) ---
    CLAMAV_HOST: str = ""
    CLAMAV_PORT: int = 3310
    CLAMAV_TIMEOUT_SECONDS: int = 30

    # --- Isolated document parser ---
    PARSER_BASE_URL: str = ""
    PARSER_SHARED_TOKEN: str = ""

    # --- CORS ---
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    # --- AI ---
    AI_ENABLED: bool = False
    AI_PROVIDER: str = "none"  # none | ollama
    OLLAMA_BASE_URL: str = "http://host.docker.internal:11434"
    OLLAMA_MODEL: str = "llama3:latest"
    OLLAMA_FALLBACK_MODEL: str = "phi3:latest"
    OLLAMA_TIMEOUT_SECONDS: int = 60

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def auth_rate_limit_hmac_key(self) -> str:
        configured = self.AUTH_RATE_LIMIT_HMAC_KEY.strip()
        if configured:
            return configured
        if self.ENVIRONMENT.lower() == "development" and self.JWT_SECRET:
            return hashlib.sha256(
                ("pgcc-dev-rate-limit:" + self.JWT_SECRET).encode("utf-8")
            ).hexdigest()
        return ""

    @property
    def auth_trusted_proxy_ips(self) -> List[str]:
        return [
            item.strip()
            for item in self.AUTH_TRUSTED_PROXY_IPS.split(",")
            if item.strip()
        ]

    @property
    def mfa_encryption_keys(self) -> List[str]:
        configured = [key.strip() for key in self.MFA_ENCRYPTION_KEYS.split(",") if key.strip()]
        if configured:
            return configured
        if self.ENVIRONMENT.lower() == "development" and self.JWT_SECRET:
            # Deterministic development-only key. Production must use a managed secret.
            digest = hashlib.sha256(("pgcc-dev-mfa:" + self.JWT_SECRET).encode("utf-8")).digest()
            return [base64.urlsafe_b64encode(digest).decode("ascii")]
        return []

    @model_validator(mode="after")
    def validate_security(self):
        if not self.DATABASE_URL:
            raise ValueError("DATABASE_URL est obligatoire (voir .env).")

        if self.ENVIRONMENT.lower() == "production":
            try:
                database_url = urlparse(self.DATABASE_URL.strip())
                database_host = database_url.hostname
                database_port = database_url.port
            except ValueError as exc:
                raise ValueError("DATABASE_URL contient un hôte ou un port invalide.") from exc
            if (
                database_url.scheme != "postgresql+asyncpg"
                or not database_host
                or not database_url.username
                or not database_url.password
                or database_url.path in {"", "/"}
                or database_url.fragment
                or any(character.isspace() for character in self.DATABASE_URL)
                or (database_port is not None and not 1 <= database_port <= 65535)
            ):
                raise ValueError(
                    "En production, DATABASE_URL doit être une URL PostgreSQL asyncpg valide, "
                    "avec hôte, identifiants et nom de base."
                )

        if self.JWT_ALGORITHM not in {"HS256", "RS256"}:
            raise ValueError("JWT_ALGORITHM doit être HS256 ou RS256.")

        if self.JWT_ALGORITHM == "HS256" and not self.JWT_SECRET:
            raise ValueError("JWT_SECRET est obligatoire avec HS256.")

        if self.JWT_ALGORITHM == "HS256" and len(self.JWT_SECRET) < 32:
            raise ValueError("JWT_SECRET doit contenir au moins 32 caractères.")

        try:
            for network in self.auth_trusted_proxy_ips:
                ipaddress.ip_network(network, strict=False)
        except ValueError as exc:
            raise ValueError("AUTH_TRUSTED_PROXY_IPS contient un réseau IP invalide.") from exc

        if self.ENVIRONMENT.lower() == "production":
            if not self.auth_trusted_proxy_ips:
                raise ValueError("AUTH_TRUSTED_PROXY_IPS doit déclarer chaque proxy de confiance en production.")
            for trusted_proxy in self.auth_trusted_proxy_ips:
                network = ipaddress.ip_network(trusted_proxy, strict=False)
                if network.prefixlen != network.max_prefixlen:
                    raise ValueError(
                        "En production, AUTH_TRUSTED_PROXY_IPS doit contenir des adresses IP exactes "
                        "(/32 ou /128), pas des sous-réseaux."
                    )
            if self.DEBUG:
                raise ValueError("DEBUG doit être désactivé en production.")
            if not self.cors_origins_list:
                raise ValueError("CORS_ORIGINS doit déclarer au moins une origine explicite en production.")
            if "*" in self.cors_origins_list:
                raise ValueError("CORS wildcard interdit en production.")
            for origin in self.cors_origins_list:
                parsed_origin = urlparse(origin)
                hostname = (parsed_origin.hostname or "").lower()
                try:
                    parsed_origin.port  # Force validation of malformed ports.
                except ValueError as exc:
                    raise ValueError("CORS_ORIGINS contient une origine invalide.") from exc
                try:
                    loopback = ipaddress.ip_address(hostname).is_loopback if hostname else False
                except ValueError:
                    loopback = False  # DNS hostnames are valid; only IP literals need this check.
                if (
                    parsed_origin.scheme != "https"
                    or not hostname
                    or parsed_origin.username is not None
                    or parsed_origin.password is not None
                    or parsed_origin.path != ""
                    or parsed_origin.query
                    or parsed_origin.fragment
                    or hostname == "localhost"
                    or hostname.endswith(".localhost")
                    or loopback
                ):
                    raise ValueError(
                        "Chaque origine CORS de production doit être une origine HTTPS explicite, "
                        "sans chemin, identifiants, localhost ni adresse loopback."
                    )
        if self.ENVIRONMENT.lower() != "development":
            if self.JWT_ALGORITHM == "HS256" and self.JWT_SECRET.strip().startswith("CHANGE_ME"):
                raise ValueError("JWT_SECRET placeholder interdit hors développement.")

        if self.PARSER_BASE_URL:
            parser_origin = urlparse(self.PARSER_BASE_URL.strip())
            try:
                _ = parser_origin.port
            except ValueError as exc:
                raise ValueError("PARSER_BASE_URL contient un port invalide.") from exc
            parser_host = (parser_origin.hostname or "").lower()
            if (
                parser_origin.scheme != "http"
                or not parser_host
                or parser_origin.username is not None
                or parser_origin.password is not None
                or parser_origin.path not in {"", "/"}
                or parser_origin.query
                or parser_origin.fragment
            ):
                raise ValueError(
                    "PARSER_BASE_URL doit être une URL HTTP interne sans identifiants, chemin, requête ni fragment."
                )
            if self.ENVIRONMENT.lower() != "development":
                try:
                    parser_ip = ipaddress.ip_address(parser_host)
                except ValueError:
                    parser_ip = None
                if parser_ip is not None:
                    if not parser_ip.is_private or parser_ip.is_loopback or parser_ip.is_multicast or parser_ip.is_unspecified:
                        raise ValueError("PARSER_BASE_URL ne peut pas cibler une adresse IP publique ou loopback.")
                elif (
                    parser_host == "localhost"
                    or parser_host.endswith(".localhost")
                    or (
                        "." in parser_host
                        and not parser_host.endswith((".internal", ".local", ".svc", ".cluster.local"))
                    )
                ):
                    raise ValueError(
                        "PARSER_BASE_URL doit cibler un nom DNS interne (nom de service ou suffixe interne autorisé)."
                    )

        if self.CLAMAV_PORT < 1 or self.CLAMAV_PORT > 65535:
            raise ValueError("CLAMAV_PORT doit être compris entre 1 et 65535.")
        if self.CLAMAV_TIMEOUT_SECONDS < 1 or self.CLAMAV_TIMEOUT_SECONDS > 300:
            raise ValueError("CLAMAV_TIMEOUT_SECONDS doit être compris entre 1 et 300.")
        if self.ENVIRONMENT.lower() != "development":
            if not self.mfa_encryption_keys:
                raise ValueError("MFA_ENCRYPTION_KEYS est obligatoire hors développement.")
            try:
                for key in self.mfa_encryption_keys:
                    Fernet(key.encode("ascii"))
            except Exception as exc:
                raise ValueError("MFA_ENCRYPTION_KEYS doit contenir des clés Fernet valides.") from exc

        if self.AUTH_RATE_LIMIT_HMAC_KEY and len(self.AUTH_RATE_LIMIT_HMAC_KEY.strip()) < 32:
            raise ValueError("AUTH_RATE_LIMIT_HMAC_KEY doit contenir au moins 32 caractères.")
        if self.ENVIRONMENT.lower() != "development":
            if len(self.auth_rate_limit_hmac_key) < 32:
                raise ValueError("AUTH_RATE_LIMIT_HMAC_KEY est obligatoire hors développement.")
            if self.auth_rate_limit_hmac_key.upper().startswith("CHANGE_ME"):
                raise ValueError("AUTH_RATE_LIMIT_HMAC_KEY placeholder interdit hors développement.")

        if self.ENVIRONMENT.lower() != "development" and not self.CLAMAV_HOST.strip():
            raise ValueError("CLAMAV_HOST est obligatoire hors développement : upload bloqué sans antivirus.")

        if self.JWT_ALGORITHM == "RS256":
            if not self.JWT_PRIVATE_KEY_PATH:
                raise ValueError("JWT_PRIVATE_KEY_PATH obligatoire avec RS256.")
            if not self.JWT_PUBLIC_KEY_PATH:
                raise ValueError("JWT_PUBLIC_KEY_PATH obligatoire avec RS256.")

        if not (0 <= self.MFA_VALID_WINDOW <= 2):
            raise ValueError("MFA_VALID_WINDOW doit etre entre 0 et 2.")

        if self.AI_ENABLED and self.AI_PROVIDER == "none":
            raise ValueError("AI_ENABLED=true mais AI_PROVIDER=none.")
        if self.AI_ENABLED and self.AI_PROVIDER == "ollama" and not self.OLLAMA_BASE_URL:
            raise ValueError("AI_PROVIDER=ollama necessite OLLAMA_BASE_URL.")

        if self.ENVIRONMENT.lower() != "development":
            if not self.PARSER_BASE_URL.strip() or len(self.PARSER_SHARED_TOKEN.strip()) < 32:
                raise ValueError("PARSER_BASE_URL et PARSER_SHARED_TOKEN sont obligatoires hors développement.")
            if self.PARSER_SHARED_TOKEN.strip().startswith("CHANGE_ME"):
                raise ValueError("PARSER_SHARED_TOKEN placeholder interdit hors développement.")
        return self

    def masked_database_url(self) -> str:
        try:
            p = urlparse(self.DATABASE_URL)
            if not p.hostname:
                return "invalid_database_url"
            user = p.username or ""
            host = p.hostname
            port = f":{p.port}" if p.port else ""
            netloc = f"{user}:********@{host}{port}" if user else f"{host}{port}"
            return urlunparse(p._replace(netloc=netloc))
        except Exception:
            return "invalid_database_url"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

# Avoid logging configuration values during module import. Import-time output can
# leak database host/user details into container logs and complicate test runs.
