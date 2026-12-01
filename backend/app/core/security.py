# backend/app/core/security.py
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import bcrypt
import jwt
import pyotp
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import settings

_private_key: Optional[str] = None
_public_key: Optional[str] = None


def _read_key(path: str) -> str:
    if not path:
        raise ValueError("Chemin de clé JWT vide.")
    return Path(path).read_text(encoding="utf-8")


def _load_rsa_keypair() -> tuple[str, str]:
    """Load and validate the configured RS256 keypair before issuing or accepting tokens."""
    global _private_key, _public_key
    if _private_key is not None and _public_key is not None:
        return _private_key, _public_key

    try:
        private_pem = _read_key(settings.JWT_PRIVATE_KEY_PATH)
        public_pem = _read_key(settings.JWT_PUBLIC_KEY_PATH)
        private_key = serialization.load_pem_private_key(
            private_pem.encode("utf-8"), password=None
        )
        public_key = serialization.load_pem_public_key(public_pem.encode("utf-8"))
        if not isinstance(private_key, rsa.RSAPrivateKey):
            raise ValueError("La clé privée JWT doit être une clé RSA.")
        if not isinstance(public_key, rsa.RSAPublicKey):
            raise ValueError("La clé publique JWT doit être une clé RSA.")
        if private_key.key_size < 2048 or public_key.key_size < 2048:
            raise ValueError("Les clés RSA JWT doivent avoir au moins 2048 bits.")
        if private_key.public_key().public_numbers() != public_key.public_numbers():
            raise ValueError("Les clés publique et privée JWT ne correspondent pas.")
    except (OSError, ValueError, TypeError) as exc:
        raise RuntimeError(
            "Configuration RS256 invalide : vérifier les fichiers PEM, le type RSA, "
            "la taille minimale de 2048 bits et la correspondance de la paire."
        ) from exc

    _private_key, _public_key = private_pem, public_pem
    return _private_key, _public_key


def get_signing_key() -> str:
    if settings.JWT_ALGORITHM == "HS256":
        return settings.JWT_SECRET
    return _load_rsa_keypair()[0]


def get_verification_key() -> str:
    if settings.JWT_ALGORITHM == "HS256":
        return settings.JWT_SECRET
    return _load_rsa_keypair()[1]


# ---------------- Mots de passe ----------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except Exception:
        return False


# ---------------- JWT typés ----------------
def _create_token(
    subject: str | uuid.UUID,
    token_type: str,
    expires_minutes: int,
    extra_claims: Optional[dict[str, Any]] = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
        "jti": uuid.uuid4().hex,
    }
    if extra_claims:
        reserved_claims = {"sub", "type", "iat", "exp", "jti"}
        if reserved_claims.intersection(extra_claims):
            raise ValueError("Extra claims cannot override reserved JWT claims.")
        payload.update(extra_claims)
    return jwt.encode(payload, get_signing_key(), algorithm=settings.JWT_ALGORITHM)


def create_access_token(subject, role: str, auth_version: int = 0, extra_claims=None) -> str:
    if extra_claims and {"role", "auth_version"}.intersection(extra_claims):
        raise ValueError("Extra claims cannot override reserved account-state claims.")
    if not isinstance(role, str) or not role.strip():
        raise ValueError("A normalized role is required for access tokens.")
    return _create_token(
        subject, "access", settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        {"role": role.strip().lower(), "auth_version": int(auth_version), **(extra_claims or {})},
    )


def create_refresh_token(
    subject,
    role: str,
    mfa_enabled: bool,
    auth_version: int = 0,
    mfa_confirmed_at: int | None = None,
) -> str:
    # Snapshot security-sensitive account state so role/MFA changes invalidate
    # refresh sessions even when an administrator changes the user out of band.
    if not isinstance(role, str) or not role.strip():
        raise ValueError("A normalized role is required for refresh tokens.")
    claims = {
        "role": role.strip().lower(),
        "mfa_enabled": bool(mfa_enabled),
        "auth_version": int(auth_version),
    }
    if mfa_confirmed_at is not None:
        claims["mfa_confirmed_at"] = int(mfa_confirmed_at)
    return _create_token(
        subject,
        "refresh",
        settings.REFRESH_TOKEN_EXPIRE_DAYS * 1440,
        extra_claims=claims,
    )


def create_pre_auth_token(subject, role: str, auth_version: int = 0) -> str:
    return _create_token(
        subject, "pre_auth", settings.PRE_AUTH_TOKEN_EXPIRE_MINUTES,
        {"role": role.strip().lower(), "auth_version": int(auth_version)},
    )


def create_change_password_token(subject, role: str, auth_version: int = 0) -> str:
    return _create_token(
        subject, "change_password", settings.CHANGE_PASSWORD_TOKEN_EXPIRE_MINUTES,
        {"role": role.strip().lower(), "auth_version": int(auth_version)},
    )


def decode_token(token: str, expected_type: str = "access") -> dict[str, Any]:
    payload = jwt.decode(
        token, get_verification_key(), algorithms=[settings.JWT_ALGORITHM]
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Type de token invalide.")
    return payload


# ---------------- MFA ----------------
def generate_mfa_secret() -> str:
    return pyotp.random_base32()


def get_mfa_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=email, issuer_name=settings.MFA_ISSUER_NAME
    )


def verify_mfa(secret: str, code: str) -> bool:
    if not secret or not code:
        return False
    cleaned = str(code).strip().replace(" ", "")
    if not cleaned.isdigit():
        return False
    # Fenetre courte : 1 par defaut (~ +/-30s), pilote par settings
    return pyotp.TOTP(secret).verify(cleaned, valid_window=settings.MFA_VALID_WINDOW)


def generate_backup_codes(count: int = 10) -> list[str]:
    alphabet = string.ascii_uppercase + string.digits
    out = []
    for _ in range(count):
        raw = "".join(secrets.choice(alphabet) for _ in range(10))
        out.append(f"{raw[:5]}-{raw[5:]}")
    return out


def hash_backup_codes(codes: list[str]) -> list[str]:
    return [hash_password(c) for c in codes]


def verify_backup_code(code: str, hashed_codes: Optional[list[str]]) -> bool:
    if not code or not hashed_codes:
        return False
    cleaned = str(code).strip().upper()
    return any(verify_password(cleaned, h) for h in hashed_codes)

def consume_backup_code(code: str, hashed_codes: Optional[list[str]]) -> Optional[list[str]]:
    """Validate and consume one recovery code; return the remaining hashes or None."""
    if not code or not hashed_codes:
        return None
    cleaned = str(code).strip().upper()
    for index, hashed in enumerate(hashed_codes):
        if verify_password(cleaned, hashed):
            return hashed_codes[:index] + hashed_codes[index + 1 :]
    return None
