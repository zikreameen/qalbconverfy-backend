from __future__ import annotations

from django.contrib import admin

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


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Like)
class LikeAdmin(ReadOnlyAdmin):
    list_display = ("mehfil", "content", "created_at")
    search_fields = ("mehfil__handle",)
    date_hierarchy = "created_at"


@admin.register(Comment)
class CommentAdmin(ReadOnlyAdmin):
    list_display = ("author", "content", "text", "pinned", "like_count", "deleted_at", "created_at")
    list_filter = ("pinned",)
    search_fields = ("author__handle", "text")
    date_hierarchy = "created_at"
    readonly_fields = [field.name for field in Comment._meta.fields]


@admin.register(CommentLike)
class CommentLikeAdmin(ReadOnlyAdmin):
    list_display = ("mehfil", "comment", "created_at")


@admin.register(Collection)
class CollectionAdmin(ReadOnlyAdmin):
    list_display = ("name", "owner", "created_at")
    search_fields = ("name", "owner__handle")


@admin.register(Save)
class SaveAdmin(ReadOnlyAdmin):
    list_display = ("mehfil", "content", "collection", "created_at")
    search_fields = ("mehfil__handle",)


@admin.register(Repost)
class RepostAdmin(ReadOnlyAdmin):
    list_display = ("mehfil", "content", "created_at")
    search_fields = ("mehfil__handle",)


@admin.register(OutboxEvent)
class OutboxEventAdmin(ReadOnlyAdmin):
    list_display = ("type", "actor", "content", "comment", "processed_at", "created_at")
    list_filter = ("type", "processed_at")
    date_hierarchy = "created_at"


@admin.register(PendingView)
class PendingViewAdmin(ReadOnlyAdmin):
    list_display = ("content", "created_at")
