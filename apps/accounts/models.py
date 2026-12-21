"""Accounts data model.

Design notes
------------
* ``User`` is email-first: no username, UUID primary key, and the email is
  stored lower-cased with a case-insensitive unique constraint so that
  ``Arman@x.com`` and ``arman@x.com`` can never be two accounts.
* ``LoginSession`` mirrors the Django session table so the product can show and
  revoke devices. It is the single source of truth for "where am I signed in".
* ``SecurityEvent`` is append-only and never stores credentials: metadata is
  scrubbed by ``apps.accounts.utils.scrub_metadata``.
* Deletion never removes the row (other apps keep references to it); the row is
  anonymised and marked ``anonymized_at``.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any, ClassVar

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from apps.accounts.constants import (
    ConsentKind,
    ExportStatus,
    Locale,
    Role,
    SecurityEventType,
    UserStatus,
)
from apps.accounts.utils import scrub_metadata
from apps.accounts.validators import calculate_age, is_minor

if TYPE_CHECKING:  # pragma: no cover
    pass


class UserManager(BaseUserManager["User"]):
    """Email-first user manager. Emails are normalised to lower case."""

    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email: str | None) -> str:
        return (email or "").strip().lower()

    def get_by_natural_key(self, username: str | None) -> User:
        return self.get(email=self.normalize_email(username))

    def _create_user(
        self,
        email: str,
        password: str | None,
        *,
        display_name: str,
        date_of_birth: date | None,
        locale: str = Locale.EN,
        role: str = Role.USER,
        is_staff: bool = False,
        is_superuser: bool = False,
        **extra: Any,
    ) -> User:
        if not email:
            raise ValueError("An email address is required")
        user = self.model(
            email=self.normalize_email(email),
            display_name=display_name,
            date_of_birth=date_of_birth,
            locale=locale,
            role=role,
            is_staff=is_staff,
            is_superuser=is_superuser,
            **extra,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(  # type: ignore[override]
        self,
        email: str,
        password: str | None = None,
        *,
        display_name: str = "",
        date_of_birth: date | None = None,
        **extra: Any,
    ) -> User:
        return self._create_user(
            email,
            password,
            display_name=display_name,
            date_of_birth=date_of_birth,
            **extra,
        )

    def create_superuser(  # type: ignore[override]
        self,
        email: str,
        password: str | None = None,
        *,
        display_name: str = "Administrator",
        date_of_birth: date | None = None,
        **extra: Any,
    ) -> User:
        extra.setdefault("status", UserStatus.ACTIVE)
        return self._create_user(
            email,
            password,
            display_name=display_name,
            date_of_birth=date_of_birth or date(1990, 1, 1),
            role=Role.ADMIN,
            is_staff=True,
            is_superuser=True,
            **extra,
        )


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user: email login, UUID pk, product lifecycle fields."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    display_name = models.CharField(max_length=60)
    # Nullable only for the short window between a Google signup and the
    # onboarding step that collects it; every usable account has a value and
    # the API refuses product features until ``onboarding_completed_at`` is set.
    date_of_birth = models.DateField(null=True, blank=True)
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.EN)
    status = models.CharField(
        max_length=20, choices=UserStatus.choices, default=UserStatus.ACTIVE, db_index=True
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER, db_index=True)
    deletion_requested_at = models.DateTimeField(null=True, blank=True)
    parental_consent_at = models.DateTimeField(null=True, blank=True)
    onboarding_completed_at = models.DateTimeField(null=True, blank=True)
    anonymized_at = models.DateTimeField(null=True, blank=True)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    class Meta:
        verbose_name = "user"
        verbose_name_plural = "users"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.CheckConstraint(
                condition=Q(status__in=UserStatus.values),
                name="accounts_user_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(role__in=Role.values),
                name="accounts_user_role_valid",
            ),
        ]
        indexes = [
            models.Index(fields=("status", "created_at"), name="accounts_user_status_created"),
            models.Index(fields=("role", "status"), name="accounts_user_role_status"),
        ]

    def __str__(self) -> str:
        return self.display_name or str(self.email)

    # -- derived state ------------------------------------------------------
    @property
    def age(self) -> int | None:
        if self.date_of_birth is None:
            return None
        return calculate_age(self.date_of_birth)

    @property
    def is_minor(self) -> bool:
        if self.date_of_birth is None:
            return False
        return is_minor(self.date_of_birth)

    @property
    def needs_parental_consent(self) -> bool:
        return self.is_minor and self.parental_consent_at is None

    @property
    def needs_onboarding(self) -> bool:
        """True until date of birth and consents are on file."""
        return self.onboarding_completed_at is None

    @property
    def is_anonymized(self) -> bool:
        return self.anonymized_at is not None

    @property
    def deletion_due_at(self):
        if self.deletion_requested_at is None:
            return None
        return self.deletion_requested_at + timedelta(days=settings.ACCOUNT_DELETION_GRACE_DAYS)

    # -- persistence --------------------------------------------------------
    def clean(self) -> None:
        super().clean()
        self.email = self.__class__.objects.normalize_email(self.email)
        if not self.display_name.strip():
            raise ValidationError({"display_name": "Display name is required."})
        if self.date_of_birth and self.date_of_birth > timezone.now().date():
            raise ValidationError({"date_of_birth": "Date of birth cannot be in the future."})

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.email = self.__class__.objects.normalize_email(self.email)
        if self.display_name:
            self.display_name = self.display_name.strip()
        super().save(*args, **kwargs)


class LoginSession(models.Model):
    """One row per signed-in device (mirrors a Django session key)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="login_sessions"
    )
    session_key = models.CharField(max_length=64, unique=True)
    device_name = models.CharField(max_length=100, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(default=timezone.now, db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-last_seen",)
        constraints = [
            models.UniqueConstraint(
                fields=("session_key",), name="accounts_loginsession_key_unique"
            ),
        ]
        indexes = [
            models.Index(fields=("user", "-last_seen"), name="accounts_session_user_seen"),
            models.Index(fields=("user", "revoked_at"), name="accounts_session_user_revoked"),
        ]

    def __str__(self) -> str:
        return f"{self.device_name or 'device'} ({self.session_key[:8]})"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None


class SecurityEvent(models.Model):
    """Append-only security audit trail. No credentials, ever."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="security_events",
    )
    type = models.CharField(max_length=32, choices=SecurityEventType.choices, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=("user", "-created_at"), name="accounts_event_user_created"),
            models.Index(fields=("type", "-created_at"), name="accounts_event_type_created"),
        ]

    def __str__(self) -> str:
        return f"{self.type} @ {self.created_at:%Y-%m-%d %H:%M}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.metadata = scrub_metadata(self.metadata)
        super().save(*args, **kwargs)


class ConsentRecord(models.Model):
    """Evidence that a user accepted a specific policy version."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consent_records"
    )
    kind = models.CharField(max_length=16, choices=ConsentKind.choices)
    version = models.CharField(max_length=32)
    accepted_at = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ("-accepted_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("user", "kind", "version"), name="accounts_consent_user_kind_version"
            ),
        ]
        indexes = [models.Index(fields=("user", "kind"), name="accounts_consent_user_kind")]

    def __str__(self) -> str:
        return f"{self.kind} {self.version}"


