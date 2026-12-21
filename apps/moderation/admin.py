"""Staff moderation admin with urgent actions and an audit trail."""

from __future__ import annotations

from django.contrib import admin, messages
from django.utils import timezone

from apps.accounts.admin import AdminAuditMixin
from apps.moderation import services
from apps.moderation.constants import ActionType, ReportStatus
from apps.moderation.models import Appeal, ModerationAction, Report


@admin.register(Report)
class ReportAdmin(AdminAuditMixin, admin.ModelAdmin):
    list_display = ("reason", "target_type", "status", "sla_due_at", "is_overdue", "created_at")
    list_filter = ("status", "reason", "target_type")
    search_fields = ("details", "reporter__handle")
    date_hierarchy = "created_at"
    readonly_fields = (
        "reporter",
        "target_type",
        "content",
        "comment",
        "mehfil",
        "reason",
        "details",
        "sla_due_at",
        "flagged_overdue_at",
        "resolved_at",
        "resolved_by",
        "created_at",
    )
    actions = ("remove_content", "dismiss_reports", "suspend_target_mehfil")

    @admin.display(boolean=True, description="Overdue?")
    def is_overdue(self, obj: Report) -> bool:
        return obj.is_overdue

    def _resolve(self, request, queryset, action: str, note: str) -> None:
        for report in queryset.filter(status=ReportStatus.OPEN):
            services.resolve_report(
                report=report, action=action, notes=note, actor=request.user, request=request
            )
        self.message_user(request, f"{action} applied.", messages.SUCCESS)

    @admin.action(description="Remove the reported content")
    def remove_content(self, request, queryset) -> None:
        self._resolve(request, queryset, ActionType.REMOVE_CONTENT, "Removed from admin")

    @admin.action(description="Dismiss the reports")
    def dismiss_reports(self, request, queryset) -> None:
        self._resolve(request, queryset, ActionType.NONE, "Dismissed from admin")

    @admin.action(description="Suspend the reported Mehfil")
    def suspend_target_mehfil(self, request, queryset) -> None:
        self._resolve(request, queryset, ActionType.SUSPEND_MEHFIL, "Suspended from admin")


@admin.register(ModerationAction)
class ModerationActionAdmin(admin.ModelAdmin):
    list_display = ("action", "report", "actor", "created_at")
    list_filter = ("action",)
    readonly_fields = [field.name for field in ModerationAction._meta.fields]

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(Appeal)
class AppealAdmin(admin.ModelAdmin):
    list_display = ("report", "appellant", "status", "created_at", "decided_at")
    list_filter = ("status",)
    readonly_fields = ("created_at", "decided_at", "decided_by")

    def save_model(self, request, obj, form, change) -> None:
        if obj.status != "pending" and obj.decided_at is None:
            obj.decided_at = timezone.now()
            obj.decided_by = request.user
        super().save_model(request, obj, form, change)
