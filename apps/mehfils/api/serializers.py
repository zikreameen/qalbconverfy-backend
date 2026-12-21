"""Mehfil serializers.

Two shapes exist on purpose:

* ``MehfilOwnerSerializer`` — everything the creator sees about their own
  Mehfil, including the internal UUID and moderation flags.
* ``MehfilPublicSerializer`` — the public allow-list. No email, no date of
  birth, no internal UUID, no role, no moderation state.
"""

from __future__ import annotations

from rest_framework import serializers

from apps.mehfils.models import Mehfil


class MehfilPublicSerializer(serializers.ModelSerializer):
    mehfil_id = serializers.CharField(read_only=True)
    avatar_url = serializers.CharField(read_only=True, allow_null=True)
    banner_url = serializers.CharField(read_only=True, allow_null=True)
    subdomain_url = serializers.SerializerMethodField()
    profile_url = serializers.CharField(read_only=True)

    class Meta:
        model = Mehfil
        fields = (
            "mehfil_id",
            "handle",
            "name",
            "bio",
            "avatar_url",
            "banner_url",
            "links",
            "visibility",
            "followers_count",
            "following_count",
            "is_monetized",
            "subdomain_url",
            "profile_url",
            "created_at",
        )

    def get_subdomain_url(self, obj: Mehfil) -> str | None:
        from apps.mehfils.services import subdomain_eligibility

        return subdomain_eligibility(obj)["subdomain_url"]


class MehfilOwnerSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    mehfil_id = serializers.CharField(read_only=True)
    subdomain_url = serializers.SerializerMethodField()
    subdomain_eligibility = serializers.SerializerMethodField()
    profile_url = serializers.CharField(read_only=True)
    handle_changes_remaining = serializers.SerializerMethodField()

    class Meta:
        model = Mehfil
        fields = (
            "id",
            "mehfil_id",
            "handle",
            "handle_key",
            "name",
            "bio",
            "avatar_url",
            "banner_url",
            "links",
            "status",
            "visibility",
            "followers_count",
            "following_count",
            "is_monetized",
            "subdomain_enabled",
            "subdomain_url",
            "subdomain_eligibility",
            "profile_url",
            "handle_changes_remaining",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_subdomain_url(self, obj: Mehfil) -> str | None:
        from apps.mehfils.services import subdomain_eligibility

        return subdomain_eligibility(obj)["subdomain_url"]

    def get_subdomain_eligibility(self, obj: Mehfil) -> dict:
        from apps.mehfils.services import subdomain_eligibility

        return subdomain_eligibility(obj)

    def get_handle_changes_remaining(self, obj: Mehfil) -> int:
        from django.conf import settings

        from apps.mehfils.services import change_count_in_window

        return max(settings.MEHFIL_HANDLE_CHANGE_LIMIT - change_count_in_window(obj), 0)


class MehfilCreateSerializer(serializers.Serializer):
    handle = serializers.CharField(max_length=30)
    name = serializers.CharField(max_length=60)
    bio = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    avatar_url = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    banner_url = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    links = serializers.ListField(child=serializers.DictField(), required=False, default=list)
    subdomain_enabled = serializers.BooleanField(required=False, default=True)


class MehfilUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=60, required=False)
    visibility = serializers.ChoiceField(
        choices=[("public", "Public"), ("private", "Private")], required=False
    )
    bio = serializers.CharField(max_length=300, required=False, allow_blank=True)
    avatar_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    banner_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    links = serializers.ListField(child=serializers.DictField(), required=False)


class HandleChangeSerializer(serializers.Serializer):
    handle = serializers.CharField(max_length=30)


class SubdomainToggleSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


class HandleAvailabilitySerializer(serializers.Serializer):
    handle = serializers.CharField(read_only=True)
    handle_key = serializers.CharField(read_only=True, allow_null=True)
    available = serializers.BooleanField(read_only=True)
    reason = serializers.CharField(read_only=True, allow_null=True)
    detail = serializers.CharField(read_only=True, allow_blank=True)
