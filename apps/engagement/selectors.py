"""Read-side engagement queries, shaped to avoid N+1."""

from __future__ import annotations

from django.db.models import Count, QuerySet

from apps.content.models import Content
from apps.engagement.models import Collection, Comment, CommentLike, Like, Repost, Save
from apps.mehfils.models import Mehfil


def comments_for(content: Content) -> QuerySet[Comment]:
    """Top-level comments with their replies preloaded (deleted rows hidden)."""
    return (
        Comment.objects.filter(content=content, parent__isnull=True, deleted_at__isnull=True)
        .select_related("author")
        .prefetch_related("replies__author")
        .order_by("-pinned", "created_at")
    )


def comment_for(content: Content, comment_id) -> Comment | None:
    return (
        Comment.objects.select_related("author", "content")
        .filter(id=comment_id, content=content, deleted_at__isnull=True)
        .first()
    )


def any_comment(comment_id) -> Comment | None:
    return (
        Comment.objects.select_related("author", "content", "content__mehfil")
        .filter(id=comment_id)
        .first()
    )


def liked_content_ids(mehfil: Mehfil | None, content_ids: list) -> set:
    if mehfil is None or not content_ids:
        return set()
    return set(
        Like.objects.filter(mehfil=mehfil, content_id__in=content_ids).values_list(
            "content_id", flat=True
        )
    )


def saved_content_ids(mehfil: Mehfil | None, content_ids: list) -> set:
    if mehfil is None or not content_ids:
        return set()
    return set(
        Save.objects.filter(mehfil=mehfil, content_id__in=content_ids).values_list(
            "content_id", flat=True
        )
    )


def reposted_content_ids(mehfil: Mehfil | None, content_ids: list) -> set:
    if mehfil is None or not content_ids:
        return set()
    return set(
        Repost.objects.filter(mehfil=mehfil, content_id__in=content_ids).values_list(
            "content_id", flat=True
        )
    )


def liked_comment_ids(mehfil: Mehfil | None, comment_ids: list) -> set:
    if mehfil is None or not comment_ids:
        return set()
    return set(
        CommentLike.objects.filter(mehfil=mehfil, comment_id__in=comment_ids).values_list(
            "comment_id", flat=True
        )
    )


def saved_for(mehfil: Mehfil) -> QuerySet[Save]:
    return Save.objects.filter(mehfil=mehfil).select_related("collection").order_by("-created_at")


def collections_for(mehfil: Mehfil) -> QuerySet[Collection]:
    return Collection.objects.filter(owner=mehfil).annotate(save_total=Count("saves"))


def likes_for(content: Content) -> QuerySet[Like]:
    return Like.objects.filter(content=content).select_related("mehfil").order_by("-created_at")


def reposts_for(mehfil: Mehfil) -> QuerySet[Repost]:
    return Repost.objects.filter(mehfil=mehfil).select_related("content").order_by("-created_at")
