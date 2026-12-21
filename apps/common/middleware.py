"""Request correlation and access logging middleware."""

from __future__ import annotations

import re
import time
import uuid

import structlog
from django.conf import settings
from django.http import HttpRequest, HttpResponse

logger = structlog.get_logger(__name__)

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_HEALTH_PATHS = frozenset({"/healthz", "/readyz"})


def _validated_request_id(raw: str | None) -> str:
    if raw and _REQUEST_ID_RE.match(raw):
        return raw
    return uuid.uuid4().hex


class RequestIDMiddleware:
    """Attach a request id to the request, the logs and the response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = _validated_request_id(request.META.get(settings.REQUEST_ID_HEADER))
        request.request_id = request_id  # type: ignore[attr-defined]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = self.get_response(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
        response[settings.REQUEST_ID_RESPONSE_HEADER] = request_id
        return response


class AccessLogMiddleware:
    """One structured log line per request. No PII: user id only."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        started = time.monotonic()
        response = self.get_response(request)
        if request.path in _HEALTH_PATHS:
            return response
        user = getattr(request, "user", None)
        user_id = None
        if user is not None and getattr(user, "is_authenticated", False):
            user_id = str(user.pk)
        logger.info(
            "request.completed",
            method=request.method,
            path=request.path,
            status=response.status_code,
            duration_ms=round((time.monotonic() - started) * 1000, 2),
            user_id=user_id,
            request_id=getattr(request, "request_id", None),
        )
        return response
