from __future__ import annotations

from django.contrib import admin

from apps.accounts.admin import AdminAuditMixin
from apps.content import services
from apps.content.models import (
    Content,
    ContentHashtag,
    ContentMedia,
    ContentMention,
    Hashtag,
    Playlist,
    PlaylistItem,
)


class ContentMediaInline(admin.TabularInline):
    model = ContentMedia
    extra = 0
    readonly_fields = (
        "position",
        "type",
        "provider_key",
        "mime",
        "size_bytes",
        "duration_ms",
        "processing_state",
    )
    can_delete = False


@admin.register(Content)
class ContentAdmin(AdminAuditMixin, admin.ModelAdmin):
    list_display = ("id", "mehfil", "kind", "status", "visibility", "published_at", "created_at")
    list_filter = ("kind", "status", "visibility", "language")
    search_fields = ("id", "caption", "mehfil__handle")
    date_hierarchy = "created_at"
    inlines = [ContentMediaInline]
    readonly_fields = (
        "id",
        "mehfil",
        "kind",
        "caption",
        "title",
        "description",
        "published_at",
        "expires_at",
        "like_count",
        "comment_count",
        "save_count",
        "repost_count",
        "view_count",
        "created_at",
        "updated_at",
    )
    actions = ("publish_selected", "soft_delete_selected")

    @admin.action(description="Publish selected content")
    def publish_selected(self, request, queryset):
        for content in queryset:
            services.publish_content(content=content)
            self._audit(request, content, action="publish")
        self.message_user(request, f"{queryset.count()} item(s) published.")

    @admin.action(description="Soft-delete selected content")
    def soft_delete_selected(self, request, queryset):
        for content in queryset:
            services.soft_delete_content(content=content)
            self._audit(request, content, action="soft_delete")
        self.message_user(request, f"{queryset.count()} item(s) removed from feeds.")


@admin.register(Hashtag)
class HashtagAdmin(admin.ModelAdmin):
    list_display = ("key", "display", "created_at")
    search_fields = ("key", "display")
    readonly_fields = ("key", "display", "created_at")


@admin.register(ContentHashtag)
class ContentHashtagAdmin(admin.ModelAdmin):
    list_display = ("content", "hashtag", "position")
    readonly_fields = ("content", "hashtag", "position")


@admin.register(ContentMention)
class ContentMentionAdmin(admin.ModelAdmin):
    list_display = ("content", "mehfil", "position", "created_at")
    readonly_fields = ("content", "mehfil", "position", "created_at")


@admin.register(Playlist)
class PlaylistAdmin(admin.ModelAdmin):
    list_display = ("title", "mehfil", "visibility", "created_at")
    search_fields = ("title", "mehfil__handle")


@admin.register(PlaylistItem)
class PlaylistItemAdmin(admin.ModelAdmin):
    list_display = ("playlist", "content", "position", "added_at")
    readonly_fields = ("playlist", "content", "position", "added_at")
