from __future__ import annotations

from django.contrib import admin

from apps.social.models import Block, CloseFriend, Follow, Mute


@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "followee", "state", "created_at", "accepted_at")
    list_filter = ("state",)
    search_fields = ("follower__handle", "followee__handle")
    date_hierarchy = "created_at"
    readonly_fields = ("follower", "followee", "state", "created_at", "accepted_at")

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(Block)
class BlockAdmin(admin.ModelAdmin):
    list_display = ("blocker", "blocked", "created_at")
    search_fields = ("blocker__handle", "blocked__handle")
    readonly_fields = ("blocker", "blocked", "created_at")

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(Mute)
class MuteAdmin(admin.ModelAdmin):
    list_display = ("muter", "muted", "created_at")
    readonly_fields = ("muter", "muted", "created_at")

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(CloseFriend)
class CloseFriendAdmin(admin.ModelAdmin):
    list_display = ("owner", "friend", "created_at")
    search_fields = ("owner__handle", "friend__handle")
    readonly_fields = ("owner", "friend", "created_at")

    def has_add_permission(self, request) -> bool:
        return False
