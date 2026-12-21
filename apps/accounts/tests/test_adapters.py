"""Coverage for apps/accounts/adapters.py (M5-b).

allauth's middleware normally attaches ``request.allauth``; these tests stub the
headless response class instead of booting that stack.
"""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.test import RequestFactory, override_settings

from apps.accounts.adapters import AccountAdapter, HeadlessAdapter, SocialAccountAdapter
from apps.accounts.constants import ConsentKind, UserStatus
from apps.accounts.models import ConsentRecord, EmailVerificationCode, User

pytestmark = pytest.mark.django_db


def cleaned(**overrides) -> SimpleNamespace:
    data = {
        "email": "new@example.com",
        "display_name": "New Person",
        "date_of_birth": dt.date(1996, 4, 12),
        "locale": "hi",
        "accept_terms": True,
        "accept_privacy": True,
    }
    data.update(overrides)
    return SimpleNamespace(cleaned_data=data)


def new_user(email: str = "new@example.com") -> User:
    return User(email=email)


# ---------------------------------------------------------------------------
# AccountAdapter
# ---------------------------------------------------------------------------
def test_clean_email_normalises():
    adapter = AccountAdapter()
    assert adapter.clean_email("  Arman@Example.COM ") == "arman@example.com"
    assert adapter.clean_email("") == ""


def test_signup_is_open():
    adapter = AccountAdapter()
    assert adapter.is_open_for_signup(RequestFactory().get("/")) is True


def test_populate_username_is_a_noop():
    adapter = AccountAdapter()
    user = new_user()
    assert adapter.populate_username(RequestFactory().get("/"), user) is None
    assert not hasattr(user, "username")


def test_save_user_applies_profile_fields_and_consent():
    adapter = AccountAdapter()
    request = RequestFactory().post("/_allauth/browser/v1/auth/signup")
    user = new_user()

    saved = adapter.save_user(request, user, cleaned())

    assert saved.pk is not None
    assert saved.display_name == "New Person"
    assert saved.date_of_birth == dt.date(1996, 4, 12)
    assert saved.locale == "hi"
    assert saved.onboarding_completed_at is not None
    assert set(ConsentRecord.objects.filter(user=saved).values_list("kind", flat=True)) == {
        ConsentKind.TERMS,
        ConsentKind.PRIVACY,
    }


def test_save_user_falls_back_to_the_email_prefix():
    adapter = AccountAdapter()
    user = new_user("a-very-long-local-part-that-keeps-going-and-going-past-sixty-characters@x.com")

    saved = adapter.save_user(
        RequestFactory().post("/"), user, cleaned(display_name="   ", accept_terms=False)
    )

    assert saved.display_name.startswith("a-very-long-local-part")
    assert len(saved.display_name) <= 60
    assert saved.onboarding_completed_at is None


def test_save_user_without_consent_is_not_onboarded():
    adapter = AccountAdapter()
    user = new_user("no-consent@example.com")

    saved = adapter.save_user(
        RequestFactory().post("/"),
        user,
        cleaned(accept_terms=False, accept_privacy=False),
    )

    assert saved.onboarding_completed_at is None
    assert ConsentRecord.objects.filter(user=saved).count() == 0


def test_save_user_without_a_form_does_not_crash():
    adapter = AccountAdapter()
    user = new_user("no-form@example.com")
    saved = adapter.save_user(RequestFactory().post("/"), user, None)
    assert saved.pk is not None
    assert saved.display_name == "no-form"


def test_save_user_without_date_of_birth_stays_unonboarded():
    adapter = AccountAdapter()
    user = new_user("google-user@example.com")

    saved = adapter.save_user(RequestFactory().post("/"), user, cleaned(date_of_birth=None))

    assert saved.date_of_birth is None
    assert saved.onboarding_completed_at is None


def test_save_user_commit_false_skips_consent():
    adapter = AccountAdapter()
    user = new_user("commit-false@example.com")

    adapter.save_user(RequestFactory().post("/"), user, cleaned(), commit=False)

    assert ConsentRecord.objects.filter(user=user).count() == 0


def test_save_user_keeps_an_existing_locale():
    adapter = AccountAdapter()
    user = new_user("locale@example.com")
    user.locale = "ur"

    saved = adapter.save_user(RequestFactory().post("/"), user, cleaned(locale=""))

    assert saved.locale == "ur"


def test_save_user_sets_status_when_missing():
    adapter = AccountAdapter()
    user = new_user("status@example.com")
    user.status = None  # type: ignore[assignment]

    saved = adapter.save_user(RequestFactory().post("/"), user, cleaned())

    assert saved.status == UserStatus.ACTIVE


# ---------------------------------------------------------------------------
# respond_email_verification_sent
# ---------------------------------------------------------------------------
@pytest.fixture
def stub_unauthorized(monkeypatch):
    """allauth's UnauthorizedResponse needs request.allauth, set by middleware."""
    import allauth.headless.base.response as headless_response

    def _stub(request):
        return JsonResponse({"status": 401, "meta": {"is_authenticated": False}}, status=401)

    monkeypatch.setattr(headless_response, "UnauthorizedResponse", _stub)
    return _stub


def test_headless_verification_response_issues_a_code(stub_unauthorized, make_user):
    adapter = AccountAdapter()
    user = make_user(email="unverified@example.com", verified=False)
    request = RequestFactory().post("/_allauth/browser/v1/auth/login")

    response = adapter.respond_email_verification_sent(request, user)

    assert response.status_code == 401
    assert EmailVerificationCode.objects.filter(user=user).count() == 1
    assert len(mail.outbox) == 1
    assert "code" in mail.outbox[0].body.lower()


