"""Business logic for accounts. Views and adapters stay thin and call these."""

from __future__ import annotations

from datetime import date
from importlib import import_module

import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.constants import (
    ConsentKind,
    ExportStatus,
    Locale,
    SecurityEventType,
    UserStatus,
)
from apps.accounts.models import ConsentRecord, DataExport, LoginSession, SecurityEvent, User
from apps.accounts.utils import (
    client_ip,
    device_name_from_user_agent,
    scrub_metadata,
    user_agent,
)

logger = structlog.get_logger(__name__)


def _session_store():
    return import_module(settings.SESSION_ENGINE).SessionStore


def _terminate_session(session_key: str, request=None) -> None:
    """Delete a Django session.

    The session behind the *current* request is flushed instead of deleted:
    deleting the row underneath an in-flight request makes Django's session
    middleware raise ``SessionInterrupted`` while writing the response.
    """
    current_key = getattr(getattr(request, "session", None), "session_key", None)
    if request is not None and current_key == session_key:
        request.session.flush()
        return
    _session_store()(session_key=session_key).delete()


# ---------------------------------------------------------------------------
# Audit trail
# ---------------------------------------------------------------------------
def record_security_event(
    *,
    event_type: str,
    user: User | None = None,
    request=None,
    metadata: dict | None = None,
    ip_address: str | None = None,
    user_agent_string: str | None = None,
) -> SecurityEvent:
    return SecurityEvent.objects.create(
        user=user,
        type=event_type,
        ip_address=ip_address if ip_address is not None else client_ip(request),
        user_agent=(user_agent_string if user_agent_string is not None else user_agent(request))[
            :300
        ],
        metadata=scrub_metadata(metadata),
    )


# ---------------------------------------------------------------------------
# Consents
# ---------------------------------------------------------------------------
def record_consents(*, user: User, request=None) -> list[ConsentRecord]:
    """Record the current terms and privacy versions for ``user``."""
    ip = client_ip(request)
    records: list[ConsentRecord] = []
    for kind, version in (
        (ConsentKind.TERMS, settings.TERMS_VERSION),
        (ConsentKind.PRIVACY, settings.PRIVACY_VERSION),
    ):
        record, _created = ConsentRecord.objects.get_or_create(
            user=user, kind=kind, version=version, defaults={"ip_address": ip}
        )
        records.append(record)
    return records


def has_current_consents(user: User) -> bool:
    required = {
        (ConsentKind.TERMS, settings.TERMS_VERSION),
        (ConsentKind.PRIVACY, settings.PRIVACY_VERSION),
    }
    granted = set(ConsentRecord.objects.filter(user=user).values_list("kind", "version"))
    return required.issubset(granted)


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
def create_login_session(*, user: User, request) -> LoginSession | None:
    session_key = getattr(request.session, "session_key", None)
    if not session_key:
        return None
    ua = user_agent(request)
    session, _created = LoginSession.objects.update_or_create(
        session_key=session_key,
        defaults={
            "user": user,
            "device_name": device_name_from_user_agent(ua),
            "ip_address": client_ip(request),
            "user_agent": ua,
            "last_seen": timezone.now(),
            "revoked_at": None,
        },
    )
    return session


def revoke_login_session(*, user: User, session_id, request=None) -> bool:
    """Revoke one device session: mark it and destroy the Django session."""
    try:
        session = LoginSession.objects.select_for_update().get(id=session_id, user=user)
    except LoginSession.DoesNotExist:
        return False
    if session.revoked_at is None:
        session.revoked_at = timezone.now()
        session.save(update_fields=["revoked_at"])
        _terminate_session(session.session_key, request)
        record_security_event(
            event_type=SecurityEventType.SESSION_REVOKED,
            user=user,
            request=request,
            metadata={"session_id": str(session.id), "reason": "user_revoked"},
        )
    return True


