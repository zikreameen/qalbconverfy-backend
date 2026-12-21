from __future__ import annotations

from django.urls import path

from apps.media.api import UploadSignView

app_name = "media"

urlpatterns = [path("uploads/sign", UploadSignView.as_view(), name="upload-sign")]
