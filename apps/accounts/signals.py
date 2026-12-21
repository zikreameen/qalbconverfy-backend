"""Signal receivers keeping sessions and the security trail in sync."""

from __future__ import annotations

import structlog
from allauth.account import signals as allauth_signals
from django.contrib.auth import signals as auth_signals
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone

from apps.accounts.constants import SecurityEventType, UserStatus
from apps.accounts.models import LoginSession
from apps.accounts.services import (
    create_login_session,
    reactivate_account,
    record_security_event,
)

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Session lifecycle
# ---------------------------------------------------------------------------
@receiver(auth_signals.user_logged_in)
def on_user_logged_in(sender, request, user, **kwargs):
    session = create_login_session(user=user, request=request)
    if user.status == UserStatus.DEACTIVATED:
        reactivate_account(user=user, request=request)
    record_security_event(
        event_type=SecurityEventType.LOGIN,
        user=user,
        request=request,
        metadata={"session_id": str(session.id) if session else None},
    )


@receiver(auth_signals.user_logged_out)
def on_user_logged_out(sender, request, user, **kwargs):
    if user is None:
        return
    session_key = getattr(getattr(request, "session", None), "session_key", None)
    if session_key:
        session = LoginSession.objects.filter(session_key=session_key, user=user).first()
        if session is not None and session.revoked_at is None:
            session.revoked_at = timezone.now()
            session.save(update_fields=["revoked_at"])
    record_security_event(event_type=SecurityEventType.LOGOUT, user=user, request=request)


@receiver(auth_signals.user_login_failed)
def on_user_login_failed(sender, credentials, request=None, **kwargs):
    """Record failed password logins without storing the address.

    Django's ``authenticate()`` strips the password from ``credentials`` before
    sending this signal; allauth's login flow goes through it, so this covers
    the headless endpoints too.
    """
    from apps.accounts.utils import hash_email

    email = ""
    if isinstance(credentials, dict):
        email = (credentials.get("email") or credentials.get("username") or "").strip().lower()
    record_security_event(
        event_type=SecurityEventType.LOGIN_FAILED,
        request=request,
        metadata={"email_hash": hash_email(email)} if email else {},
    )


@receiver(allauth_signals.user_signed_up)
def on_user_signed_up(sender, request, user, **kwargs):
    record_security_event(event_type=SecurityEventType.SIGNUP, user=user, request=request)


# ---------------------------------------------------------------------------
# Credential and identity changes
# ---------------------------------------------------------------------------
@receiver(allauth_signals.password_changed)
def on_password_changed(sender, request, user, **kwargs):
    record_security_event(event_type=SecurityEventType.PASSWORD_CHANGE, user=user, request=request)


@receiver(allauth_signals.password_reset)
def on_password_reset(sender, request, user, **kwargs):
    record_security_event(event_type=SecurityEventType.PASSWORD_RESET, user=user, request=request)


@receiver(allauth_signals.email_changed)
def on_email_changed(sender, request, user, from_email_address, to_email_address, **kwargs):
    record_security_event(
        event_type=SecurityEventType.EMAIL_CHANGE,
        user=user,
        request=request,
        metadata={
            "from_domain": (from_email_address.email or "").split("@")[-1],
            "to_domain": (to_email_address.email or "").split("@")[-1],
        },
    )


# ---------------------------------------------------------------------------
# MFA / passkeys (allauth.mfa Authenticator rows)
# ---------------------------------------------------------------------------
def _mfa_event_type(authenticator_type: str, *, created: bool) -> str | None:
    if authenticator_type == "webauthn":
        return SecurityEventType.PASSKEY_ADDED if created else SecurityEventType.PASSKEY_REMOVED
    if authenticator_type == "totp":
        return SecurityEventType.MFA_ENABLED if created else SecurityEventType.MFA_DISABLED
    return None


@receiver(post_save, sender="mfa.Authenticator")
def on_authenticator_saved(sender, instance, created, **kwargs):
    if not created:
        return
    event_type = _mfa_event_type(instance.type, created=True)
    if event_type is None:
        return
    record_security_event(
        event_type=event_type,
        user=instance.user,
        metadata={"authenticator_type": instance.type},
    )


@receiver(post_delete, sender="mfa.Authenticator")
def on_authenticator_deleted(sender, instance, **kwargs):
    event_type = _mfa_event_type(instance.type, created=False)
    if event_type is None:
        return
    record_security_event(
        event_type=event_type,
        user=instance.user,
        metadata={"authenticator_type": instance.type},
    )