def revoke_other_sessions(*, user: User, keep_session_key: str | None, request=None) -> int:
    with transaction.atomic():
        queryset = LoginSession.objects.select_for_update().filter(
            user=user, revoked_at__isnull=True
        )
        if keep_session_key:
            queryset = queryset.exclude(session_key=keep_session_key)
        sessions = list(queryset)
        now = timezone.now()
        for session in sessions:
            session.revoked_at = now
            session.save(update_fields=["revoked_at"])
            _terminate_session(session.session_key, request)
        if sessions:
            record_security_event(
                event_type=SecurityEventType.SESSION_REVOKED,
                user=user,
                request=request,
                metadata={"count": len(sessions), "reason": "revoke_others"},
            )
        return len(sessions)


def revoke_all_sessions(*, user: User, request=None) -> int:
    return revoke_other_sessions(user=user, keep_session_key=None, request=request)


# ---------------------------------------------------------------------------
# Account lifecycle
# ---------------------------------------------------------------------------
def deactivate_account(*, user: User, request=None) -> User:
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.status = UserStatus.DEACTIVATED
        locked.save(update_fields=["status", "updated_at"])
        revoke_all_sessions(user=locked, request=request)
        record_security_event(
            event_type=SecurityEventType.ACCOUNT_DEACTIVATED, user=locked, request=request
        )
    return locked


def reactivate_account(*, user: User, request=None) -> User:
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.status = UserStatus.ACTIVE
        locked.save(update_fields=["status", "updated_at"])
        record_security_event(
            event_type=SecurityEventType.ACCOUNT_REACTIVATED, user=locked, request=request
        )
    return locked


def request_account_deletion(*, user: User, request=None) -> User:
    """Start the 30-day grace period. Sessions are ended immediately."""
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.status = UserStatus.PENDING_DELETION
        locked.deletion_requested_at = timezone.now()
        locked.save(update_fields=["status", "deletion_requested_at", "updated_at"])
        revoke_all_sessions(user=locked, request=request)
        record_security_event(
            event_type=SecurityEventType.DELETION_REQUESTED,
            user=locked,
            request=request,
            metadata={"grace_days": settings.ACCOUNT_DELETION_GRACE_DAYS},
        )
    return locked


def cancel_account_deletion(*, user: User, request=None) -> User:
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.status = UserStatus.ACTIVE
        locked.deletion_requested_at = None
        locked.save(update_fields=["status", "deletion_requested_at", "updated_at"])
        record_security_event(
            event_type=SecurityEventType.DELETION_CANCELLED, user=locked, request=request
        )
    return locked


def due_for_anonymization(*, now=None) -> list[User]:
    from datetime import timedelta

    reference = now or timezone.now()
    cutoff = reference - timedelta(days=settings.ACCOUNT_DELETION_GRACE_DAYS)
    return list(
        User.objects.filter(
            status=UserStatus.PENDING_DELETION,
            deletion_requested_at__lte=cutoff,
            anonymized_at__isnull=True,
        )
    )


def anonymize_user(*, user: User, request=None) -> User:
    """Irreversibly strip personal data while keeping the row for references."""
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        if locked.anonymized_at is not None:
            return locked

        # allauth rows hold the raw email address as well.
        from allauth.account.models import EmailAddress
        from allauth.socialaccount.models import SocialAccount

        EmailAddress.objects.filter(user=locked).delete()
        SocialAccount.objects.filter(user=locked).delete()

        LoginSession.objects.filter(user=locked).delete()
        ConsentRecord.objects.filter(user=locked).delete()
        SecurityEvent.objects.filter(user=locked).update(ip_address=None, user_agent="")

        for export in DataExport.objects.filter(user=locked):
            _delete_export_file(export)

        locked.email = f"deleted+{locked.id}@deleted.invalid"
        locked.display_name = "Deleted account"
        locked.date_of_birth = date(1900, 1, 1)
        locked.locale = Locale.EN
        locked.status = UserStatus.DEACTIVATED
        locked.deletion_requested_at = None
        locked.parental_consent_at = None
        locked.anonymized_at = timezone.now()
        locked.is_active = False
        locked.set_unusable_password()
        locked.save()

        record_security_event(
            event_type=SecurityEventType.ACCOUNT_ANONYMIZED, user=locked, request=request
        )
        logger.info("account.anonymized", user_id=str(locked.id))
    return locked


