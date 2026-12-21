"""Enumerations shared by models, services and the API."""

from __future__ import annotations

from django.db import models


class Locale(models.TextChoices):
    EN = "en", "English"
    HI = "hi", "Hindi"
    UR = "ur", "Urdu"


class UserStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    DEACTIVATED = "deactivated", "Deactivated"
    SUSPENDED = "suspended", "Suspended"
    PENDING_DELETION = "pending_deletion", "Pending deletion"


class Role(models.TextChoices):
    USER = "user", "User"
    CREATOR = "creator", "Creator"
    MODERATOR = "moderator", "Moderator"
    ADMIN = "admin", "Admin"


class ConsentKind(models.TextChoices):
    TERMS = "terms", "Terms of service"
    PRIVACY = "privacy", "Privacy policy"


class SecurityEventType(models.TextChoices):
    SIGNUP = "signup", "Signup"
    LOGIN = "login", "Login"
    LOGIN_FAILED = "login_failed", "Failed login"
    LOGOUT = "logout", "Logout"
    PASSWORD_CHANGE = "password_change", "Password change"
    PASSWORD_RESET = "password_reset", "Password reset"
    EMAIL_CHANGE = "email_change", "Email change"
    EMAIL_VERIFIED = "email_verified", "Email verified"
    EMAIL_VERIFICATION_SENT = "email_verification_sent", "Email verification sent"
    ONBOARDING_COMPLETED = "onboarding_completed", "Onboarding completed"
    MFA_ENABLED = "mfa_enabled", "MFA enabled"
    MFA_DISABLED = "mfa_disabled", "MFA disabled"
    PASSKEY_ADDED = "passkey_added", "Passkey added"
    PASSKEY_REMOVED = "passkey_removed", "Passkey removed"
    SESSION_REVOKED = "session_revoked", "Session revoked"
    ACCOUNT_DEACTIVATED = "account_deactivated", "Account deactivated"
    ACCOUNT_REACTIVATED = "account_reactivated", "Account reactivated"
    DELETION_REQUESTED = "deletion_requested", "Deletion requested"
    DELETION_CANCELLED = "deletion_cancelled", "Deletion cancelled"
    ACCOUNT_ANONYMIZED = "account_anonymized", "Account anonymized"
    DATA_EXPORT_REQUESTED = "data_export_requested", "Data export requested"
    DATA_EXPORT_READY = "data_export_ready", "Data export ready"
    ADMIN_ACTION = "admin_action", "Admin action"


class ExportStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"
    EXPIRED = "expired", "Expired"
