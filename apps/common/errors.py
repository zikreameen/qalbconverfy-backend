"""Uniform API error envelope.

Every error response has the same shape::

    {"error": {"code": "...", "message": "...", "details": {...}, "request_id": "..."}}

Clients switch on ``error.code``, never on the message.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import structlog
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpRequest, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = structlog.get_logger(__name__)

DEFAULT_CODES = {
    status.HTTP_400_BAD_REQUEST: "bad_request",
    status.HTTP_401_UNAUTHORIZED: "not_authenticated",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_410_GONE: "gone",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "unsupported_media_type",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
    status.HTTP_500_INTERNAL_SERVER_ERROR: "server_error",
    status.HTTP_503_SERVICE_UNAVAILABLE: "service_unavailable",
}


def request_id_of(request: HttpRequest | None) -> str | None:
    return getattr(request, "request_id", None) if request is not None else None


def error_payload(
    code: str,
    message: str,
    *,
    details: Any = None,
    request: HttpRequest | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details if details is not None else {},
            "request_id": request_id_of(request),
        }
    }


def error_response(
    http_status: int,
    code: str,
    message: str,
    *,
    details: Any = None,
    request: HttpRequest | None = None,
) -> JsonResponse:
    response = JsonResponse(
        error_payload(code, message, details=details, request=request),
        status=http_status,
    )
    if http_status == status.HTTP_429_TOO_MANY_REQUESTS:
        response["Cache-Control"] = "no-store"
    return response


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF exception handler producing the uniform envelope."""
    response = drf_exception_handler(exc, context)
    request = context.get("request")
    view = context.get("view")

    if response is None:
        logger.exception(
            "api.unhandled_exception",
            view=getattr(view, "__class__", type(None)).__name__,
            exc_type=type(exc).__name__,
        )
        return Response(
            error_payload(
                "server_error",
                "An unexpected error occurred.",
                request=request,
            ),
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    code = DEFAULT_CODES.get(response.status_code, "error")
    details: Any = {}
    message = "Request failed."

    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
        message = "Some fields are invalid."
        detail = exc.detail
        details = detail if isinstance(detail, dict) else {"non_field_errors": detail}
    elif isinstance(exc, exceptions.Throttled):
        wait = getattr(exc, "wait", None)
        code = "rate_limited"
        message = "Too many requests. Please slow down and try again later."
        details = {"retry_after": wait} if wait else {}
        if wait:
            response["Retry-After"] = str(int(wait))
    elif isinstance(exc, exceptions.NotAuthenticated):
        code = "not_authenticated"
        message = "Authentication credentials were not provided or are invalid."
    elif isinstance(exc, exceptions.AuthenticationFailed):
        code = "authentication_failed"
        message = "Unable to sign in with the provided credentials."
    elif isinstance(exc, exceptions.PermissionDenied):
        code = "permission_denied"
        message = "You do not have permission to perform this action."
        # DRF's SessionAuthentication raises PermissionDenied for a bad CSRF
        # token; the SPA must be able to tell that apart from a role problem.
        if "csrf" in str(getattr(exc, "detail", "")).lower():
            code = "csrf_failed"
            message = "CSRF verification failed. Fetch a fresh CSRF token and retry."
    elif isinstance(exc, exceptions.NotFound):
        code = "not_found"
        message = "The requested resource was not found."
    elif isinstance(exc, exceptions.MethodNotAllowed):
        code = "method_not_allowed"
        # Name the method and the ones that do work: "This method is not allowed
        # for this endpoint." alone sent people hunting in the wrong place.
        method = getattr(request, "method", "?")
        allowed = _allowed_methods(context.get("view"))
        message = f"Method {method} is not allowed on this endpoint."
        if allowed:
            message += f" Allowed: {', '.join(allowed)}."
    elif isinstance(exc, exceptions.APIException):
        message = str(exc.detail) if exc.detail else message
        if isinstance(exc.detail, (dict, list)):
            details = exc.detail
            message = "Request failed."

    response.data = error_payload(code, message, details=details, request=request)
    return response


def _allowed_methods(view: Any) -> list[str]:
    """The methods a DRF view actually implements, for the 405 message."""
    if view is None:
        return []
    names = getattr(
        view, "http_method_names", ["get", "post", "put", "patch", "delete", "head", "options"]
    )
    allowed = [name.upper() for name in names if getattr(view, name, None) is not None]
    return [name for name in allowed if name not in {"OPTIONS"}]


def service_errors(func: Callable[..., Any]) -> Callable[..., Any]:
    """Translate Django ``ValidationError`` from the service layer into DRF's.

    Services raise ``django.core.exceptions.ValidationError`` because they are
    also called from forms and Celery tasks; without this the API would answer
    500 for a validation failure.
    """
    from functools import wraps

    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except DjangoValidationError as exc:
            detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
            raise exceptions.ValidationError(detail) from exc

    return wrapper


def csrf_failure(request: HttpRequest, reason: str = "") -> JsonResponse:
    """JSON CSRF failure for the SPA instead of Django's HTML page."""
    logger.warning("csrf.failure", reason=reason, path=request.path)
    return error_response(
        status.HTTP_403_FORBIDDEN,
        "csrf_failed",
        "CSRF verification failed. Fetch a fresh CSRF token and retry.",
        request=request,
    )