class EmailVerificationCode(models.Model):
    """Six-digit, single-use email verification code.

    Only a SHA-256 hash of the code is stored. Codes expire after
    ``ACCOUNT_EMAIL_VERIFICATION_BY_CODE_TIMEOUT`` seconds and allow at most
    ``ACCOUNT_EMAIL_VERIFICATION_BY_CODE_MAX_ATTEMPTS`` wrong guesses.
    """

    PURPOSE_VERIFY_EMAIL = "verify_email"
    PURPOSE_CHOICES = ((PURPOSE_VERIFY_EMAIL, "Verify email"),)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="email_codes"
    )
    purpose = models.CharField(max_length=32, choices=PURPOSE_CHOICES, default=PURPOSE_VERIFY_EMAIL)
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(
                fields=("user", "purpose", "-created_at"), name="accounts_code_user_purpose"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.purpose} for {self.user_id}"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_usable(self) -> bool:
        return self.consumed_at is None and not self.is_expired


class DataExport(models.Model):
    """A GDPR/DPDP style data export job and its produced file."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="data_exports"
    )
    status = models.CharField(
        max_length=16, choices=ExportStatus.choices, default=ExportStatus.PENDING
    )
    file_name = models.CharField(max_length=255, blank=True)
    error = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [
            models.Index(fields=("user", "-created_at"), name="accounts_export_user_created"),
        ]

    def __str__(self) -> str:
        return f"export {self.id} ({self.status})"

    @property
    def is_ready(self) -> bool:
        return self.status == ExportStatus.READY and self.file_name != ""

    @property
    def is_expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= timezone.now()
