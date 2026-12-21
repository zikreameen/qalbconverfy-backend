"""URL configuration for QalbConverfy."""

from __future__ import annotations

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.common.cron import run_periodic
from apps.common.health import healthz, readyz
from apps.common.views import csrf_bootstrap, service_root

admin.site.site_header = "QalbConverfy administration"
admin.site.site_title = "QalbConverfy"
admin.site.index_title = "Operations"

urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("readyz", readyz, name="readyz"),
    path("admin/", admin.site.urls),
    # allauth headless API (browser client): /_allauth/browser/v1/...
    path("_allauth/", include("allauth.headless.urls")),
    # allauth's "unknown account" and "already registered" emails build a
    # signup link with reverse("account_signup"). The API is headless-only, so
    # that name points at the web app's signup screen.
    path(
        "signup",
        RedirectView.as_view(url=f"{settings.PUBLIC_BASE_URL}/signup", permanent=False),
        name="account_signup",
    ),
    path("api/v1/", include("apps.accounts.api.urls")),
    path("api/v1/", include("apps.mehfils.api.urls")),
    path("api/v1/", include("apps.media.urls")),
    path("api/v1/", include("apps.content.api.urls")),
    path("api/v1/", include("apps.social.api.urls")),
    path("api/v1/", include("apps.engagement.api.urls")),
    path("api/v1/", include("apps.discovery.api.urls")),
    path("api/v1/", include("apps.notifications.api.urls")),
    path("api/v1/", include("apps.moderation.api.urls")),
    path("api/v1/", include("apps.integrations.sarvam.urls")),
    # Free-tier scheduler hook (token protected; 404 when unset).
    path("internal/cron", run_periodic, name="internal-cron"),
    # CSRF cookie bootstrap for the same-origin frontend, and a probe route.
    path("api/v1/csrf", csrf_bootstrap, name="csrf-bootstrap"),
    path("", service_root, name="service-root"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
]
