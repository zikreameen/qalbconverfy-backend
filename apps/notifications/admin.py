from __future__ import annotations

from django.contrib import admin

from apps.notifications.models import Notification, NotificationPreference, PushDevice


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("type", "recipient", "actor", "read_at", "created_at")
    list_filter = ("type",)
    search_fields = ("recipient__handle", "actor__handle")
    date_hierarchy = "created_at"
    readonly_fields = [field.name for field in Notification._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ("mehfil", "inapp", "email", "push", "digest", "updated_at")
    search_fields = ("mehfil__handle",)
    readonly_fields = ("updated_at",)


@admin.register(PushDevice)
class PushDeviceAdmin(admin.ModelAdmin):
    list_display = ("mehfil", "platform", "token", "last_seen_at")
    search_fields = ("mehfil__handle",)
    readonly_fields = ("created_at", "last_seen_at")
