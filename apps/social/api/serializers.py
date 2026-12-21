"""Social graph serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.mehfils.models import Mehfil
from apps.social.models import Follow


class MehfilSummarySerializer(serializers.ModelSerializer):
    mehfil_id = serializers.CharField(read_only=True)
    avatar_url = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        model = Mehfil
        fields = ("mehfil_id", "handle", "name", "avatar_url", "followers_count")
        read_only_fields = fields


class FollowRequestSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    follower = MehfilSummarySerializer(read_only=True)

    class Meta:
        model = Follow
        fields = ("id", "follower", "state", "created_at")
        read_only_fields = fields


class RelationshipSerializer(serializers.Serializer):
    is_following = serializers.BooleanField()
    is_follow_requested = serializers.BooleanField()
    is_followed_by = serializers.BooleanField()
    is_blocked = serializers.BooleanField()
    is_blocked_by = serializers.BooleanField()
    is_muted = serializers.BooleanField()
    is_close_friend = serializers.BooleanField()


class FollowResultSerializer(serializers.Serializer):
    state = serializers.CharField()
    created = serializers.BooleanField()
    follow_id = serializers.CharField(required=False)
