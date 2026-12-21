"""Staff admin for Mehfils. Monetization is set here and only here."""

from __future__ import annotations

from django.contrib import admin
from django.utils.html import format_html

from apps.accounts.admin import AdminAuditMixin
from apps.mehfils import services
from apps.mehfils.constants import MehfilStatus
from apps.mehfils.models import Mehfil, MehfilHandleHistory


@admin.register(Mehfil)
class MehfilAdmin(AdminAuditMixin, admin.ModelAdmin):
    list_display = (
        "handle",
        "name",
        "mehfil_id",
        "owner",
        "status",
        "is_monetized",
        "subdomain_enabled",
        "created_at",
    )
    list_filter = ("status", "is_monetized", "subdomain_enabled")
    search_fields = ("handle", "handle_key", "name", "mehfil_id", "owner__email")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    readonly_fields = ("id", "mehfil_id", "handle_key", "created_at", "updated_at", "profile_link")
    fieldsets = (
        (None, {"fields": ("id", "mehfil_id", "owner", "handle", "handle_key", "name", "bio")}),
        ("Media and links", {"fields": ("avatar_url", "banner_url", "links")}),
        ("State", {"fields": ("status", "is_monetized", "subdomain_enabled")}),
        ("Audit", {"fields": ("created_at", "updated_at", "profile_link")}),
    )
    actions = (
        "grant_monetization",
        "revoke_monetization",
        "suspend_mehfils",
        "activate_mehfils",
        "soft_delete_mehfils",
    )

    def profile_link(self, obj: Mehfil) -> str:
        if not obj.mehfil_id:
            return "-"
        return format_html('<a href="{}" rel="noopener">{}</a>', obj.profile_url, obj.profile_url)

    profile_link.short_description = "Canonical URL"  # type: ignore[attr-defined]

    def _apply(
        self, request, queryset, *, monetized: bool | None = None, status: str | None = None
    ):
        for mehfil in queryset:
            if monetized is not None:
                services.set_monetization(mehfil=mehfil, is_monetized=monetized, request=request)
                self._audit(request, mehfil, action="monetize" if monetized else "unmonetize")
            if status is not None:
                services.set_status(mehfil=mehfil, status=status, request=request)
                self._audit(request, mehfil, action=f"status:{status}")
        self.message_user(request, f"{queryset.count()} Mehfil(s) updated.")

    @admin.action(description="Grant monetization (enables subdomain eligibility)")
    def grant_monetization(self, request, queryset):
        self._apply(request, queryset, monetized=True)

    @admin.action(description="Revoke monetization")
    def revoke_monetization(self, request, queryset):
        self._apply(request, queryset, monetized=False)

    @admin.action(description="Suspend Mehfils")
    def suspend_mehfils(self, request, queryset):
        self._apply(request, queryset, status=MehfilStatus.SUSPENDED)

    @admin.action(description="Activate Mehfils")
    def activate_mehfils(self, request, queryset):
        self._apply(request, queryset, status=MehfilStatus.ACTIVE)

    @admin.action(description="Soft-delete and anonymise Mehfils")
    def soft_delete_mehfils(self, request, queryset):
        for mehfil in queryset:
            services.soft_delete_mehfil(mehfil=mehfil, request=request)
            self._audit(request, mehfil, action="soft_delete")
        self.message_user(request, f"{queryset.count()} Mehfil(s) anonymised.")


@admin.register(MehfilHandleHistory)
class MehfilHandleHistoryAdmin(admin.ModelAdmin):
    list_display = ("handle", "mehfil", "changed_at", "reserved_until")
    search_fields = ("handle", "handle_key", "mehfil__handle")
    date_hierarchy = "changed_at"
    readonly_fields = ("mehfil", "handle", "handle_key", "changed_at", "reserved_until")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
