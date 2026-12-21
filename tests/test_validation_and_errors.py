"""Validators, selectors, signed tokens and the error envelope."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from django.core.exceptions import ValidationError
from django.test import RequestFactory
from django.utils import timezone
from freezegun import freeze_time
from rest_framework import exceptions

from apps.accounts import selectors, tokens
from apps.accounts.models import DataExport, LoginSession
from apps.accounts.validators import (
    calculate_age,
    is_minor,
    validate_date_of_birth,
    validate_display_name,
)
from apps.common.errors import api_exception_handler, error_payload, error_response

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "value",
    ["A", "  A  ", "x" * 61, "bad\x00name"],
)
def test_invalid_display_names(value):
    with pytest.raises(ValidationError):
        validate_display_name(value)


@pytest.mark.parametrize("value", ["Arman", "  Arman   Ansari  ", "अरमान", "x" * 60])
def test_valid_display_names_are_normalised(value):
    cleaned = validate_display_name(value)
    assert cleaned == " ".join(value.split())


def test_date_of_birth_rules():
    today = timezone.now().date()
    with pytest.raises(ValidationError):
        validate_date_of_birth(today + dt.timedelta(days=1))
    with pytest.raises(ValidationError):
        validate_date_of_birth(today.replace(year=today.year - 12))
    with pytest.raises(ValidationError):
        validate_date_of_birth(today.replace(year=today.year - 121))
    assert validate_date_of_birth(today.replace(year=today.year - 25)) == today.replace(
        year=today.year - 25
    )


def test_age_and_minor_helpers():
    today = dt.date(2026, 12, 20)
    assert calculate_age(dt.date(2000, 12, 20), today=today) == 26
    assert calculate_age(dt.date(2000, 12, 21), today=today) == 25
    assert is_minor(dt.date(2010, 1, 1), today=today) is True
    assert is_minor(dt.date(2000, 1, 1), today=today) is False


def test_selectors_scope_to_the_user(user, make_user):
    other = make_user(email="other@example.com")
    LoginSession.objects.create(user=user, session_key="mine", device_name="Mine")
    LoginSession.objects.create(user=other, session_key="theirs", device_name="Theirs")
    export = DataExport.objects.create(user=user)

    assert list(selectors.active_sessions_for(user).values_list("session_key", flat=True)) == [
        "mine"
    ]
    assert selectors.all_sessions_for(user).count() == 1
    assert selectors.export_for(user, export.id) == export
    assert selectors.export_for(other, export.id) is None
    assert selectors.ready_export_for(user, export.id) is None


def test_export_token_round_trip_and_expiry(user):
    token = tokens.make_export_token(export_id="abc", user_id=str(user.id))
    assert tokens.read_export_token(token) == {"eid": "abc", "uid": str(user.id)}

    with freeze_time(timezone.now() + dt.timedelta(days=3)):
        assert tokens.read_export_token(token) is None


def test_export_token_rejects_garbage():
    assert tokens.read_export_token("not-a-token") is None
    assert tokens.read_export_token("") is None


def test_error_payload_includes_request_id():
    request = RequestFactory().get("/x")
    request.request_id = "req-1"
    payload = error_payload("not_found", "gone", request=request)
    assert payload["error"]["request_id"] == "req-1"
    assert payload["error"]["details"] == {}


def test_error_response_sets_no_store_for_429():
    response = error_response(429, "rate_limited", "slow down")
    assert response.status_code == 429
    assert response["Cache-Control"] == "no-store"


def test_handler_maps_validation_errors_to_details():
    request = RequestFactory().post("/x")
    request.request_id = "req-2"
    response = api_exception_handler(
        exceptions.ValidationError({"email": ["Enter a valid email address."]}),
        {"request": request, "view": None},
    )
    body = response.data["error"]
    assert response.status_code == 400
    assert body["code"] == "validation_error"
    assert body["details"]["email"] == ["Enter a valid email address."]
    assert body["request_id"] == "req-2"


def test_handler_maps_throttled_with_retry_after():
    request = RequestFactory().post("/x")
    response = api_exception_handler(exceptions.Throttled(wait=42), {"request": request})
    assert response.status_code == 429
    assert response["Retry-After"] == "42"
    assert response.data["error"]["details"]["retry_after"] == 42


def test_handler_maps_unknown_exception_to_500():
    request = RequestFactory().post("/x")
    response = api_exception_handler(RuntimeError("boom"), {"request": request, "view": None})
    assert response.status_code == 500
    assert response.data["error"]["code"] == "server_error"
    assert "boom" not in json.dumps(response.data)


def test_readyz_reports_database_failure(api_client, monkeypatch):
    from django.db import connections

    class BrokenCursor:
        def __enter__(self):
            raise RuntimeError("db down")

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(connections["default"], "cursor", lambda: BrokenCursor())

    response = api_client.get("/readyz")

    assert response.status_code == 503
    assert response.json()["checks"]["database"].startswith("error:")


def test_handler_maps_not_found_and_method_not_allowed():
    request = RequestFactory().get("/x")
    not_found = api_exception_handler(exceptions.NotFound(), {"request": request})
    method = api_exception_handler(exceptions.MethodNotAllowed("GET"), {"request": request})

    assert not_found.status_code == 404
    assert not_found.data["error"]["code"] == "not_found"
    assert method.status_code == 405
    assert method.data["error"]["code"] == "method_not_allowed"


def test_handler_maps_auth_errors():
    request = RequestFactory().get("/x")
    unauth = api_exception_handler(exceptions.NotAuthenticated(), {"request": request})
    denied = api_exception_handler(exceptions.PermissionDenied(), {"request": request})
    failed = api_exception_handler(exceptions.AuthenticationFailed(), {"request": request})

    assert unauth.data["error"]["code"] == "not_authenticated"
    assert denied.data["error"]["code"] == "permission_denied"
    assert failed.data["error"]["code"] == "authentication_failed"


def test_handler_maps_csrf_permission_denied():
    request = RequestFactory().post("/x")
    response = api_exception_handler(
        exceptions.PermissionDenied("CSRF Failed: CSRF token missing."), {"request": request}
    )
    assert response.data["error"]["code"] == "csrf_failed"


def test_handler_maps_generic_api_exception():
    request = RequestFactory().get("/x")
    response = api_exception_handler(exceptions.APIException("Teapot"), {"request": request})
    assert response.status_code == 500
    assert response.data["error"]["code"] == "server_error"


def test_client_ip_uses_the_trusted_proxy_hop():
    """See tests/test_client_ip.py for the full proxy matrix."""
    from apps.accounts.utils import client_ip, user_agent

    request = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="203.0.113.7")
    assert client_ip(request) == "203.0.113.7"
    assert client_ip(None) is None

    long_ua = "A" * 400
    request = RequestFactory().get("/", HTTP_USER_AGENT=long_ua)
    assert len(user_agent(request)) == 300
