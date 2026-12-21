"""Upload signing endpoint."""

from __future__ import annotations

from typing import cast

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.errors import service_errors
from apps.media.constants import MediaKind
from apps.media.services import sign_upload


class UploadSignRequestSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=MediaKind.choices)
    mime = serializers.CharField(max_length=100)
    size_bytes = serializers.IntegerField(min_value=1)
    width = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    height = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    duration_ms = serializers.IntegerField(min_value=0, required=False, allow_null=True)


class UploadSignatureSerializer(serializers.Serializer):
    asset_id = serializers.CharField()
    provider = serializers.CharField()
    upload_url = serializers.CharField()
    method = serializers.CharField()
    # "fields" shadows Serializer.fields, which is what the client expects here.
    fields = serializers.DictField()  # type: ignore[assignment]
    asset_key = serializers.CharField()
    expires_at = serializers.CharField()


class UploadSignView(APIView):
    """POST /api/v1/uploads/sign — parameters for a direct-to-cloud upload."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=UploadSignRequestSerializer,
        responses={201: UploadSignatureSerializer, 400: OpenApiTypes.OBJECT},
        description=(
            "Validate an intended upload and return provider parameters. The API "
            "secret never leaves the server: Cloudinary gets a signature, S3 an "
            "expiring presigned PUT URL."
        ),
    )
    @service_errors
    def post(self, request: Request) -> Response:
        serializer = UploadSignRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        owner = cast(User, request.user)
        asset, signature = sign_upload(owner=owner, **serializer.validated_data)
        return Response({"asset_id": str(asset.id), **signature}, status=status.HTTP_201_CREATED)
