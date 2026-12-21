"""Small, non-API views used by the frontend and by platform probes."""

from __future__ import annotations

from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET


@ensure_csrf_cookie
@require_GET
def csrf_bootstrap(request: HttpRequest) -> JsonResponse:
    """Hand the browser its CSRF cookie before any unsafe request.

    The frontend is same-origin (Next.js proxies ``/api/v1`` and ``/_allauth`` to
    this service), so a GET here sets ``qalb_csrf`` on the *frontend* host and the
    next POST can echo it back in ``X-CSRFToken``.
    """
    return JsonResponse({"ok": True})


@require_GET
def service_root(request: HttpRequest) -> JsonResponse:
    """A small, non-sensitive answer on ``/`` for platform probes."""
    return JsonResponse({"service": "qalbconverfy-api", "status": "ok", "docs": "/api/v1/docs"})
