"""Enumerations for the Mehfil domain."""

from __future__ import annotations

from django.db import models


class MehfilVisibility(models.TextChoices):
    PUBLIC = "public", "Public"
    PRIVATE = "private", "Private"


class MehfilStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    DELETED = "deleted", "Deleted"


class PublicLookupStatus(models.TextChoices):
    """``status`` value of a public profile response."""

    ACTIVE = "active", "Active"
    MOVED = "moved", "Moved"
    UNAVAILABLE_SUBDOMAIN = "unavailable_subdomain", "Unavailable on subdomain"


class HandleAvailabilityReason(models.TextChoices):
    INVALID_FORMAT = "invalid_format", "Invalid format"
    RESERVED = "reserved", "Reserved word"
    BLOCKED = "blocked", "Blocked word"
    TAKEN = "taken", "Already taken"
    RESERVED_BY_HISTORY = "reserved_by_history", "Recently released by another Mehfil"
    CHANGE_LIMIT = "change_limit_reached", "Handle change limit reached"
    NO_MEHFIL = "no_mehfil", "No Mehfil for this account"


class SubdomainFailure(models.TextChoices):
    NOT_MONETIZED = "not_monetized", "Monetization is required"
    DISABLED_BY_OWNER = "disabled_by_owner", "Subdomain disabled by the creator"
    HANDLE_NOT_SUBDOMAIN_SAFE = "handle_not_subdomain_safe", "Handle contains _ or ."
    RESERVED_LABEL = "reserved_label", "Label is reserved for platform use"
    PLATFORM_DISABLED = "platform_disabled", "Subdomains are disabled platform-wide"
    NO_MEHFIL = "no_mehfil", "No Mehfil for this account"
