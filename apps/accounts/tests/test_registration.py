from __future__ import annotations

import datetime as dt

import pytest
from allauth.account.models import EmailAddress
from django.core import mail
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.constants import ConsentKind, SecurityEventType
from apps.accounts.models import ConsentRecord, EmailVerificationCode, SecurityEvent, User
from apps.accounts.tests.helpers import STRONG_PASSWORD

pytestmark = pytest.mark.django_db

SIGNUP_URL = "/api/v1/accounts/signup"
VERIFY_URL = "/api/v1/accounts/verify-email"
RESEND_URL = "/api/v1/accounts/verify-email/resend"
ONBOARDING_URL = "/api/v1/accounts/onboarding"


def signup_payload(**overrides) -> dict:
    payload = {
        "email": "new.user@example.com",
        "password": STRONG_PASSWORD,
        "display_name": "New User",
        "date_of_birth": "1996-04-12",
        "locale": "en",
        "accept_terms": True,
        "accept_privacy": True,
    }
    payload.update(overrides)
    return payload


def last_code() -> str:
    import re

    body = mail.outbox[-1].body
    match = re.search(r"\b(\d{6})\b", body)
    assert match, body
    return match.group(1)


def test_signup_creates_account_consents_and_sends_code(api_client):
    response = api_client.post(SIGNUP_URL, signup_payload(), format="json")

    assert response.status_code == 200
    assert response.json() == {"status": "verification_sent", "expires_in": 600}

    user = User.objects.get(email="new.user@example.com")
    assert user.onboarding_completed_at is not None
    assert user.status == "active"
    assert user.check_password(STRONG_PASSWORD)
    assert set(ConsentRecord.objects.filter(user=user).values_list("kind", flat=True)) == {
        ConsentKind.TERMS,
        ConsentKind.PRIVACY,
    }
    assert EmailAddress.objects.get(user=user).verified is False
    assert SecurityEvent.objects.filter(user=user, type=SecurityEventType.SIGNUP).exists()
    assert len(mail.outbox) == 1
    assert last_code().isdigit()


def test_signup_rejects_under_13(api_client):
    today = dt.date.today()
    payload = signup_payload(date_of_birth=f"{today.year - 12}-01-01")
    response = api_client.post(SIGNUP_URL, payload, format="json")

    assert response.status_code == 400
    assert "date_of_birth" in response.json()["error"]["details"]
    assert not User.objects.filter(email="new.user@example.com").exists()


def test_signup_requires_both_consents(api_client):
    response = api_client.post(SIGNUP_URL, signup_payload(accept_privacy=False), format="json")

    assert response.status_code == 400
    assert "consent" in response.json()["error"]["details"]
    assert not User.objects.exists()


def test_signup_rejects_weak_password(api_client):
    response = api_client.post(SIGNUP_URL, signup_payload(password="password123"), format="json")

    assert response.status_code == 400
    assert "password" in response.json()["error"]["details"]
    assert not User.objects.exists()


def test_signup_does_not_reveal_existing_email(api_client, make_user):
    make_user(email="taken@example.com")

    response = api_client.post(SIGNUP_URL, signup_payload(email="taken@example.com"), format="json")
    fresh = api_client.post(
        SIGNUP_URL, signup_payload(email="brand.new@example.com"), format="json"
    )

    assert response.status_code == fresh.status_code == 200
    assert response.json()["status"] == fresh.json()["status"] == "verification_sent"
    # The owner of the taken address is told; the caller is not.
    assert "already exists" in mail.outbox[0].body
    assert len(User.objects.filter(email="taken@example.com")) == 1


def test_signup_does_not_overwrite_existing_password(api_client, make_user):
    user = make_user(email="taken@example.com")

    api_client.post(
        SIGNUP_URL,
        signup_payload(email="taken@example.com", password="Another-Passphrase-99"),
        format="json",
    )

    user.refresh_from_db()
    assert user.check_password(STRONG_PASSWORD)


def test_verify_email_with_correct_code(api_client):
    api_client.post(SIGNUP_URL, signup_payload(), format="json")
    code = last_code()

    response = api_client.post(
        VERIFY_URL, {"email": "new.user@example.com", "code": code}, format="json"
    )

    assert response.status_code == 200
    assert response.json() == {"status": "email_verified"}
    user = User.objects.get(email="new.user@example.com")
    assert EmailAddress.objects.get(user=user).verified is True
    assert SecurityEvent.objects.filter(user=user, type=SecurityEventType.EMAIL_VERIFIED).exists()


