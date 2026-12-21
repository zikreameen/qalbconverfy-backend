"""Liveness and readiness probes."""

from __future__ import annotations

from django.core.cache import cache
from django.db import connections
from django.http import HttpRequest, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@require_GET
@never_cache
def healthz(request: HttpRequest) -> JsonResponse:
    """Liveness: the process is up. Never touches dependencies."""
    return JsonResponse({"status": "ok", "service": "qalbconverfy-api"})


@require_GET
@never_cache
def readyz(request: HttpRequest) -> JsonResponse:
    """Readiness: the database and Redis cache answer."""
    checks: dict[str, str] = {}
    healthy = True

    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {type(exc).__name__}"
        healthy = False

    try:
        cache.set("healthz:ping", "1", timeout=5)
        if cache.get("healthz:ping") == "1":
            checks["cache"] = "ok"
        else:
            checks["cache"] = "error: cache read mismatch"
            healthy = False
    except Exception as exc:
        checks["cache"] = f"error: {type(exc).__name__}"
        healthy = False

    return JsonResponse(
        {"status": "ok" if healthy else "unavailable", "checks": checks},
        status=200 if healthy else 503,
    )
