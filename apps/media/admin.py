from __future__ import annotations

from django.contrib import admin

from apps.media.models import MediaAsset


@admin.register(MediaAsset)
class MediaAssetAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "kind", "mime", "size_bytes", "status", "created_at")
    list_filter = ("kind", "status", "provider")
    search_fields = ("owner__email", "asset_key")
    date_hierarchy = "created_at"
    readonly_fields = [field.name for field in MediaAsset._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
