from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import asyncio

import pytest

from app.core import security


def _write_keypair(tmp_path, bits=2048):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_path = tmp_path / "jwt-private.pem"
    public_path = tmp_path / "jwt-public.pem"
    private_path.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    public_path.write_bytes(
        private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return private_path, public_path, private_key


def _configure(monkeypatch, private_path, public_path):
    monkeypatch.setattr(security.settings, "JWT_ALGORITHM", "RS256")
    monkeypatch.setattr(security.settings, "JWT_PRIVATE_KEY_PATH", str(private_path))
    monkeypatch.setattr(security.settings, "JWT_PUBLIC_KEY_PATH", str(public_path))
    monkeypatch.setattr(security, "_private_key", None)
    monkeypatch.setattr(security, "_public_key", None)


def test_rs256_loads_matching_rsa_keypair(tmp_path, monkeypatch):
    private_path, public_path, _ = _write_keypair(tmp_path)
    _configure(monkeypatch, private_path, public_path)

    private_pem = security.get_signing_key()
    public_pem = security.get_verification_key()

    assert b"BEGIN PRIVATE KEY" in private_pem.encode()
    assert b"BEGIN PUBLIC KEY" in public_pem.encode()
    token = security.create_access_token("rssi@ctf.tn", "admin")
    assert security.decode_token(token)["sub"] == "rssi@ctf.tn"


def test_rs256_rejects_mismatched_keypair(tmp_path, monkeypatch):
    private_path, public_path, _ = _write_keypair(tmp_path)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_path.write_bytes(
        other_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    _configure(monkeypatch, private_path, public_path)

    with pytest.raises(RuntimeError, match="Configuration RS256 invalide"):
        security.get_signing_key()


def test_rs256_rejects_non_rsa_private_key(tmp_path, monkeypatch):
    private_path, public_path, _ = _write_keypair(tmp_path)
    private_path.write_text("not a PEM key", encoding="utf-8")
    _configure(monkeypatch, private_path, public_path)

    with pytest.raises(RuntimeError, match="Configuration RS256 invalide"):
        security.get_verification_key()


def test_rs256_rejects_missing_key_file(tmp_path, monkeypatch):
    private_path, public_path, _ = _write_keypair(tmp_path)
    public_path.unlink()
    _configure(monkeypatch, private_path, public_path)

    with pytest.raises(RuntimeError, match="Configuration RS256 invalide"):
        security.get_signing_key()


def test_rs256_rejects_rsa_keys_below_2048_bits(tmp_path, monkeypatch):
    private_path, public_path, _ = _write_keypair(tmp_path, bits=1024)
    _configure(monkeypatch, private_path, public_path)

    with pytest.raises(RuntimeError, match="Configuration RS256 invalide"):
        security.get_signing_key()



def test_application_lifespan_fails_fast_on_invalid_jwt_key(monkeypatch):
    from app import main

    def invalid_key():
        raise RuntimeError("invalid RS256 keypair")

    monkeypatch.setattr(main, "get_signing_key", invalid_key)

    async def start_application():
        async with main.lifespan(None):
            pass

    with pytest.raises(RuntimeError, match="invalid RS256 keypair"):
        asyncio.run(start_application())
