from __future__ import annotations

from django.urls import path

from apps.accounts.api import registration, views

app_name = "accounts"

urlpatterns = [
    # Registration (our endpoints; allauth headless cannot carry age/consent)
    path("accounts/signup", registration.SignupView.as_view(), name="accounts-signup"),
    path(
        "accounts/verify-email",
        registration.VerifyEmailView.as_view(),
        name="accounts-verify-email",
    ),
    path(
        "accounts/verify-email/resend",
        registration.ResendVerificationView.as_view(),
        name="accounts-verify-email-resend",
    ),
    path(
        "accounts/onboarding",
        registration.OnboardingView.as_view(),
        name="accounts-onboarding",
    ),
    path("me", views.MeView.as_view(), name="me"),
    path("me/deactivate", views.DeactivateView.as_view(), name="me-deactivate"),
    path("me/delete-request", views.DeleteRequestView.as_view(), name="me-delete-request"),
    path("me/delete-cancel", views.DeleteCancelView.as_view(), name="me-delete-cancel"),
    path("me/export", views.ExportCreateView.as_view(), name="me-export-create"),
    path("me/export/<uuid:export_id>", views.ExportDetailView.as_view(), name="me-export-detail"),
    path(
        "me/export/<uuid:export_id>/download",
        views.ExportDownloadView.as_view(),
        name="me-export-download",
    ),
    path("me/sessions", views.SessionListView.as_view(), name="me-sessions"),
    path(
        "me/sessions/revoke-others",
        views.SessionRevokeOthersView.as_view(),
        name="me-sessions-revoke-others",
    ),
    path(
        "me/sessions/<uuid:session_id>",
        views.SessionRevokeView.as_view(),
        name="me-session-detail",
    ),
    path(
        "me/security-events",
        views.SecurityEventListView.as_view(),
        name="me-security-events",
    ),
]
