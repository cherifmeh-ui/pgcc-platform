import pytest
from types import SimpleNamespace

from app.core.config import settings
from app.services.security_logger import get_client_ip, get_user_agent


def test_client_ip_is_none_when_peer_missing():
    request = SimpleNamespace(headers={"x-forwarded-for": "198.51.100.8"}, client=None)
    assert get_client_ip(request) is None


def test_client_ip_ignores_forwarded_header():
    request = SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.8"},
        client=SimpleNamespace(host="192.0.2.10"),
    )
    assert get_client_ip(request) == "192.0.2.10"


def test_user_agent_is_bounded():
    request = SimpleNamespace(headers={"user-agent": "a" * 500}, client=None)
    assert get_user_agent(request) == "a" * 255


def test_missing_request_returns_none():
    assert get_client_ip(None) is None
    assert get_user_agent(None) is None



def test_client_ip_uses_forwarded_client_only_from_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_TRUSTED_PROXY_IPS", "172.31.10.10/32")
    request = SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.8"},
        client=SimpleNamespace(host="172.31.10.10"),
    )
    assert get_client_ip(request) == "198.51.100.8"


def test_client_ip_keeps_proxy_peer_when_forwarded_chain_is_malformed(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_TRUSTED_PROXY_IPS", "172.31.10.10/32")
    request = SimpleNamespace(
        headers={"x-forwarded-for": "not-an-ip"},
        client=SimpleNamespace(host="172.31.10.10"),
    )
    assert get_client_ip(request) == "172.31.10.10"


def test_client_ip_does_not_trust_forwarded_chain_from_untrusted_peer(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_TRUSTED_PROXY_IPS", "172.31.10.10/32")
    request = SimpleNamespace(
        headers={"x-forwarded-for": "198.51.100.8"},
        client=SimpleNamespace(host="192.0.2.10"),
    )
    assert get_client_ip(request) == "192.0.2.10"
