"""Cache + ETag helpers for public read endpoints.

Public payloads are cached in Redis for a short window and answered with an
ETag so a returning client gets a cheap ``304 Not Modified``. Keys are built by
the caller and always include the resource identity, never a user id.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.core.cache import cache
from django.http import HttpRequest
from rest_framework.response import Response

DEFAULT_PUBLIC_CACHE_SECONDS = 60


def etag_for(payload: Any) -> str:
    body = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return f'W/"{hashlib.sha256(body).hexdigest()[:32]}"'


def cached_public_response(
    request: HttpRequest,
    *,
    cache_key: str,
    builder: Callable[[], dict[str, Any] | None],
    timeout: int = DEFAULT_PUBLIC_CACHE_SECONDS,
    not_found_status: int = 404,
) -> Response:
    """Return ``builder()`` with ETag + Cache-Control, caching the payload.

    ``builder`` returning ``None`` is treated as "not found" and is not cached.
    """
    payload = cache.get(cache_key)
    if payload is None:
        payload = builder()
        if payload is None:
            return Response({"detail": "Not found."}, status=not_found_status)
        cache.set(cache_key, payload, timeout=timeout)

    etag = etag_for(payload)
    if request.headers.get("If-None-Match") == etag:
        response = Response(status=304)
        response["ETag"] = etag
        response["Cache-Control"] = f"public, max-age={timeout}"
        return response

    response = Response(payload)
    response["ETag"] = etag
    response["Cache-Control"] = f"public, max-age={timeout}"
    return response


def invalidate(*cache_keys: str) -> None:
    for key in cache_keys:
        if key:
            cache.delete(key)


def public_handle_key(handle_key: str, *, subdomain: bool = False) -> str:
    return f"mehfil:public:{'sub' if subdomain else 'handle'}:{handle_key}"


def public_id_key(mehfil_id: str, *, subdomain: bool = False) -> str:
    return f"mehfil:public:{'sub' if subdomain else 'id'}:{mehfil_id}"
