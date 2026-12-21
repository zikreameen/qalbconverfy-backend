"""Likes, comments, saves, reposts, view counting and the outbox.

Counters live on ``content.Content`` and move inside the same transaction as the
row that changed, using ``F()`` expressions. Decrements go through ``Greatest``
so a double-unlike can never make a counter negative.
"""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import Any

import structlog
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Q, Value
from django.db.models.functions import Greatest
from django.utils import timezone

from apps.content.constants import ContentStatus
from apps.content.models import Content
from apps.engagement.constants import (
    COMMENT_EDIT_WINDOW_MINUTES,
    COMMENT_TEXT_MAX,
    DEFAULT_COLLECTION_NAME,
    OutboxEventType,
)
from apps.engagement.models import (
    Collection,
    Comment,
    CommentLike,
    Like,
    OutboxEvent,
    PendingView,
    Repost,
    Save,
)
from apps.mehfils.models import Mehfil

logger = structlog.get_logger(__name__)

ZERO = Value(0)
VIEW_DEDUPE_PREFIX = "engagement:view:dedupe"
VIEW_BUFFER_PREFIX = "engagement:view:buffer"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _bump(model: type[Content] | type[Comment], pk: Any, field: str, delta: int) -> None:
    if delta > 0:
        model.objects.filter(pk=pk).update(**{field: F(field) + delta})
    else:
        model.objects.filter(pk=pk).update(**{field: Greatest(F(field) - abs(delta), ZERO)})


def _create_once(model, *, lookup, defaults=None):
    """Create a unique row, tolerating a concurrent duplicate.

    ``lookup`` holds only the unique pair and ``defaults`` the rest (for a save
    that is the collection, which may change later without a second row).
    ``get_or_create`` inside an outer ``atomic`` block can still surface an
    ``IntegrityError`` when two workers insert the same pair at once; catching it
    and re-reading the row keeps the API idempotent and the counter exact.
    """
    try:
        with transaction.atomic():
            return model.objects.create(**lookup, **(defaults or {})), True
    except IntegrityError:
        existing = model.objects.filter(**lookup).first()
        if existing is None:  # pragma: no cover - the row must exist now
            raise
        return existing, False


def emit_event(
    event_type: str,
    *,
    actor: Mehfil | None = None,
    content: Content | None = None,
    comment: Comment | None = None,
    payload: dict | None = None,
) -> OutboxEvent:
    """Write an outbox row in the caller's transaction.

    The row is created immediately so it is atomic with the change that caused
    it (the classic outbox pattern); the relay that turns rows into
    notifications is M10 and reads ``processed_at IS NULL``.
    """
    event = OutboxEvent.objects.create(
        type=event_type,
        actor=actor,
        content=content,
        comment=comment,
        payload=payload or {},
    )
    transaction.on_commit(lambda: logger.debug("outbox.event", event_id=event.pk, type=event_type))
    return event


def _assert_visible(content: Content, mehfil: Mehfil | None) -> None:
    if content.status != ContentStatus.PUBLISHED or content.deleted_at is not None:
        raise ValidationError({"detail": ["This content is not available."]})
    if content.expires_at is not None and content.expires_at <= timezone.now():
        raise ValidationError({"detail": ["This content has expired."]})


# ---------------------------------------------------------------------------
# Likes
# ---------------------------------------------------------------------------
def like_content(*, content: Content, mehfil: Mehfil) -> dict[str, Any]:
    _assert_visible(content, mehfil)
    with transaction.atomic():
        _like, created = _create_once(Like, lookup={"content": content, "mehfil": mehfil})
        if created:
            _bump(Content, content.pk, "like_count", 1)
            emit_event(
                OutboxEventType.LIKE,
                actor=mehfil,
                content=content,
                payload={"content_author_id": str(content.mehfil_id)},
            )
    content.refresh_from_db(fields=["like_count"])
    return {"liked": True, "created": created, "like_count": content.like_count}


