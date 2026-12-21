"""Client IP resolution behind trusted proxies (M5-c)."""

from __future__ import annotations

import pytest
from django.test import RequestFactory, override_settings

from apps.accounts.utils import client_ip

pytestmark = pytest.mark.django_db


def make_request(remote: str | None = "10.0.0.5", forwarded: str | None = None):
    extra = {}
    if remote:
        extra["REMOTE_ADDR"] = remote
    if forwarded is not None:
        extra["HTTP_X_FORWARDED_FOR"] = forwarded
    return RequestFactory().get("/", **extra)


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=1)
def test_no_header_uses_the_socket_address():
    assert client_ip(make_request(remote="203.0.113.9")) == "203.0.113.9"


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=1)
def test_single_hop_uses_the_right_most_entry():
    request = make_request(remote="10.0.0.5", forwarded="198.51.100.7")
    assert client_ip(request) == "198.51.100.7"


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=1)
def test_spoofed_left_most_value_is_ignored():
    """The proxy appends the real peer, so the attacker's value stays left."""
    request = make_request(remote="10.0.0.5", forwarded="1.2.3.4, 198.51.100.7")
    assert client_ip(request) == "198.51.100.7"


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=2)
def test_two_trusted_proxies_take_the_entry_left_of_them():
    request = make_request(remote="10.0.0.5", forwarded="1.2.3.4, 198.51.100.7, 10.0.0.9")
    assert client_ip(request) == "198.51.100.7"


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=3)
def test_wrong_count_falls_back_to_the_socket_address():
    """Fewer hops than configured means the header cannot be trusted."""
    request = make_request(remote="10.0.0.5", forwarded="198.51.100.7, 10.0.0.9")
    assert client_ip(request) == "10.0.0.5"


@override_settings(TRUST_X_FORWARDED_FOR=False, TRUSTED_PROXY_COUNT=1)
def test_header_is_ignored_when_proxy_trust_is_off():
    request = make_request(remote="10.0.0.5", forwarded="198.51.100.7")
    assert client_ip(request) == "10.0.0.5"


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=0)
def test_zero_trusted_proxies_uses_the_socket_address():
    request = make_request(remote="10.0.0.5", forwarded="198.51.100.7")
    assert client_ip(request) == "10.0.0.5"


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=1)
@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("not-an-ip", "10.0.0.5"),  # invalid value falls back
        ("198.51.100.7:54321", "198.51.100.7"),  # IPv4 with a port
        ("[2001:db8::1]:443", "2001:db8::1"),  # bracketed IPv6 with a port
        ("2001:db8::1", "2001:db8::1"),
        ("", "10.0.0.5"),
        ("  ,  ", "10.0.0.5"),
    ],
)
def test_header_values_are_canonicalised(forwarded, expected):
    request = make_request(remote="10.0.0.5", forwarded=forwarded)
    assert client_ip(request) == expected


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=1)
def test_no_request_returns_none():
    assert client_ip(None) is None


@override_settings(TRUST_X_FORWARDED_FOR=True, TRUSTED_PROXY_COUNT=1)
def test_missing_remote_addr_returns_none():
    request = RequestFactory().get("/")
    request.META.pop("REMOTE_ADDR", None)
    assert client_ip(request) is None
