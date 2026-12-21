"""Notification serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.notifications.models import Notification, NotificationPreference, PushDevice
from apps.social.api.serializers import MehfilSummarySerializer


class NotificationSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    actor = serializers.SerializerMethodField()
    content_id = serializers.CharField(read_only=True, allow_null=True)
    comment_id = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        model = Notification
        fields = (
            "id",
            "type",
            "actor",
            "content_id",
            "comment_id",
            "payload",
            "read_at",
            "created_at",
        )

    def get_actor(self, obj: Notification) -> dict | None:
        if obj.actor is None:
            return None
        return MehfilSummarySerializer(obj.actor).data


class PreferenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationPreference
        fields = (
            "inapp",
            "email",
            "push",
            "quiet_hours_start",
            "quiet_hours_end",
            "digest",
            "updated_at",
        )
        read_only_fields = ("updated_at",)


class PreferenceUpdateSerializer(serializers.Serializer):
    inapp = serializers.BooleanField(required=False)
    email = serializers.BooleanField(required=False)
    push = serializers.BooleanField(required=False)
    quiet_hours_start = serializers.TimeField(required=False, allow_null=True)
    quiet_hours_end = serializers.TimeField(required=False, allow_null=True)
    digest = serializers.ChoiceField(
        choices=[("immediate", "Immediate"), ("daily", "Daily"), ("weekly", "Weekly")],
        required=False,
    )


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = PushDevice
        fields = ("token", "platform", "last_seen_at")
        read_only_fields = ("last_seen_at",)


class DeviceRegisterSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=255)
    platform = serializers.ChoiceField(
        choices=[("android", "Android"), ("ios", "iOS"), ("web", "Web")]
    )
