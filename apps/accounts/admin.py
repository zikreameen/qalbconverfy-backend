"""Staff-only Django admin with an audit trail.

Every add/change/delete performed by staff writes a ``SecurityEvent`` of type
``admin_action`` in addition to Django's own ``LogEntry``. Users are created by
the public signup flow, never from the admin.
"""

from __future__ import annotations

from django.contrib import admin
from django.contrib.admin.models import LogEntry

from apps.accounts import services
from apps.accounts.constants import SecurityEventType, UserStatus
from apps.accounts.models import ConsentRecord, DataExport, LoginSession, SecurityEvent, User


class AdminAuditMixin(admin.ModelAdmin):
    """Writes an ``admin_action`` security event for every staff mutation."""

    def _audit(self, request, obj, *, action: str) -> None:
        services.record_security_event(
            event_type=SecurityEventType.ADMIN_ACTION,
            user=obj if isinstance(obj, User) else None,
            request=request,
            metadata={
                "actor_id": str(getattr(request.user, "pk", "")),
                "model": obj._meta.label,
                "object_id": str(getattr(obj, "pk", "")),
                "action": action,
            },
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        self._audit(request, obj, action="change" if change else "add")

    def delete_model(self, request, obj):
        self._audit(request, obj, action="delete")
        super().delete_model(request, obj)


@admin.register(User)
class UserAdmin(AdminAuditMixin, admin.ModelAdmin):
    list_display = ("email", "display_name", "status", "role", "is_minor", "created_at")
    list_filter = ("status", "role", "locale", "is_staff")
    search_fields = ("email", "display_name")
    ordering = ("-created_at",)
    date_hierarchy = "created_at"
    readonly_fields = (
        "id",
        "email",
        "created_at",
        "updated_at",
        "last_login",
        "anonymized_at",
        "deletion_requested_at",
        "password",
    )
    fieldsets = (
        (None, {"fields": ("id", "email", "display_name", "date_of_birth", "locale")}),
        ("Lifecycle", {"fields": ("status", "role", "deletion_requested_at", "anonymized_at")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Safety", {"fields": ("parental_consent_at",)}),
        ("Audit", {"fields": ("created_at", "updated_at", "last_login", "password")}),
    )
    actions = ("suspend_accounts", "activate_accounts")

    def has_add_permission(self, request) -> bool:
        return False

    def is_minor(self, obj: User) -> bool:
        return obj.is_minor

    is_minor.boolean = True  # type: ignore[attr-defined]
    is_minor.short_description = "Minor"  # type: ignore[attr-defined]

    @admin.action(description="Suspend selected accounts")
    def suspend_accounts(self, request, queryset):
        for user in queryset:
            user.status = UserStatus.SUSPENDED
            user.save(update_fields=["status", "updated_at"])
            services.revoke_all_sessions(user=user, request=request)
            self._audit(request, user, action="suspend")
        self.message_user(request, f"{queryset.count()} account(s) suspended.")

    @admin.action(description="Activate selected accounts")
    def activate_accounts(self, request, queryset):
        for user in queryset:
            user.status = UserStatus.ACTIVE
            user.save(update_fields=["status", "updated_at"])
            self._audit(request, user, action="activate")
        self.message_user(request, f"{queryset.count()} account(s) activated.")


@admin.register(LoginSession)
class LoginSessionAdmin(admin.ModelAdmin):
    list_display = ("user", "device_name", "ip_address", "created_at", "last_seen", "revoked_at")
    list_filter = ("revoked_at",)
    search_fields = ("user__email", "device_name", "ip_address")
    readonly_fields = (
        "id",
        "user",
        "session_key",
        "device_name",
        "ip_address",
        "user_agent",
        "created_at",
        "last_seen",
        "revoked_at",
    )

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(SecurityEvent)
class SecurityEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "type", "user", "ip_address")
    list_filter = ("type", "created_at")
    search_fields = ("user__email", "ip_address")
    date_hierarchy = "created_at"
    readonly_fields = ("user", "type", "ip_address", "user_agent", "metadata", "created_at")

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "kind", "version", "accepted_at", "ip_address")
    list_filter = ("kind", "version")
    search_fields = ("user__email",)
    readonly_fields = ("user", "kind", "version", "accepted_at", "ip_address")

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(DataExport)
class DataExportAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "created_at", "completed_at", "expires_at")
    list_filter = ("status",)
    search_fields = ("user__email",)
    readonly_fields = (
        "id",
        "user",
        "status",
        "file_name",
        "error",
        "created_at",
        "completed_at",
        "expires_at",
    )

    def has_add_permission(self, request) -> bool:
        return False


@admin.register(LogEntry)
class LogEntryAdmin(admin.ModelAdmin):
    """Django's own admin action log, read-only."""

    list_display = ("action_time", "user", "content_type", "object_repr", "action_flag")
    list_filter = ("action_flag", "content_type")
    search_fields = ("object_repr", "change_message")
    date_hierarchy = "action_time"
    readonly_fields = [field.name for field in LogEntry._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context["title"] = "Admin audit log"
        return super().changelist_view(request, extra_context=extra_context)


admin.site.site_header = "QalbConverfy administration"
admin.site.site_title = "QalbConverfy"
admin.site.index_title = "Operations"