def test_verify_email_wrong_code_is_generic(api_client):
    api_client.post(SIGNUP_URL, signup_payload(), format="json")
    code = last_code()
    wrong = "000000" if code != "000000" else "111111"

    response = api_client.post(
        VERIFY_URL, {"email": "new.user@example.com", "code": wrong}, format="json"
    )
    unknown = api_client.post(
        VERIFY_URL, {"email": "nobody@example.com", "code": wrong}, format="json"
    )

    assert response.status_code == unknown.status_code == 400
    assert response.json()["error"]["details"] == unknown.json()["error"]["details"]


def test_verify_email_code_expires_after_ten_minutes(api_client):
    api_client.post(SIGNUP_URL, signup_payload(), format="json")
    code = last_code()

    with freeze_time(timezone.now() + dt.timedelta(minutes=11)):
        response = api_client.post(
            VERIFY_URL, {"email": "new.user@example.com", "code": code}, format="json"
        )

    assert response.status_code == 400


def test_verify_email_code_attempt_limit(api_client):
    api_client.post(SIGNUP_URL, signup_payload(), format="json")
    code = last_code()
    wrong = "000000" if code != "000000" else "111111"

    for _ in range(5):
        api_client.post(VERIFY_URL, {"email": "new.user@example.com", "code": wrong}, format="json")

    record = EmailVerificationCode.objects.get(user__email="new.user@example.com")
    assert record.attempts == 5
    assert record.consumed_at is not None

    # Even the correct code is refused once the attempts are exhausted.
    response = api_client.post(
        VERIFY_URL, {"email": "new.user@example.com", "code": code}, format="json"
    )
    assert response.status_code == 400


def test_resend_issues_new_code_and_invalidates_old(api_client):
    api_client.post(SIGNUP_URL, signup_payload(), format="json")
    first = last_code()

    response = api_client.post(RESEND_URL, {"email": "new.user@example.com"}, format="json")
    assert response.status_code == 200
    second = last_code()
    assert len(EmailVerificationCode.objects.filter(consumed_at__isnull=True)) == 1

    if first != second:
        stale = api_client.post(
            VERIFY_URL, {"email": "new.user@example.com", "code": first}, format="json"
        )
        assert stale.status_code == 400

    ok = api_client.post(
        VERIFY_URL, {"email": "new.user@example.com", "code": second}, format="json"
    )
    assert ok.status_code == 200


def test_resend_for_unknown_email_is_silent(api_client):
    response = api_client.post(RESEND_URL, {"email": "ghost@example.com"}, format="json")
    assert response.status_code == 200
    assert response.json() == {"status": "verification_sent"}
    assert len(mail.outbox) == 0


def test_onboarding_completes_google_account(api_client, make_user):
    user = make_user(email="google@example.com", date_of_birth=None, onboarded=False, verified=True)
    api_client.force_login(user)

    response = api_client.post(
        ONBOARDING_URL,
        {
            "display_name": "Google User",
            "date_of_birth": "1998-02-03",
            "locale": "hi",
            "accept_terms": True,
            "accept_privacy": True,
        },
        format="json",
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.date_of_birth == dt.date(1998, 2, 3)
    assert user.locale == "hi"
    assert user.onboarding_completed_at is not None
    assert ConsentRecord.objects.filter(user=user).count() == 2
    assert response.json()["display_name"] == "Google User"


def test_onboarding_purges_underage_account(api_client, make_user):
    user = make_user(email="kid@example.com", date_of_birth=None, onboarded=False)
    api_client.force_login(user)
    today = dt.date.today()

    response = api_client.post(
        ONBOARDING_URL,
        {
            "display_name": "Kid",
            "date_of_birth": f"{today.year - 10}-01-01",
            "locale": "en",
            "accept_terms": True,
            "accept_privacy": True,
        },
        format="json",
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "underage"
    assert not User.objects.filter(email="kid@example.com").exists()


def test_onboarding_requires_authentication(api_client):
    response = api_client.post(ONBOARDING_URL, {}, format="json")
    # Session authentication has no WWW-Authenticate header, so DRF answers 403.
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_authenticated"