# ---------------------------------------------------------------------------
# Data export
# ---------------------------------------------------------------------------
def _delete_export_file(export: DataExport) -> None:
    if not export.file_name:
        return
    from django.core.files.storage import default_storage

    try:
        default_storage.delete(export.file_name)
    except OSError:  # pragma: no cover - storage level failure
        logger.warning("export.file_delete_failed", export_id=str(export.id))


def build_export_payload(user: User) -> dict:
    """Everything we hold about the user, in a stable, documented shape."""
    from apps.accounts.models import SecurityEvent as Events

    consents = [
        {
            "kind": record.kind,
            "version": record.version,
            "accepted_at": record.accepted_at.isoformat(),
        }
        for record in ConsentRecord.objects.filter(user=user).order_by("accepted_at")
    ]
    sessions = [
        {
            "device_name": session.device_name,
            "created_at": session.created_at.isoformat(),
            "last_seen": session.last_seen.isoformat(),
            "revoked_at": session.revoked_at.isoformat() if session.revoked_at else None,
        }
        for session in LoginSession.objects.filter(user=user).order_by("-created_at")
    ]
    events = [
        {
            "type": event.type,
            "created_at": event.created_at.isoformat(),
            "metadata": event.metadata,
        }
        for event in Events.objects.filter(user=user).order_by("-created_at")[:500]
    ]
    return {
        "export_version": 1,
        "generated_at": timezone.now().isoformat(),
        "account": {
            "id": str(user.id),
            "email": user.email,
            "display_name": user.display_name,
            "date_of_birth": (user.date_of_birth.isoformat() if user.date_of_birth else None),
            "locale": user.locale,
            "status": user.status,
            "role": user.role,
            "created_at": user.created_at.isoformat(),
            "updated_at": user.updated_at.isoformat(),
            "parental_consent_at": (
                user.parental_consent_at.isoformat() if user.parental_consent_at else None
            ),
        },
        "consents": consents,
        "login_sessions": sessions,
        "security_events": events,
        "notes": [
            "Passwords, one-time codes and session tokens are stored only as hashes "
            "and are not included in this export.",
        ],
    }


def request_data_export(*, user: User, request=None) -> DataExport:
    export = DataExport.objects.create(user=user, status=ExportStatus.PENDING)
    record_security_event(
        event_type=SecurityEventType.DATA_EXPORT_REQUESTED,
        user=user,
        request=request,
        metadata={"export_id": str(export.id)},
    )
    from apps.accounts.tasks import export_user_data

    transaction.on_commit(lambda: export_user_data.delay(str(export.id)))
    return export


# ---------------------------------------------------------------------------
# Registration, email verification and onboarding
# ---------------------------------------------------------------------------
EMAIL_CODE_LENGTH = 6


def _hash_email_code(*, user: User, code: str) -> str:
    import hashlib

    return hashlib.sha256(f"{user.pk}:{code}".encode()).hexdigest()


def issue_email_verification_code(*, user: User, request=None) -> str:
    """Create a fresh 6-digit code and invalidate any earlier unused one."""
    import secrets
    from datetime import timedelta

    from apps.accounts.models import EmailVerificationCode

    code = f"{secrets.randbelow(10**EMAIL_CODE_LENGTH):0{EMAIL_CODE_LENGTH}d}"
    now = timezone.now()
    EmailVerificationCode.objects.filter(
        user=user,
        purpose=EmailVerificationCode.PURPOSE_VERIFY_EMAIL,
        consumed_at__isnull=True,
    ).update(consumed_at=now)
    EmailVerificationCode.objects.create(
        user=user,
        purpose=EmailVerificationCode.PURPOSE_VERIFY_EMAIL,
        code_hash=_hash_email_code(user=user, code=code),
        expires_at=now + timedelta(seconds=settings.ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT),
    )
    record_security_event(
        event_type=SecurityEventType.EMAIL_VERIFICATION_SENT, user=user, request=request
    )
    return code


