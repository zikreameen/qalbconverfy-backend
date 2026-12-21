"""Mehfil business logic: creation, handle changes, subdomain eligibility, lookups."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import structlog
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.constants import SecurityEventType, UserStatus
from apps.accounts.models import User
from apps.accounts.services import has_verified_email, record_security_event
from apps.mehfils.blocked_words import is_blocked_handle
from apps.mehfils.constants import (
    HandleAvailabilityReason,
    MehfilStatus,
    PublicLookupStatus,
    SubdomainFailure,
)
from apps.mehfils.handles import handle_key_of, is_subdomain_safe, validate_handle
from apps.mehfils.models import Mehfil, MehfilHandleHistory
from apps.mehfils.reserved_handles import is_reserved_handle, is_reserved_subdomain_label
from apps.mehfils.validators import validate_bio, validate_links, validate_media_url, validate_name

logger = structlog.get_logger(__name__)

MEHFIL_ID_COLLISION_ATTEMPTS = 5


def invalidate_public_cache(
    mehfil: Mehfil | None, *, extra_handle_keys: tuple[str, ...] = ()
) -> None:
    """Drop the cached public payloads for a Mehfil (and any handle it released)."""
    from apps.common.public_cache import invalidate, public_handle_key, public_id_key

    if mehfil is None:
        return
    keys = [
        public_handle_key(mehfil.handle_key),
        public_handle_key(mehfil.handle_key, subdomain=True),
        public_id_key(mehfil.mehfil_id),
        public_id_key(mehfil.mehfil_id, subdomain=True),
        *(public_handle_key(key) for key in extra_handle_keys),
    ]
    invalidate(*keys)


# ---------------------------------------------------------------------------
# Eligibility to own a Mehfil
# ---------------------------------------------------------------------------
def owner_can_create(owner: User) -> dict[str, Any]:
    """Every precondition for creating a Mehfil, with the reason that fails."""
    checks: dict[str, Any] = {
        "email_verified": {
            "ok": has_verified_email(owner),
            "reason": "Verify your email address first.",
        },
        "account_active": {
            "ok": owner.status == UserStatus.ACTIVE,
            "reason": "Your account is not active.",
        },
        "age_rules": {
            "ok": (not owner.is_minor) or owner.parental_consent_at is not None,
            "reason": "A parent or guardian must confirm consent before you create a Mehfil.",
        },
        "no_existing_mehfil": {
            "ok": not Mehfil.objects.filter(owner=owner)
            .exclude(status=MehfilStatus.DELETED)
            .exists(),
            "reason": "This account already has a Mehfil.",
        },
    }
    return checks


def can_create_mehfil(owner: User) -> bool:
    return all(check["ok"] for check in owner_can_create(owner).values())


# ---------------------------------------------------------------------------
# Handles
# ---------------------------------------------------------------------------
def change_count_in_window(mehfil: Mehfil) -> int:
    window_start = timezone.now() - timedelta(days=settings.MEHFIL_HANDLE_CHANGE_WINDOW_DAYS)
    return MehfilHandleHistory.objects.filter(mehfil=mehfil, changed_at__gte=window_start).count()


def handle_availability(raw_handle: str, *, for_mehfil: Mehfil | None = None) -> dict[str, Any]:
    """Explain whether a handle can be used, and why not when it cannot."""
    try:
        display, key = validate_handle(raw_handle)
    except ValidationError as exc:
        return {
            "handle": (raw_handle or "").strip(),
            "handle_key": None,
            "available": False,
            "reason": HandleAvailabilityReason.INVALID_FORMAT,
            "detail": exc.messages[0],
        }

    result: dict[str, Any] = {
        "handle": display,
        "handle_key": key,
        "available": False,
        "reason": None,
        "detail": "",
    }

    if is_reserved_handle(key):
        result["reason"] = HandleAvailabilityReason.RESERVED
        result["detail"] = "This handle is reserved by QalbConverfy."
        return result

    if is_blocked_handle(key):
        result["reason"] = HandleAvailabilityReason.BLOCKED
        result["detail"] = "This handle is not available."
        return result

    existing = Mehfil.objects.filter(handle_key=key).first()
    if existing is not None:
        if for_mehfil is not None and existing.pk == for_mehfil.pk:
            result["available"] = True
            return result
        result["reason"] = HandleAvailabilityReason.TAKEN
        result["detail"] = "This handle is already taken."
        return result

    # A released handle stays reserved to its previous owner for 90 days.
    reservation = (
        MehfilHandleHistory.objects.select_related("mehfil")
        .filter(handle_key=key, reserved_until__gt=timezone.now())
        .order_by("-reserved_until")
        .first()
    )
    if reservation is not None and (for_mehfil is None or reservation.mehfil_id != for_mehfil.pk):
        result["reason"] = HandleAvailabilityReason.RESERVED_BY_HISTORY
        result["detail"] = "This handle was recently released and is still reserved."
        return result

    result["available"] = True
    return result


def _release_handle(mehfil: Mehfil, *, handle: str, handle_key: str) -> None:
    MehfilHandleHistory.objects.create(
        mehfil=mehfil,
        handle=handle,
        handle_key=handle_key,
        reserved_until=timezone.now() + timedelta(days=settings.MEHFIL_HANDLE_RESERVATION_DAYS),
    )


def change_handle(*, mehfil: Mehfil, new_handle: str, request=None) -> Mehfil:
    """Change a handle: 2 per 14 days, under a row lock, old one reserved 90 days."""
    with transaction.atomic():
        locked = Mehfil.objects.select_for_update().filter(pk=mehfil.pk).first()
        if locked is None:
            raise ValidationError({"detail": "Mehfil not found."})

        changes = change_count_in_window(locked)
        if changes >= settings.MEHFIL_HANDLE_CHANGE_LIMIT:
            raise ValidationError(
                {
                    "handle": [
                        f"You can change your handle {settings.MEHFIL_HANDLE_CHANGE_LIMIT} "
                        f"times in {settings.MEHFIL_HANDLE_CHANGE_WINDOW_DAYS} days. "
                        "Try again later."
                    ]
                }
            )

        availability = handle_availability(new_handle, for_mehfil=locked)
        if not availability["available"]:
            raise ValidationError({"handle": [availability["detail"] or "Handle unavailable."]})

        display = availability["handle"]
        key = availability["handle_key"]
        if key == locked.handle_key:
            raise ValidationError({"handle": ["That is already your handle."]})

        previous_handle, previous_key = locked.handle, locked.handle_key
        _release_handle(locked, handle=previous_handle, handle_key=previous_key)

        locked.handle = display
        locked.handle_key = key
        locked.save(update_fields=["handle", "handle_key", "updated_at"])

        record_security_event(
            event_type=SecurityEventType.ADMIN_ACTION,
            user=locked.owner,
            request=request,
            metadata={
                "mehfil_handle_changed": True,
                "from_handle": previous_handle,
                "to_handle": display,
            },
        )
        logger.info("mehfil.handle_changed", mehfil_id=locked.mehfil_id)
        invalidate_public_cache(locked, extra_handle_keys=(previous_key,))
    return locked


# ---------------------------------------------------------------------------
# Creation
# ---------------------------------------------------------------------------
def create_mehfil(
    *,
    owner: User,
    handle: str,
    name: str,
    bio: str = "",
    avatar_url: str = "",
    banner_url: str = "",
    links: list | None = None,
    subdomain_enabled: bool = True,
    request=None,
) -> Mehfil:
    checks = owner_can_create(owner)
    failures = {key: check["reason"] for key, check in checks.items() if not check["ok"]}
    if failures:
        raise ValidationError(
            {
                "detail": [next(iter(failures.values()))],
                "checks": list(failures),  # names of the failing preconditions
            }
        )

    availability = handle_availability(handle)
    if not availability["available"]:
        raise ValidationError({"handle": [availability["detail"] or "Handle unavailable."]})

    cleaned_name = validate_name(name)
    cleaned_bio = validate_bio(bio)
    cleaned_links = validate_links(links or [])
    cleaned_avatar = validate_media_url(avatar_url, field="avatar_url")
    cleaned_banner = validate_media_url(banner_url, field="banner_url")

    last_error: Exception | None = None
    for _attempt in range(MEHFIL_ID_COLLISION_ATTEMPTS):
        try:
            with transaction.atomic():
                mehfil = Mehfil.objects.create(
                    owner=owner,
                    handle=availability["handle"],
                    handle_key=availability["handle_key"],
                    name=cleaned_name,
                    bio=cleaned_bio,
                    avatar_url=cleaned_avatar,
                    banner_url=cleaned_banner,
                    links=cleaned_links,
                    subdomain_enabled=subdomain_enabled,
                )
        except IntegrityError as exc:  # unique collision on mehfil_id or handle_key
            last_error = exc
            logger.warning("mehfil.create_collision", attempt=_attempt + 1)
            continue

        record_security_event(
            event_type=SecurityEventType.ADMIN_ACTION,
            user=owner,
            request=request,
            metadata={
                "mehfil_created": True,
                "mehfil_id": mehfil.mehfil_id,
                "handle": mehfil.handle,
            },
        )
        logger.info("mehfil.created", mehfil_id=mehfil.mehfil_id)
        invalidate_public_cache(mehfil)
        return mehfil

    raise ValidationError(
        {"detail": ["Could not allocate a Mehfil ID. Please retry."]}
    ) from last_error


def update_mehfil(
    *,
    mehfil: Mehfil,
    name: str | None = None,
    bio: str | None = None,
    avatar_url: str | None = None,
    banner_url: str | None = None,
    links: list | None = None,
    visibility: str | None = None,
) -> Mehfil:
    fields: list[str] = []
    if name is not None:
        mehfil.name = validate_name(name)
        fields.append("name")
    if bio is not None:
        mehfil.bio = validate_bio(bio)
        fields.append("bio")
    if avatar_url is not None:
        mehfil.avatar_url = validate_media_url(avatar_url, field="avatar_url")
        fields.append("avatar_url")
    if banner_url is not None:
        mehfil.banner_url = validate_media_url(banner_url, field="banner_url")
        fields.append("banner_url")
    if links is not None:
        mehfil.links = validate_links(links)
        fields.append("links")
    if visibility is not None:
        if visibility not in {"public", "private"}:
            raise ValidationError({"visibility": ["Choose public or private."]})
        mehfil.visibility = visibility
        fields.append("visibility")
    if fields:
        mehfil.save(update_fields=[*fields, "updated_at"])
        invalidate_public_cache(mehfil)
    return mehfil


def set_subdomain_enabled(*, mehfil: Mehfil, enabled: bool) -> Mehfil:
    mehfil.subdomain_enabled = bool(enabled)
    mehfil.save(update_fields=["subdomain_enabled", "updated_at"])
    invalidate_public_cache(mehfil)
    return mehfil


# ---------------------------------------------------------------------------
# Subdomain eligibility
# ---------------------------------------------------------------------------
def subdomain_eligibility(mehfil: Mehfil | None) -> dict[str, Any]:
    """Every condition, its state, and the URL when all of them pass."""
    if mehfil is None:
        return {
            "eligible": False,
            "subdomain_url": None,
            "failed": [SubdomainFailure.NO_MEHFIL],
            "checks": {"mehfil_exists": {"ok": False, "reason": "No Mehfil for this account."}},
        }

    checks = {
        "is_monetized": {
            "ok": bool(mehfil.is_monetized),
            "reason": "Monetization is enabled by QalbConverfy staff.",
            "failure": SubdomainFailure.NOT_MONETIZED,
        },
        "subdomain_enabled": {
            "ok": bool(mehfil.subdomain_enabled),
            "reason": "Turn the subdomain on for this Mehfil.",
            "failure": SubdomainFailure.DISABLED_BY_OWNER,
        },
        "handle_is_subdomain_safe": {
            "ok": is_subdomain_safe(mehfil.handle_key),
            "reason": "Handles with an underscore or period cannot be a subdomain.",
            "failure": SubdomainFailure.HANDLE_NOT_SUBDOMAIN_SAFE,
        },
        "label_not_reserved": {
            "ok": not is_reserved_subdomain_label(mehfil.handle_key),
            "reason": "This label is reserved for the platform.",
            "failure": SubdomainFailure.RESERVED_LABEL,
        },
        "platform_subdomains_enabled": {
            "ok": bool(getattr(settings, "MEHFIL_SUBDOMAIN_ENABLED", True)),
            "reason": "Subdomains are temporarily disabled by QalbConverfy.",
            "failure": SubdomainFailure.PLATFORM_DISABLED,
        },
    }

    failed = [check["failure"] for check in checks.values() if not check["ok"]]
    eligible = not failed
    return {
        "eligible": eligible,
        "subdomain_url": (
            f"https://{mehfil.handle_key}.{settings.PUBLIC_HOST}" if eligible else None
        ),
        "failed": failed,
        "checks": {
            name: {"ok": check["ok"], "reason": check["reason"]} for name, check in checks.items()
        },
    }


# ---------------------------------------------------------------------------
# Public lookups
# ---------------------------------------------------------------------------
def public_profile_payload(mehfil: Mehfil) -> dict[str, Any]:
    """Allow-list of public fields. No email, DOB, internal UUID or role."""
    eligibility = subdomain_eligibility(mehfil)
    return {
        "mehfil_id": mehfil.mehfil_id,
        "handle": mehfil.handle,
        "name": mehfil.name,
        "bio": mehfil.bio,
        "avatar_url": mehfil.avatar_url or None,
        "banner_url": mehfil.banner_url or None,
        "links": mehfil.links,
        "visibility": mehfil.visibility,
        "followers_count": mehfil.followers_count,
        "following_count": mehfil.following_count,
        "is_monetized": mehfil.is_monetized,
        "subdomain_url": eligibility["subdomain_url"],
        "profile_url": mehfil.profile_url,
        "created_at": mehfil.created_at.isoformat(),
    }


def _visible(mehfil: Mehfil | None) -> bool:
    return mehfil is not None and mehfil.status == MehfilStatus.ACTIVE


def resolve_by_handle(raw_handle: str, *, subdomain_lookup: bool = False) -> dict[str, Any] | None:
    """Public profile by handle, including the "moved" answer for old handles."""
    try:
        display, key = validate_handle(raw_handle)
    except ValidationError:
        return None

    mehfil = Mehfil.objects.with_owner().filter(handle_key=key).first()
    if mehfil is not None and _visible(mehfil):
        return _public_result(mehfil, subdomain_lookup=subdomain_lookup)

    if mehfil is not None:
        # Suspended or deleted: never expose it, and never fall through to history.
        return None

    previous = (
        MehfilHandleHistory.objects.select_related("mehfil__owner")
        .filter(handle_key=key, mehfil__status=MehfilStatus.ACTIVE)
        .order_by("-changed_at")
        .first()
    )
    if previous is None:
        return None

    return {
        "status": PublicLookupStatus.MOVED,
        "requested_handle": display,
        "handle": previous.mehfil.handle,
        "mehfil_id": previous.mehfil.mehfil_id,
        "profile_url": previous.mehfil.profile_url,
    }


def resolve_by_mehfil_id(
    mehfil_id: str, *, subdomain_lookup: bool = False
) -> dict[str, Any] | None:
    mehfil = Mehfil.objects.with_owner().filter(mehfil_id=mehfil_id).first()
    if mehfil is None or not _visible(mehfil):
        return None
    return _public_result(mehfil, subdomain_lookup=subdomain_lookup)


def _public_result(mehfil: Mehfil, *, subdomain_lookup: bool) -> dict[str, Any]:
    if subdomain_lookup:
        eligibility = subdomain_eligibility(mehfil)
        if not eligibility["eligible"]:
            return {
                "status": PublicLookupStatus.UNAVAILABLE_SUBDOMAIN,
                "handle": mehfil.handle,
                "profile_url": mehfil.profile_url,
                "reason": eligibility["failed"][0] if eligibility["failed"] else None,
            }
    return {"status": PublicLookupStatus.ACTIVE, **public_profile_payload(mehfil)}


def subdomain_label_from_host(host: str) -> str | None:
    """Return the label when ``host`` is a creator subdomain, else ``None``."""
    host = (host or "").split(":")[0].lower()
    suffix = f".{settings.PUBLIC_HOST.lower()}"
    if not host.endswith(suffix):
        return None
    label = host[: -len(suffix)]
    if not label or "." in label:
        return None
    return label


# ---------------------------------------------------------------------------
# Staff actions and soft deletion
# ---------------------------------------------------------------------------
def set_monetization(*, mehfil: Mehfil, is_monetized: bool, request=None) -> Mehfil:
    mehfil.is_monetized = bool(is_monetized)
    mehfil.save(update_fields=["is_monetized", "updated_at"])
    invalidate_public_cache(mehfil)
    record_security_event(
        event_type=SecurityEventType.ADMIN_ACTION,
        user=mehfil.owner,
        request=request,
        metadata={
            "mehfil_id": mehfil.mehfil_id,
            "is_monetized": mehfil.is_monetized,
        },
    )
    return mehfil


def set_status(*, mehfil: Mehfil, status: str, request=None) -> Mehfil:
    mehfil.status = status
    mehfil.save(update_fields=["status", "updated_at"])
    invalidate_public_cache(mehfil)
    record_security_event(
        event_type=SecurityEventType.ADMIN_ACTION,
        user=mehfil.owner,
        request=request,
        metadata={"mehfil_id": mehfil.mehfil_id, "status": status},
    )
    return mehfil


def soft_delete_mehfil(*, mehfil: Mehfil, request=None) -> Mehfil:
    """Anonymise the profile but keep the row so the Mehfil ID is never reused."""
    with transaction.atomic():
        mehfil.status = MehfilStatus.DELETED
        mehfil.name = "Deleted Mehfil"
        mehfil.bio = ""
        mehfil.links = []
        mehfil.avatar_url = ""
        mehfil.banner_url = ""
        mehfil.subdomain_enabled = False
        mehfil.is_monetized = False
        mehfil.save(
            update_fields=[
                "status",
                "name",
                "bio",
                "links",
                "avatar_url",
                "banner_url",
                "subdomain_enabled",
                "is_monetized",
                "updated_at",
            ]
        )
        record_security_event(
            event_type=SecurityEventType.ADMIN_ACTION,
            user=mehfil.owner,
            request=request,
            metadata={"mehfil_id": mehfil.mehfil_id, "mehfil_deleted": True},
        )
        invalidate_public_cache(mehfil)
    return mehfil


def mehfil_for_owner(owner: User) -> Mehfil | None:
    return (
        Mehfil.objects.filter(owner=owner)
        .exclude(status=MehfilStatus.DELETED)
        .order_by("-created_at")
        .first()
    )


def handle_key_for_owner(owner: User) -> str | None:
    mehfil = mehfil_for_owner(owner)
    return mehfil.handle_key if mehfil else None


def safe_handle_key(raw_handle: str) -> str | None:
    try:
        return handle_key_of(raw_handle)
    except ValidationError:
        return None
