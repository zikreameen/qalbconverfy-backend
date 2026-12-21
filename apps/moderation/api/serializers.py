"""Moderation serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.moderation.constants import ActionType, ReportReason, TargetType
from apps.moderation.models import Appeal, ModerationAction, Report


class ReportCreateSerializer(serializers.Serializer):
    target_type = serializers.ChoiceField(choices=TargetType.choices)
    target_id = serializers.UUIDField()
    reason = serializers.ChoiceField(choices=ReportReason.choices)
    details = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class ReportSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    target_id = serializers.CharField(source="target_id_str", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Report
        fields = (
            "id",
            "target_type",
            "target_id",
            "reason",
            "details",
            "status",
            "sla_due_at",
            "is_overdue",
            "resolution_note",
            "created_at",
            "resolved_at",
        )
        read_only_fields = fields


class ModerationActionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationAction
        fields = ("action", "notes", "snapshot", "created_at")
        read_only_fields = fields


class ResolveSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=ActionType.choices)
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True)


class AppealCreateSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000)


class AppealSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)

    class Meta:
        model = Appeal
        fields = ("id", "report_id", "message", "status", "created_at", "decided_at")
        read_only_fields = fields


class AppealDecisionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[("upheld", "Upheld"), ("overturned", "Overturned")])


class GrievanceSerializer(serializers.Serializer):
    officer_name = serializers.CharField()
    officer_email = serializers.EmailField()
    officer_phone = serializers.CharField(allow_blank=True)
    officer_address = serializers.CharField()
    sla_hours = serializers.IntegerField()
    appeal_window_days = serializers.IntegerField()
