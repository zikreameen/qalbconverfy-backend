"""Engagement serializers."""

from __future__ import annotations

from rest_framework import serializers

from apps.content.api.serializers import ContentPublicSerializer, MehfilRefSerializer
from apps.engagement.models import Collection, Comment


class CommentSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    author = serializers.SerializerMethodField()
    parent_id = serializers.CharField(read_only=True, allow_null=True)
    is_liked = serializers.SerializerMethodField()
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = (
            "id",
            "author",
            "text",
            "parent_id",
            "pinned",
            "like_count",
            "edited_at",
            "created_at",
            "is_liked",
            "replies",
        )

    def get_author(self, obj: Comment) -> dict:
        return MehfilRefSerializer(
            {
                "mehfil_id": obj.author.mehfil_id,
                "handle": obj.author.handle,
                "name": obj.author.name,
            }
        ).data

    def get_is_liked(self, obj: Comment) -> bool:
        return obj.pk in self.context.get("liked_comment_ids", set())

    def get_replies(self, obj: Comment) -> list:
        if obj.parent_id is not None:
            return []
        replies = [reply for reply in obj.replies.all() if reply.deleted_at is None]
        return list(CommentSerializer(replies, many=True, context=self.context).data)


class CommentCreateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2200)
    parent_id = serializers.UUIDField(required=False, allow_null=True)


class CommentUpdateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2200)


class CollectionSerializer(serializers.ModelSerializer):
    id = serializers.CharField(read_only=True)
    save_total = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Collection
        fields = ("id", "name", "save_total", "created_at")
        read_only_fields = ("id", "save_total", "created_at")


class CollectionCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=60)


class SavedItemSerializer(serializers.Serializer):
    saved_at = serializers.DateTimeField()
    collection = serializers.CharField()
    content = ContentPublicSerializer()


class LikeStateSerializer(serializers.Serializer):
    liked = serializers.BooleanField()
    like_count = serializers.IntegerField()


class SaveStateSerializer(serializers.Serializer):
    saved = serializers.BooleanField()
    save_count = serializers.IntegerField()
    collection_id = serializers.CharField(required=False)


class RepostStateSerializer(serializers.Serializer):
    reposted = serializers.BooleanField()
    repost_count = serializers.IntegerField()


class ViewStateSerializer(serializers.Serializer):
    counted = serializers.BooleanField()
    view_count = serializers.IntegerField()


class SaveRequestSerializer(serializers.Serializer):
    collection_id = serializers.UUIDField(required=False, allow_null=True)
