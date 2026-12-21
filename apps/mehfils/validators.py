"""Mehfil field validation shared by serializers and services."""

from __future__ import annotations

from urllib.parse import urlparse

from django.conf import settings
from django.core.exceptions import ValidationError

LINK_LABEL_MAX = 40


def validate_links(value: object) -> list[dict[str, str]]:
    """Up to five ``{"label", "url"}`` entries, https only, no credentials.

    Errors are raised as a flat list of messages: Django's ``ValidationError``
    does not accept a dict nested inside a dict.
    """
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError(["Links must be a list."])
    if len(value) > settings.MEHFIL_MAX_LINKS:
        raise ValidationError([f"At most {settings.MEHFIL_MAX_LINKS} links are allowed."])

    cleaned: list[dict[str, str]] = []
    seen: set[str] = set()
    errors: list[str] = []

    for position, entry in enumerate(value, start=1):
        if not isinstance(entry, dict):
            errors.append(f"Link {position}: expected an object with label and url.")
            continue
        label = str(entry.get("label") or "").strip()
        url = str(entry.get("url") or "").strip()
        if not url:
            errors.append(f"Link {position}: a URL is required.")
            continue
        if len(label) > LINK_LABEL_MAX:
            errors.append(f"Link {position}: keep labels under {LINK_LABEL_MAX} characters.")
            continue

        parsed = urlparse(url)
        if parsed.scheme != "https":
            errors.append(f"Link {position}: links must use https.")
            continue
        if not parsed.hostname or "." not in parsed.hostname:
            errors.append(f"Link {position}: enter a valid https URL.")
            continue
        if parsed.username or parsed.password:
            errors.append(f"Link {position}: URLs cannot contain credentials.")
            continue
        if url in seen:
            errors.append(f"Link {position}: this link is duplicated.")
            continue
        seen.add(url)
        cleaned.append({"label": label, "url": url})

    if errors:
        raise ValidationError(errors)
    return cleaned


def validate_name(value: str) -> str:
    name = " ".join((value or "").split())
    if not (1 <= len(name) <= 60):
        raise ValidationError("A Mehfil name must be between 1 and 60 characters.")
    return name


def validate_bio(value: str) -> str:
    bio = (value or "").strip()
    if len(bio) > 300:
        raise ValidationError("A bio can be at most 300 characters.")
    return bio


def validate_media_url(value: str, *, field: str) -> str:
    url = (value or "").strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValidationError({field: ["Use an https URL."]})
    if len(url) > 500:
        raise ValidationError({field: ["URL is too long."]})
    return url
