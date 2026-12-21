"""Content serializers: a public allow-list plus an owner view."""

from __future__ import annotations

from rest_framework import serializers

from apps.content.constants import (
    ContentKind,
    ContentLanguage,
    MediaType,
    Visibility,
)
from apps.content.models import Content, ContentMedia
from apps.media.services import public_url


class ContentMediaSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    type = serializers.CharField(read_only=True)

    class Meta:
        model = ContentMedia
        fields = (
            "position",
            "type",
            "url",
            "mime",
            "width",
            "height",
            "duration_ms",
            "processing_state",
            "thumbnail_url",
        )

    def get_url(self, obj: ContentMedia) -> str:
        return public_url(obj)

    def get_thumbnail_url(self, obj: ContentMedia) -> str | None:
        if not obj.thumbnail_key:
            return None
        return f"{self.get_url(obj)}#thumbnail={obj.thumbnail_key}"


class MehfilRefSerializer(serializers.Serializer):
    mehfil_id = serializers.CharField()
    handle = serializers.CharField()
    name = serializers.CharField()


class ContentPublicSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    mehfil = serializers.SerializerMethodField()
    media = ContentMediaSerializer(many=True, read_only=True)
    hashtags = serializers.SerializerMethodField()
    mentions = serializers.SerializerMethodField()

    class Meta:
        model = Content
        fields = (
            "id",
            "mehfil",
            "kind",
            "caption",
            "language",
            "alt_text",
            "location",
            "title",
            "description",
            "chapters",
            "poll",
            "media",
            "hashtags",
            "mentions",
            "like_count",
            "comment_count",
            "save_count",
            "repost_count",
            "view_count",
            "published_at",
            "expires_at",
            "created_at",
        )

    def get_mehfil(self, obj: Content) -> dict:
        return MehfilRefSerializer(
            {
                "mehfil_id": obj.mehfil.mehfil_id,
                "handle": obj.mehfil.handle,
                "name": obj.mehfil.name,
            }
        ).data

    def get_hashtags(self, obj: Content) -> list[str]:
        return [link.hashtag.display for link in obj.hashtags.all()]

    def get_mentions(self, obj: Content) -> list[str]:
        return [mention.mehfil.handle for mention in obj.mentions.all()]


class ContentOwnerSerializer(ContentPublicSerializer):
    """Owner view: the public payload plus lifecycle and moderation fields."""

    class Meta:
        model = Content
        fields = (
            "id",
            "mehfil",
            "kind",
            "caption",
            "language",
            "alt_text",
            "location",
            "title",
            "description",
            "chapters",
            "poll",
            "media",
            "hashtags",
            "mentions",
            "like_count",
            "comment_count",
            "save_count",
            "repost_count",
            "view_count",
            "published_at",
            "expires_at",
            "created_at",
            "status",
            "visibility",
            "scheduled_at",
            "updated_at",
            "deleted_at",
        )


class ContentCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=ContentKind.choices)
    visibility = serializers.ChoiceField(
        choices=Visibility.choices, required=False, default=Visibility.PUBLIC
    )
    caption = serializers.CharField(required=False, allow_blank=True, default="")
    language = serializers.ChoiceField(
        choices=ContentLanguage.choices, required=False, default=ContentLanguage.EN
    )
    alt_text = serializers.CharField(required=False, allow_blank=True, default="")
    location = serializers.CharField(required=False, allow_blank=True, default="")
    title = serializers.CharField(required=False, allow_blank=True, default="")
    description = serializers.CharField(required=False, allow_blank=True, default="")
    chapters = serializers.ListField(child=serializers.DictField(), required=False, default=list)
    poll = serializers.DictField(required=False, default=dict)
    media = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    scheduled_at = serializers.DateTimeField(required=False, allow_null=True, default=None)


class ContentUpdateSerializer(serializers.Serializer):
    caption = serializers.CharField(required=False, allow_blank=True)
    visibility = serializers.ChoiceField(choices=Visibility.choices, required=False)
    alt_text = serializers.CharField(required=False, allow_blank=True)
    location = serializers.CharField(required=False, allow_blank=True)
    title = serializers.CharField(required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)


class PlaylistSerializer(serializers.Serializer):
    id = serializers.CharField(read_only=True)
    title = serializers.CharField(max_length=100)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    visibility = serializers.ChoiceField(
        choices=Visibility.choices, required=False, default=Visibility.PUBLIC
    )
    content_id = serializers.UUIDField(required=False)


__all__ = ["MediaType"]
