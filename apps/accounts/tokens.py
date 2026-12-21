"""Signed, expiring tokens for data-export downloads."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core import signing

EXPORT_SALT = "qalb.data-export"


def make_export_token(*, export_id: str, user_id: str) -> str:
    return signing.dumps({"eid": str(export_id), "uid": str(user_id)}, salt=EXPORT_SALT)


def read_export_token(token: str) -> dict[str, Any] | None:
    """Return the payload, or ``None`` when invalid or expired."""
    try:
        payload = signing.loads(token, salt=EXPORT_SALT, max_age=settings.EXPORT_LINK_TTL_SECONDS)
    except (signing.BadSignature, signing.SignatureExpired):
        return None
    if not isinstance(payload, dict) or "eid" not in payload or "uid" not in payload:
        return None
    return payload