def test_headless_verification_response_survives_email_failure(
    stub_unauthorized, make_user, monkeypatch
):
    adapter = AccountAdapter()
    user = make_user(email="smtp-down@example.com", verified=False)
    request = RequestFactory().post("/_allauth/browser/v1/auth/login")

    def boom(**kwargs):
        raise OSError("smtp unavailable")

    monkeypatch.setattr("apps.accounts.email.send_verification_code_email", boom)

    response = adapter.respond_email_verification_sent(request, user)

    assert response.status_code == 401
    assert EmailVerificationCode.objects.filter(user=user).count() == 1


def test_headless_verification_response_without_a_user(stub_unauthorized):
    adapter = AccountAdapter()
    request = RequestFactory().post("/_allauth/browser/v1/auth/login")

    response = adapter.respond_email_verification_sent(request, None)

    assert response.status_code == 401
    assert EmailVerificationCode.objects.count() == 0


def test_non_headless_path_uses_allauth_default(monkeypatch):
    from allauth.account.adapter import DefaultAccountAdapter

    sentinel = object()
    monkeypatch.setattr(
        DefaultAccountAdapter,
        "respond_email_verification_sent",
        lambda self, request, user: sentinel,
    )

    adapter = AccountAdapter()
    response = adapter.respond_email_verification_sent(
        RequestFactory().post("/accounts/login/"), new_user()
    )

    assert response is sentinel


# ---------------------------------------------------------------------------
# HeadlessAdapter
# ---------------------------------------------------------------------------
def test_headless_adapter_adds_product_fields(make_user):
    user = make_user(display_name="Arman", locale="ur")
    data = HeadlessAdapter().serialize_user(user)

    assert data["display_name"] == "Arman"
    assert data["locale"] == "ur"
    assert data["status"] == UserStatus.ACTIVE
    assert data["role"] == "user"
    assert data["is_minor"] is False
    assert data["email"] == user.email
    assert "id" in data


def test_headless_adapter_flags_a_minor(make_user):
    today = dt.date.today()
    user = make_user(email="teen@example.com", date_of_birth=today.replace(year=today.year - 15))
    assert HeadlessAdapter().serialize_user(user)["is_minor"] is True


# ---------------------------------------------------------------------------
# SocialAccountAdapter
# ---------------------------------------------------------------------------
def sociallogin(user: User | None = None):
    return SimpleNamespace(user=user, account=SimpleNamespace(extra_data={}))


def test_auto_signup_is_never_allowed():
    adapter = SocialAccountAdapter()
    assert adapter.is_auto_signup_allowed(RequestFactory().get("/"), sociallogin()) is False


def test_populate_user_uses_the_google_name(make_user):
    adapter = SocialAccountAdapter()
    user = make_user(email="google@example.com", display_name="")

    populated = adapter.populate_user(
        RequestFactory().get("/"), sociallogin(user), {"name": "Arman Ansari", "email": user.email}
    )

    assert populated.display_name == "Arman Ansari"


def test_populate_user_caps_the_name(make_user):
    adapter = SocialAccountAdapter()
    user = make_user(email="google2@example.com", display_name="")

    populated = adapter.populate_user(
        RequestFactory().get("/"), sociallogin(user), {"name": "A" * 120}
    )

    assert len(populated.display_name) == 60


def test_populate_user_keeps_an_existing_name(make_user):
    adapter = SocialAccountAdapter()
    user = make_user(email="google3@example.com", display_name="Already Set")

    populated = adapter.populate_user(
        RequestFactory().get("/"), sociallogin(user), {"name": "Ignored"}
    )

    assert populated.display_name == "Already Set"


def test_populate_user_without_a_name_is_untouched(make_user):
    adapter = SocialAccountAdapter()
    user = make_user(email="google4@example.com", display_name="")

    populated = adapter.populate_user(RequestFactory().get("/"), sociallogin(user), {})

    assert populated.display_name == ""


def test_suspended_account_is_refused(make_user):
    adapter = SocialAccountAdapter()
    user = make_user(email="suspended@example.com", status=UserStatus.SUSPENDED)

    with pytest.raises(ValidationError) as excinfo:
        adapter.pre_social_login(RequestFactory().get("/"), sociallogin(user))
    assert "suspended" in str(excinfo.value).lower()


def test_active_account_passes_pre_social_login(make_user):
    adapter = SocialAccountAdapter()
    user = make_user(email="active@example.com")
    assert adapter.pre_social_login(RequestFactory().get("/"), sociallogin(user)) is None


def test_new_social_user_passes_pre_social_login():
    adapter = SocialAccountAdapter()
    assert adapter.pre_social_login(RequestFactory().get("/"), sociallogin(None)) is None


@override_settings(SOCIALACCOUNT_AUTO_SIGNUP=False)
def test_google_signup_requires_the_onboarding_form(make_user):
    """A Google identity without a date of birth is not onboarded."""
    adapter = AccountAdapter()
    user = new_user("google-new@example.com")

    saved = adapter.save_user(
        RequestFactory().post("/"),
        user,
        SimpleNamespace(cleaned_data={"display_name": "Google Person", "accept_terms": True}),
    )

    assert saved.date_of_birth is None
    assert saved.onboarding_completed_at is None
    assert saved.check_password("") is False  # unusable password until onboarding