def unlike_content(*, content: Content, mehfil: Mehfil) -> dict[str, Any]:
    with transaction.atomic():
        deleted, _ = Like.objects.filter(content=content, mehfil=mehfil).delete()
        if deleted:
            _bump(Content, content.pk, "like_count", -1)
            emit_event(OutboxEventType.UNLIKE, actor=mehfil, content=content)
    content.refresh_from_db(fields=["like_count"])
    return {"liked": False, "removed": bool(deleted), "like_count": content.like_count}


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------
def _clean_text(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValidationError({"text": ["A comment cannot be empty."]})
    if len(cleaned) > COMMENT_TEXT_MAX:
        raise ValidationError({"text": [f"Comments are limited to {COMMENT_TEXT_MAX} characters."]})
    return cleaned


def create_comment(
    *,
    content: Content,
    author: Mehfil,
    text: str,
    parent: Comment | None = None,
) -> Comment:
    _assert_visible(content, author)
    cleaned = _clean_text(text)

    if parent is not None:
        if parent.content_id != content.pk:
            raise ValidationError({"parent_id": ["That comment belongs to another post."]})
        if parent.parent_id is not None:
            raise ValidationError({"parent_id": ["Replies are one level deep only."]})
        if parent.deleted_at is not None:
            raise ValidationError({"parent_id": ["You cannot reply to a deleted comment."]})

    with transaction.atomic():
        comment = Comment.objects.create(
            content=content, author=author, text=cleaned, parent=parent
        )
        _bump(Content, content.pk, "comment_count", 1)
        emit_event(
            OutboxEventType.REPLY if parent else OutboxEventType.COMMENT,
            actor=author,
            content=content,
            comment=comment,
            payload={
                "content_author_id": str(content.mehfil_id),
                "parent_comment_id": str(parent.pk) if parent else None,
            },
        )
    return comment


def edit_comment(*, comment: Comment, author: Mehfil, text: str, now=None) -> Comment:
    if comment.author_id != author.pk:
        raise ValidationError({"detail": ["You can only edit your own comments."]})
    if comment.deleted_at is not None:
        raise ValidationError({"detail": ["This comment was deleted."]})

    moment = now or timezone.now()
    window = timedelta(
        minutes=getattr(
            settings, "ENGAGEMENT_COMMENT_EDIT_WINDOW_MINUTES", COMMENT_EDIT_WINDOW_MINUTES
        )
    )
    if moment - comment.created_at > window:
        raise ValidationError(
            {"detail": [f"Comments can only be edited within {window.seconds // 60} minutes."]}
        )

    comment.text = _clean_text(text)
    comment.edited_at = moment
    comment.save(update_fields=["text", "edited_at"])
    return comment


def delete_comment(*, comment: Comment, actor: Mehfil) -> Comment:
    """Soft delete by the author or the content owner."""
    is_author = comment.author_id == actor.pk
    is_content_owner = comment.content.mehfil_id == actor.pk
    if not (is_author or is_content_owner):
        raise ValidationError({"detail": ["You cannot delete this comment."]})
    if comment.deleted_at is not None:
        return comment

    with transaction.atomic():
        comment.deleted_at = timezone.now()
        comment.text = ""
        comment.pinned = False
        comment.save(update_fields=["deleted_at", "text", "pinned"])
        _bump(Content, comment.content_id, "comment_count", -1)
    return comment


def pin_comment(*, comment: Comment, actor: Mehfil, pinned: bool = True) -> Comment:
    if comment.content.mehfil_id != actor.pk:
        raise ValidationError({"detail": ["Only the content owner can pin comments."]})
    if comment.parent_id is not None:
        raise ValidationError({"detail": ["Only top-level comments can be pinned."]})
    if comment.deleted_at is not None:
        raise ValidationError({"detail": ["This comment was deleted."]})

    with transaction.atomic():
        if pinned:
            Comment.objects.filter(content_id=comment.content_id, pinned=True).exclude(
                pk=comment.pk
            ).update(pinned=False)
        comment.pinned = pinned
        comment.save(update_fields=["pinned"])
    return comment


def like_comment(*, comment: Comment, mehfil: Mehfil) -> dict[str, Any]:
    with transaction.atomic():
        _like, created = _create_once(CommentLike, lookup={"comment": comment, "mehfil": mehfil})
        if created:
            _bump(Comment, comment.pk, "like_count", 1)
    comment.refresh_from_db(fields=["like_count"])
    return {"liked": True, "created": created, "like_count": comment.like_count}


def unlike_comment(*, comment: Comment, mehfil: Mehfil) -> dict[str, Any]:
    with transaction.atomic():
        deleted, _ = CommentLike.objects.filter(comment=comment, mehfil=mehfil).delete()
        if deleted:
            _bump(Comment, comment.pk, "like_count", -1)
    comment.refresh_from_db(fields=["like_count"])
    return {"liked": False, "removed": bool(deleted), "like_count": comment.like_count}


# ---------------------------------------------------------------------------
# Saves and collections
# ---------------------------------------------------------------------------
def default_collection(*, owner: Mehfil) -> Collection:
    collection, _created = Collection.objects.get_or_create(
        owner=owner, name=DEFAULT_COLLECTION_NAME
    )
    return collection


def create_collection(*, owner: Mehfil, name: str) -> Collection:
    cleaned = " ".join((name or "").split())
    if not 1 <= len(cleaned) <= 60:
        raise ValidationError({"name": ["A collection name must be 1-60 characters."]})
    if Collection.objects.filter(owner=owner, name=cleaned).exists():
        raise ValidationError({"name": ["You already have a collection with that name."]})
    return Collection.objects.create(owner=owner, name=cleaned)


def save_content(
    *, content: Content, mehfil: Mehfil, collection: Collection | None = None
) -> dict[str, Any]:
    _assert_visible(content, mehfil)
    target = collection or default_collection(owner=mehfil)
    if target.owner_id != mehfil.pk:
        raise ValidationError({"collection_id": ["That collection is not yours."]})

    with transaction.atomic():
        save_row, created = _create_once(
            Save,
            lookup={"content": content, "mehfil": mehfil},
            defaults={"collection": target},
        )
        if not created and save_row.collection_id != target.pk:
            save_row.collection = target
            save_row.save(update_fields=["collection"])
        if created:
            _bump(Content, content.pk, "save_count", 1)
            emit_event(OutboxEventType.SAVE, actor=mehfil, content=content)
    content.refresh_from_db(fields=["save_count"])
    return {
        "saved": True,
        "created": created,
        "save_count": content.save_count,
        "collection_id": str(target.pk),
    }


def unsave_content(*, content: Content, mehfil: Mehfil) -> dict[str, Any]:
    with transaction.atomic():
        deleted, _ = Save.objects.filter(content=content, mehfil=mehfil).delete()
        if deleted:
            _bump(Content, content.pk, "save_count", -1)
    content.refresh_from_db(fields=["save_count"])
    return {"saved": False, "removed": bool(deleted), "save_count": content.save_count}


# ---------------------------------------------------------------------------
# Reposts
# ---------------------------------------------------------------------------
def repost_content(*, content: Content, mehfil: Mehfil) -> dict[str, Any]:
    _assert_visible(content, mehfil)
    if content.mehfil_id == mehfil.pk:
        raise ValidationError({"detail": ["You cannot repost your own content."]})

    from apps.social.models import Block

    blocked = Block.objects.filter(
        Q(blocker=mehfil, blocked=content.mehfil) | Q(blocker=content.mehfil, blocked=mehfil)
    ).exists()
    if blocked:
        raise ValidationError({"detail": ["This content is blocked."]})

    with transaction.atomic():
        _repost, created = _create_once(Repost, lookup={"content": content, "mehfil": mehfil})
        if created:
            _bump(Content, content.pk, "repost_count", 1)
            emit_event(OutboxEventType.REPOST, actor=mehfil, content=content)
    content.refresh_from_db(fields=["repost_count"])
    return {"reposted": True, "created": created, "repost_count": content.repost_count}


def unrepost_content(*, content: Content, mehfil: Mehfil) -> dict[str, Any]:
    with transaction.atomic():
        deleted, _ = Repost.objects.filter(content=content, mehfil=mehfil).delete()
        if deleted:
            _bump(Content, content.pk, "repost_count", -1)
    content.refresh_from_db(fields=["repost_count"])
    return {"reposted": False, "removed": bool(deleted), "repost_count": content.repost_count}


# ---------------------------------------------------------------------------
# Views (Redis-backed, flushed by Celery)
# ---------------------------------------------------------------------------
def viewer_key(*, mehfil: Mehfil | None, ip: str | None, user_agent: str | None) -> str:
    if mehfil is not None:
        return f"m:{mehfil.pk}"
    fingerprint = hashlib.sha256(f"{ip or ''}|{user_agent or ''}".encode()).hexdigest()[:32]
    return f"a:{fingerprint}"


def record_view(*, content: Content, key: str) -> bool:
    """Count one view per viewer per 24 h. Returns True when it counted."""
    dedupe_seconds = getattr(settings, "ENGAGEMENT_VIEW_DEDUPE_SECONDS", 86400)
    dedupe_key = f"{VIEW_DEDUPE_PREFIX}:{content.pk}:{key}"
    if not cache.add(dedupe_key, "1", timeout=dedupe_seconds):
        return False

    buffer_key = f"{VIEW_BUFFER_PREFIX}:{content.pk}"
    try:
        cache.incr(buffer_key)
    except ValueError:
        cache.set(buffer_key, 1, timeout=dedupe_seconds * 2)
    PendingView.objects.get_or_create(content=content)
    return True


def flush_view_counts() -> int:
    """Move buffered view counts into the database. Returns the rows updated."""
    updated = 0
    for pending in PendingView.objects.select_related("content").iterator():
        buffer_key = f"{VIEW_BUFFER_PREFIX}:{pending.content_id}"
        count = cache.get(buffer_key) or 0
        try:
            count = int(count)
        except (TypeError, ValueError):
            count = 0
        if count > 0:
            Content.objects.filter(pk=pending.content_id).update(view_count=F("view_count") + count)
            updated += 1
        # Deleted after the write: a crash here over-counts views, which is
        # preferable to losing them, and the next flush removes the row.
        cache.delete(buffer_key)
        pending.delete()
    if updated:
        logger.info("engagement.views_flushed", rows=updated)
    return updated
