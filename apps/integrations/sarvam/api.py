"""AI endpoints backed by Sarvam (translation, speech, moderation hint)."""

from __future__ import annotations

from typing import cast

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import Throttled, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import throttling
from apps.accounts.models import User
from apps.integrations.sarvam import services
from apps.moderation.api.permissions import IsStaffUser

AI_LIMIT = throttling.Limit(max_requests=60, window_seconds=3600)
MAX_TRANSLATE_CHARS = 2000


def current_user(request: Request) -> User:
    return cast(User, request.user)


def payload_of(request: Request) -> dict:
    """DRF types ``request.data`` as a union; these endpoints only accept JSON objects."""
    data = request.data
    return data if isinstance(data, dict) else {}


def _guard(request: Request) -> None:
    result = throttling.consume("ai", "account", str(current_user(request).pk), AI_LIMIT)
    if not result.allowed:
        raise Throttled(wait=result.retry_after)


class TranslateView(APIView):
    """POST /api/v1/ai/translate — Zubaan Bridge."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        _guard(request)
        text = (payload_of(request).get("text") or "").strip()
        target = (payload_of(request).get("target_language_code") or "").strip()
        source = (payload_of(request).get("source_language_code") or "auto").strip()
        if not text or len(text) > MAX_TRANSLATE_CHARS:
            raise ValidationError(
                {"text": [f"Provide text of 1-{MAX_TRANSLATE_CHARS} characters."]}
            )
        if not target:
            raise ValidationError({"target_language_code": ["This field is required."]})

        translated = services.translate_text(
            text=text, target_language_code=target, source_language_code=source
        )
        if translated is None:
            return Response(
                {
                    "error": {
                        "code": "ai_not_configured",
                        "message": "Translation is not available right now.",
                    }
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(
            {
                "translated_text": translated,
                "target_language_code": target,
                "source_language_code": source,
            }
        )


class SpeakView(APIView):
    """POST /api/v1/ai/speak — returns audio/mpeg bytes."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=OpenApiTypes.OBJECT, responses={(200, "audio/mpeg"): OpenApiTypes.BINARY}
    )
    def post(self, request: Request) -> HttpResponse:
        _guard(request)
        text = (payload_of(request).get("text") or "").strip()
        language = (payload_of(request).get("language_code") or "").strip()
        speaker = (payload_of(request).get("speaker") or "meera").strip()
        if not text or not language:
            raise ValidationError({"text": ["text and language_code are required."]})

        audio = services.synthesize_speech(text=text, language_code=language, speaker=speaker)
        if audio is None:
            return Response(
                {
                    "error": {
                        "code": "ai_not_configured",
                        "message": "Speech synthesis is not available right now.",
                    }
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        response = HttpResponse(audio, content_type="audio/mpeg")
        response["Cache-Control"] = "private, max-age=600"
        return response


class ModerationHintView(APIView):
    """POST /api/v1/ai/moderate — staff-only policy hint."""

    permission_classes = [IsStaffUser]

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    def post(self, request: Request) -> Response:
        text = (payload_of(request).get("text") or "").strip()
        if not text:
            raise ValidationError({"text": ["This field is required."]})
        hint = services.moderation_hint(text=text)
        if hint is None:
            return Response(
                {
                    "error": {
                        "code": "ai_not_configured",
                        "message": "The moderation assistant is not available.",
                    }
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"hint": hint})


class AIStatusView(APIView):
    permission_classes = [IsStaffUser]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        return Response(services.status())
