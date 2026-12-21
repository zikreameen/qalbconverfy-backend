from __future__ import annotations

from django.urls import path

from apps.integrations.sarvam import api

app_name = "sarvam"

urlpatterns = [
    path("ai/translate", api.TranslateView.as_view(), name="translate"),
    path("ai/speak", api.SpeakView.as_view(), name="speak"),
    path("ai/moderate", api.ModerationHintView.as_view(), name="moderate"),
    path("ai/status", api.AIStatusView.as_view(), name="status"),
]