class VerificationCodeError(Exception):
    """Raised for wrong, expired, exhausted or missing codes (same response)."""


def verify_email_code(*, user: User, code: str, request=None) -> None:
    import hmac

    from apps.accounts.models import EmailVerificationCode

    max_attempts = settings.ACCOUNT_EMAIL_VERIFICATION_BY_CODE_MAX_ATTEMPTS
    record = (
        EmailVerificationCode.objects.filter(
            user=user,
            purpose=EmailVerificationCode.PURPOSE_VERIFY_EMAIL,
            consumed_at__isnull=True,
        )
        .order_by("-created_at")
        .first()
    )
    if record is None or record.is_expired or record.attempts >= max_attempts:
        raise VerificationCodeError

    expected = record.code_hash
    actual = _hash_email_code(user=user, code=(code or "").strip())
    if not hmac.compare_digest(expected, actual):
        record.attempts += 1
        if record.attempts >= max_attempts:
            record.consumed_at = timezone.now()
        record.save(update_fields=["attempts", "consumed_at"])
        raise VerificationCodeError

    record.consumed_at = timezone.now()
    record.save(update_fields=["consumed_at"])
    mark_email_verified(user=user, request=request)


def mark_email_verified(*, user: User, request=None) -> None:
    """Mirror the verification into allauth so its login gates open."""
    from allauth.account.models import EmailAddress

    EmailAddress.objects.update_or_create(
        user=user,
        email=user.email,
        defaults={"verified": True, "primary": True},
    )
    record_security_event(event_type=SecurityEventType.EMAIL_VERIFIED, user=user, request=request)


def create_account(
    *,
    email: str,
    password: str,
    display_name: str,
    date_of_birth,
    locale: str = Locale.EN,
    request=None,
) -> User:
    """Create a verified-pending account and return it.

    Callers must have checked that the email is free; ``IntegrityError`` is the
    only race left and the API treats it as "already registered".
    """
    from allauth.account.models import EmailAddress

    with transaction.atomic():
        user = User.objects.create_user(
            email=email,
            password=password,
            display_name=display_name,
            date_of_birth=date_of_birth,
            locale=locale,
            onboarding_completed_at=timezone.now(),
        )
        EmailAddress.objects.create(user=user, email=user.email, verified=False, primary=True)
        record_consents(user=user, request=request)
        record_security_event(event_type=SecurityEventType.SIGNUP, user=user, request=request)
    return user


def complete_onboarding(
    *,
    user: User,
    display_name: str,
    date_of_birth,
    locale: str,
    request=None,
) -> User:
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.display_name = display_name
        locked.date_of_birth = date_of_birth
        locked.locale = locale
        locked.onboarding_completed_at = timezone.now()
        locked.save(
            update_fields=[
                "display_name",
                "date_of_birth",
                "locale",
                "onboarding_completed_at",
                "updated_at",
            ]
        )
        record_consents(user=locked, request=request)
        record_security_event(
            event_type=SecurityEventType.ONBOARDING_COMPLETED, user=locked, request=request
        )
    return locked


def purge_underage_account(*, user: User, request=None) -> None:
    """A registration that turns out to be under 13 is destroyed, not kept."""
    from allauth.account.models import EmailAddress
    from allauth.socialaccount.models import SocialAccount

    logger.warning("account.underage_purged", user_id=str(user.pk))
    with transaction.atomic():
        EmailAddress.objects.filter(user=user).delete()
        SocialAccount.objects.filter(user=user).delete()
        LoginSession.objects.filter(user=user).delete()
        ConsentRecord.objects.filter(user=user).delete()
        SecurityEvent.objects.filter(user=user).delete()
        user.delete()


def has_verified_email(user: User) -> bool:
    from allauth.account.models import EmailAddress

    return EmailAddress.objects.filter(user=user, email=user.email, verified=True).exists()
