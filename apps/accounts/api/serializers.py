"""API serializers for the accounts endpoints.

The ``/me`` payload is an allow-list: every field is listed explicitly so a new
model field can never leak by accident.
"""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from apps.accounts.constants import ExportStatus, Locale, SecurityEventType
from apps.accounts.models import DataExport, LoginSession, SecurityEvent, User
from apps.accounts.tokens import make_export_token
from apps.accounts.validators import validate_display_name


class MeSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    is_minor = serializers.BooleanField(read_only=True)
    needs_parental_consent = serializers.BooleanField(read_only=True)
    deletion_due_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "display_name",
            "date_of_birth",
            "locale",
            "status",
            "role",
            "is_minor",
            "needs_parental_consent",
            "created_at",
            "updated_at",
            "deletion_requested_at",
            "deletion_due_at",
            "parental_consent_at",
        )
        read_only_fields = fields


class MeUpdateSerializer(serializers.ModelSerializer):
    """Only self-service fields. Email changes go through allauth."""

    class Meta:
        model = User
        fields = ("display_name", "locale")

    def validate_display_name(self, value: str) -> str:
        try:
            return validate_display_name(value)
        except Exception as exc:
            raise serializers.ValidationError(getattr(exc, "messages", [str(exc)])) from exc

    def validate_locale(self, value: str) -> str:
        if value not in Locale.values:
            raise serializers.ValidationError("Unsupported locale.")
        return value


class LoginSessionSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = LoginSession
        fields = (
            "id",
            "device_name",
            "ip_address",
            "user_agent",
            "created_at",
            "last_seen",
            "is_current",
        )

    def get_is_current(self, obj: LoginSession) -> bool:
        return getattr(obj, "session_key", None) == self.context.get("current_session_key")


class SecurityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityEvent
        fields = ("id", "type", "ip_address", "user_agent", "metadata", "created_at")


class DataExportSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = DataExport
        fields = (
            "id",
            "status",
            "created_at",
            "completed_at",
            "expires_at",
            "download_url",
        )

    def get_download_url(self, obj: DataExport) -> str | None:
        if obj.status != ExportStatus.READY or not obj.file_name or obj.is_expired:
            return None
        token = make_export_token(export_id=str(obj.id), user_id=str(obj.user_id))
        return f"{settings.PUBLIC_BASE_URL}/api/v1/me/export/{obj.id}/download?token={token}"


class SecurityEventTypeSerializer(serializers.Serializer):
    """Documents the event vocabulary for the frontend."""

    types = serializers.ListField(child=serializers.CharField(), read_only=True)


class MessageSerializer(serializers.Serializer):
    status = serializers.CharField()
    detail = serializers.CharField(required=False)
    deletion_due_at = serializers.DateTimeField(required=False)


def security_event_types() -> list[str]:
    return list(SecurityEventType.values)


# ---------------------------------------------------------------------------
# Registration (our own endpoints; see apps/accounts/api/registration.py)
# ---------------------------------------------------------------------------
from django.contrib.auth import password_validation  # noqa: E402
from django.core.exceptions import ValidationError as DjangoValidationError  # noqa: E402

from apps.accounts.validators import validate_date_of_birth  # noqa: E402


class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    display_name = serializers.CharField(max_length=60)
    date_of_birth = serializers.DateField()
    locale = serializers.ChoiceField(choices=Locale.choices, default=Locale.EN)
    accept_terms = serializers.BooleanField()
    accept_privacy = serializers.BooleanField()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def validate_display_name(self, value: str) -> str:
        try:
            return validate_display_name(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_date_of_birth(self, value):
        try:
            return validate_date_of_birth(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate(self, attrs: dict) -> dict:
        if not attrs.get("accept_terms") or not attrs.get("accept_privacy"):
            raise serializers.ValidationError(
                {"consent": ["You must accept the Terms of Service and the Privacy Policy."]}
            )
        probe = User(email=attrs["email"], display_name=attrs["display_name"])
        try:
            password_validation.validate_password(attrs["password"], user=probe)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs


class VerifyEmailSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    code = serializers.RegexField(r"^\d{6}$", error_messages={"invalid": "Enter the 6-digit code."})

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class ResendVerificationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class OnboardingSerializer(serializers.Serializer):
    """Completes a Google account: age and consent are collected here."""

    display_name = serializers.CharField(max_length=60)
    date_of_birth = serializers.DateField()
    locale = serializers.ChoiceField(choices=Locale.choices, default=Locale.EN)
    accept_terms = serializers.BooleanField()
    accept_privacy = serializers.BooleanField()

    def validate_display_name(self, value: str) -> str:
        try:
            return validate_display_name(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_date_of_birth(self, value):
        from django.utils import timezone

        if value > timezone.now().date():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value

    def validate(self, attrs: dict) -> dict:
        if not attrs.get("accept_terms") or not attrs.get("accept_privacy"):
            raise serializers.ValidationError(
                {"consent": ["You must accept the Terms of Service and the Privacy Policy."]}
            )
        return attrs
