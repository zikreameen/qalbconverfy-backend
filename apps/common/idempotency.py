"""Idempotency-Key support for unsafe endpoints.

A client sends ``Idempotency-Key: <8-128 safe chars>``. The first successful
response is cached for 24 hours and replayed for repeats, so a retried POST
never creates a second resource. A concurrent duplicate gets HTTP 409.

Usage::

    class ExportCreateView(APIView):
        @idempotent("accounts.export_create")
        def post(self, request): ...
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from functools import wraps
from typing import Any

from django.core.cache import cache
from django.http import JsonResponse
from rest_framework import status

from apps.common.errors import error_response

_IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9_.:-]{8,128}$")
LOCK_TTL_SECONDS = 30
DEFAULT_TTL_SECONDS = 24 * 60 * 60


def _cache_key(scope: str, request: Any, raw: str) -> str:
    user = getattr(request, "user", None)
    user_id = (
        str(getattr(user, "pk", "anon")) if getattr(user, "is_authenticated", False) else "anon"
    )
    digest = hashlib.sha256(raw.encode()).hexdigest()[:40]
    return f"idem:{scope}:{user_id}:{digest}"


def idempotent(
    scope: str, *, ttl_seconds: int = DEFAULT_TTL_SECONDS
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(view_method: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view_method)
        def wrapper(self: Any, request: Any, *args: Any, **kwargs: Any) -> Any:
            raw = (request.headers.get("Idempotency-Key") or "").strip()
            if not raw:
                return view_method(self, request, *args, **kwargs)
            if not _IDEMPOTENCY_RE.match(raw):
                return error_response(
                    status.HTTP_400_BAD_REQUEST,
                    "invalid_idempotency_key",
                    "Idempotency-Key must be 8-128 characters of A-Z, a-z, 0-9, _ . : -",
                    request=request,
                )

            key = _cache_key(scope, request, raw)
            cached = cache.get(key)
            if isinstance(cached, dict):
                response = JsonResponse(cached.get("body") or {}, status=cached.get("status", 200))
                response["Idempotency-Replayed"] = "true"
                return response

            lock_key = f"{key}:lock"
            if not cache.add(lock_key, "1", timeout=LOCK_TTL_SECONDS):
                return error_response(
                    status.HTTP_409_CONFLICT,
                    "idempotency_key_in_use",
                    "A request with this Idempotency-Key is already in progress.",
                    request=request,
                )
            try:
                response = view_method(self, request, *args, **kwargs)
            finally:
                cache.delete(lock_key)

            if getattr(response, "status_code", 500) < 400:
                cache.set(
                    key,
                    {"status": response.status_code, "body": getattr(response, "data", {})},
                    timeout=ttl_seconds,
                )
            return response

        return wrapper

    return decorator
