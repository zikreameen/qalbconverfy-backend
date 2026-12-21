"""Per-kind content rules. Limits come from settings so ops can tune them."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError

from apps.content.constants import ContentKind, MediaType


def _fail(field: str, message: str) -> None:
    raise ValidationError({field: [message]})


def validate_caption(caption: str) -> str:
    text = caption or ""
    if len(text) > settings.CONTENT_CAPTION_MAX:
        _fail("caption", f"Captions are limited to {settings.CONTENT_CAPTION_MAX} characters.")
    return text


def validate_poll(poll: Any) -> dict:
    if not poll:
        return {}
    if not isinstance(poll, dict):
        _fail("poll", "A poll must be an object with question and options.")
    question = str(poll.get("question") or "").strip()
    options = poll.get("options") or []
    if not question:
        _fail("poll", "A poll needs a question.")
    if len(question) > 200:
        _fail("poll", "Keep the poll question under 200 characters.")
    if not isinstance(options, list) or not (2 <= len(options) <= 4):
        _fail("poll", "A poll needs between 2 and 4 options.")
    cleaned = [str(option).strip()[:100] for option in options if str(option).strip()]
    if len(cleaned) != len(options):
        _fail("poll", "Poll options cannot be empty.")
    return {"question": question, "options": cleaned}


def validate_chapters(chapters: Any) -> list[dict]:
    if not chapters:
        return []
    if not isinstance(chapters, list):
        _fail("chapters", "Chapters must be a list.")
    cleaned: list[dict] = []
    last_start = -1
    for chapter in chapters:
        if not isinstance(chapter, dict):
            _fail("chapters", "Each chapter needs a title and a start time.")
        title = str(chapter.get("title") or "").strip()
        start_ms = chapter.get("start_ms")
        if not title or len(title) > 100:
            _fail("chapters", "Each chapter needs a title of at most 100 characters.")
        if not isinstance(start_ms, int) or start_ms < 0:
            _fail("chapters", "Each chapter needs a start_ms of 0 or more.")
        if start_ms <= last_start:
            _fail("chapters", "Chapters must be ordered by start_ms without duplicates.")
        last_start = start_ms
        cleaned.append({"title": title, "start_ms": start_ms})
    return cleaned


def validate_media(kind: str, media: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Media entries carry type/mime/size/duration as recorded at sign time."""
    types = [entry["type"] for entry in media]

    if kind == ContentKind.POST:
        if not 1 <= len(media) <= settings.CONTENT_POST_MAX_MEDIA:
            _fail(
                "media",
                f"A post needs between 1 and {settings.CONTENT_POST_MAX_MEDIA} media items.",
            )
        if any(media_type not in {MediaType.IMAGE, MediaType.VIDEO} for media_type in types):
            _fail("media", "A post accepts images and videos only.")

    elif kind == ContentKind.LOOP:
        if len(media) != 1:
            _fail("media", "A loop is exactly one vertical video.")
        entry = media[0]
        if entry["type"] != MediaType.VIDEO:
            _fail("media", "A loop must be a video.")
        duration = entry.get("duration_ms") or 0
        if duration <= 0:
            _fail("media", "A loop needs a video duration.")
        if duration > settings.CONTENT_LOOP_MAX_DURATION_SECONDS * 1000:
            _fail(
                "media",
                f"Loops are limited to {settings.CONTENT_LOOP_MAX_DURATION_SECONDS} seconds.",
            )
        width, height = entry.get("width"), entry.get("height")
        if width and height and height < width:
            _fail("media", "A loop must be a vertical video.")

    elif kind == ContentKind.VIDEO:
        if len(media) != 1:
            _fail("media", "A video is exactly one video file.")
        entry = media[0]
        if entry["type"] != MediaType.VIDEO:
            _fail("media", "A video must be a video file.")
        duration = entry.get("duration_ms") or 0
        if duration > settings.CONTENT_VIDEO_MAX_DURATION_SECONDS * 1000:
            hours = settings.CONTENT_VIDEO_MAX_DURATION_SECONDS // 3600
            _fail("media", f"Videos are limited to {hours} hours.")

    elif kind == ContentKind.STORY:
        if len(media) != 1:
            _fail("media", "A story is exactly one image or video.")
        entry = media[0]
        if entry["type"] not in {MediaType.IMAGE, MediaType.VIDEO}:
            _fail("media", "A story accepts an image or a video.")
        if entry["type"] == MediaType.VIDEO:
            duration = entry.get("duration_ms") or 0
            if duration > settings.CONTENT_STORY_MAX_DURATION_SECONDS * 1000:
                limit = settings.CONTENT_STORY_MAX_DURATION_SECONDS
                _fail("media", f"Story videos are limited to {limit} seconds.")

    elif kind == ContentKind.COMMUNITY:
        if media:
            _fail("media", "A community post is text only; attach media as a post instead.")

    else:  # pragma: no cover - the serializer restricts the choices
        _fail("kind", "Unknown content kind.")

    return media


def validate_content_shape(
    *,
    kind: str,
    media: list[dict[str, Any]],
    caption: str,
    title: str = "",
    description: str = "",
    chapters: Any = None,
    poll: Any = None,
) -> dict[str, Any]:
    """Validate the whole payload for a kind and return the cleaned extras."""
    validate_caption(caption)
    validate_media(kind, media)

    cleaned: dict[str, Any] = {"chapters": [], "poll": {}}

    if kind == ContentKind.VIDEO:
        title = (title or "").strip()
        if not title:
            _fail("title", "A video needs a title.")
        if len(title) > settings.CONTENT_VIDEO_TITLE_MAX:
            _fail("title", f"Titles are limited to {settings.CONTENT_VIDEO_TITLE_MAX} characters.")
        if len(description or "") > settings.CONTENT_VIDEO_DESCRIPTION_MAX:
            _fail(
                "description",
                f"Descriptions are limited to {settings.CONTENT_VIDEO_DESCRIPTION_MAX} characters.",
            )
        cleaned["chapters"] = validate_chapters(chapters)
    else:
        if title:
            _fail("title", "Only videos take a title.")
        if chapters:
            _fail("chapters", "Only videos take chapters.")

    if kind == ContentKind.COMMUNITY:
        if not (caption or "").strip():
            _fail("caption", "A community post needs text.")
        cleaned["poll"] = validate_poll(poll)
    elif poll:
        _fail("poll", "Only community posts can carry a poll.")

    return cleaned
