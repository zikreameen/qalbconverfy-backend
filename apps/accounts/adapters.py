"""allauth adapters: the bridge between allauth and our account rules."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import structlog
from allauth.account.adapter import DefaultAccountAdapter
from allauth.headless.adapter import DefaultHeadlessAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django import forms
from django.core.exceptions import ValidationError
from django.http import HttpRequest
from django.utils import timezone

from apps.accounts.constants import Locale, UserStatus
from apps.accounts.services import record_consents

logger = structlog.get_logger(__name__)


class AccountAdapter(DefaultAccountAdapter):
    """Email-first account adapter.

    ``save_user`` is the single place where a new account's profile fields are
    applied, for both the email/password form and the Google signup form.
    """

    def populate_username(self, request: HttpRequest, user: Any) -> None:
        """No username field on our user model: nothing to populate."""

    def clean_email(self, email: str) -> str:
        return (email or "").strip().lower()

    def is_open_for_signup(self, request: HttpRequest) -> bool:
        return True

    def respond_email_verification_sent(self, request: HttpRequest, user: Any) -> Any:
        """Answer the headless API with JSON instead of a headed redirect.

        With ``ALLAUTH_HEADLESS_ONLY`` the classic ``account_email_verification_sent``
        URL is not mounted, so the default implementation raises NoReverseMatch
        when a login is attempted with an unverified address.
        """
        if not getattr(request, "path", "").startswith("/_allauth/"):
            return super().respond_email_verification_sent(request, user)

        if user is not None:
            from apps.accounts import services
            from apps.accounts.email import send_verification_code_email

            try:
                code = services.issue_email_verification_code(user=user, request=request)
                send_verification_code_email(user=user, code=code)
            except Exception:
                logger.exception("login.verification_email_failed", user_id=str(user.pk))

        from allauth.headless.base.response import UnauthorizedResponse

        return UnauthorizedResponse(request)

    def save_user(  # type: ignore[override]
        self,
        request: HttpRequest,
        user: Any,
        form: forms.Form | None,
        commit: bool = True,
    ) -> Any:
        cleaned: dict[str, Any] = getattr(form, "cleaned_data", {}) or {}
        data_source: Any = form
        if data_source is None:
            # allauth's default implementation dereferences ``form.cleaned_data``
            # unconditionally; auto-signup (disabled here) is the only caller
            # that omits it. Keep the adapter safe for that path anyway.
            data_source = SimpleNamespace(cleaned_data={"email": getattr(user, "email", "")})

        display_name = (cleaned.get("display_name") or "").strip()
        if not display_name:
            # Social signups may not have a display name yet; never store blank.
            display_name = (user.email or "QalbConverfy member").split("@")[0][:60]
        user.display_name = display_name[:60]

        date_of_birth = cleaned.get("date_of_birth")
        if date_of_birth is not None:
            user.date_of_birth = date_of_birth

        user.locale = cleaned.get("locale") or getattr(user, "locale", None) or Locale.EN
        if user.status is None:
            user.status = UserStatus.ACTIVE

        # A Google identity may reach this point without a date of birth. The
        # account then stays "not onboarded" and the API refuses product
        # features until POST /api/v1/accounts/onboarding completes it.
        if user.date_of_birth is not None and cleaned.get("accept_terms"):
            user.onboarding_completed_at = timezone.now()

        user = super().save_user(request, user, data_source, commit=commit)
        if commit and cleaned.get("accept_terms"):
            record_consents(user=user, request=request)
        return user


class HeadlessAdapter(DefaultHeadlessAdapter):
    """Adds the product fields the SPA needs to every allauth user payload."""

    def serialize_user(self, user: Any) -> dict[str, Any]:
        data = super().serialize_user(user)
        data.update(
            {
                "display_name": user.display_name,
                "locale": user.locale,
                "status": user.status,
                "role": user.role,
                "is_minor": user.is_minor,
            }
        )
        return data


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    """Google login.

    Auto signup is disabled (``SOCIALACCOUNT_AUTO_SIGNUP = False``), so a new
    Google identity must complete :class:`apps.accounts.forms.SocialSignupForm`
    (date of birth and consent) before an account exists.
    """

    def is_auto_signup_allowed(self, request: HttpRequest, sociallogin: Any) -> bool:
        return False

    def populate_user(self, request: HttpRequest, sociallogin: Any, data: dict) -> Any:
        user = super().populate_user(request, sociallogin, data)
        name = (data.get("name") or "").strip()
        if name and not getattr(user, "display_name", ""):
            user.display_name = name[:60]
        return user

    def pre_social_login(self, request: HttpRequest, sociallogin: Any) -> None:
        user = sociallogin.user
        if user and getattr(user, "status", None) == UserStatus.SUSPENDED:
            logger.warning("social.suspended_account", user_id=str(user.pk))
            raise ValidationError("This account is suspended.")
