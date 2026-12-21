from __future__ import annotations

from django.apps import AppConfig


class SocialConfig(AppConfig):
    name = "apps.social"
    label = "social"
    verbose_name = "Social graph"
    default_auto_field = "django.db.models.BigAutoField"
