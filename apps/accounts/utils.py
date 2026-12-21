"""Small pure helpers for the accounts app."""

from __future__ import annotations

import hashlib
import ipaddress
import re

from django.conf import settings

_UA_PATTERNS: tuple[tuple[str, str], ...] = (
    ("iphone", "iPhone"),
    ("ipad", "iPad"),
    ("android", "Android"),
    ("windows", "Windows"),
    ("macintosh", "macOS"),
    ("mac os x", "macOS"),
    ("cros", "ChromeOS"),
    ("linux", "Linux"),
)

_BROWSER_PATTERNS: tuple[tuple[str, str], ...] = (
    ("edg/", "Edge"),
    ("opr/", "Opera"),
    ("chrome/", "Chrome"),
    ("firefox/", "Firefox"),
    ("safari/", "Safari"),
)

_SAFE_METADATA_KEY_RE = re.compile(r"^(?!.*(password|otp|code|token|secret|key)).*$", re.I)


def hash_email(email: str) -> str:
    """Stable, non-reversible identifier for an email address.

    Used for rate-limit keys and for security-event metadata so that neither
    Redis nor the database stores a raw address for failed attempts.
    """
    normalized = (email or "").strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:32]


def device_name_from_user_agent(user_agent: str) -> str:
    """Human-readable device label such as ``Chrome on Android``."""
    ua = (user_agent or "").lower()
    if not ua:
        return "Unknown device"
    platform = next((label for needle, label in _UA_PATTERNS if needle in ua), "")
    browser = next((label for needle, label in _BROWSER_PATTERNS if needle in ua), "")
    if platform and browser:
        return f"{browser} on {platform}"
    return browser or platform or "Unknown device"


def scrub_metadata(metadata: dict | None) -> dict:
    """Drop any key that could carry a credential before persisting metadata."""
    if not metadata:
        return {}
    return {
        str(key)[:64]: value
        for key, value in metadata.items()
        if _SAFE_METADATA_KEY_RE.match(str(key))
    }


def _clean_ip(raw: str | None) -> str | None:
    """Return a canonical IP string, or ``None`` when it is not an address."""
    if not raw:
        return None
    candidate = raw.strip()
    if candidate.startswith("[") and "]" in candidate:  # [2001:db8::1]:443
        candidate = candidate[1 : candidate.index("]")]
    elif candidate.count(":") == 1:  # 203.0.113.7:54321
        candidate = candidate.split(":", 1)[0]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def client_ip(request) -> str | None:
    """Resolve the real client IP behind our reverse proxies.

    ``X-Forwarded-For`` reads ``client, proxy1, proxy2, ...`` where each proxy
    appends the address it received the connection from. Only the entries added
    by *our* proxies are trustworthy, so we count back ``TRUSTED_PROXY_COUNT``
    from the right; left-most values are attacker-controlled and never used.

    * ``TRUST_X_FORWARDED_FOR = False`` or ``TRUSTED_PROXY_COUNT = 0``: use
      ``REMOTE_ADDR`` only.
    * fewer hops in the header than configured: the header is not trustworthy,
      so fall back to ``REMOTE_ADDR``.
    """
    if request is None:
        return None

    remote = _clean_ip(request.META.get("REMOTE_ADDR"))
    trusted_hops = int(getattr(settings, "TRUSTED_PROXY_COUNT", 1) or 0)
    if not getattr(settings, "TRUST_X_FORWARDED_FOR", True) or trusted_hops <= 0:
        return remote

    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if not forwarded:
        return remote

    hops = [part.strip() for part in forwarded.split(",") if part.strip()]
    index = len(hops) - trusted_hops
    if index < 0 or index >= len(hops):
        return remote
    return _clean_ip(hops[index]) or remote


def user_agent(request) -> str:
    if request is None:
        return ""
    return (request.META.get("HTTP_USER_AGENT") or "")[:300]
