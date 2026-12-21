from __future__ import annotations

from django.urls import path

from apps.mehfils.api import views

app_name = "mehfils"

urlpatterns = [
    path("mehfils", views.MehfilCreateView.as_view(), name="mehfil-create"),
    path("mehfils/me", views.MyMehfilView.as_view(), name="mehfil-me"),
    path("mehfils/me/handle", views.HandleChangeView.as_view(), name="mehfil-handle"),
    path("mehfils/me/subdomain", views.SubdomainToggleView.as_view(), name="mehfil-subdomain"),
    path(
        "mehfils/handle-availability",
        views.HandleAvailabilityView.as_view(),
        name="mehfil-handle-availability",
    ),
    path(
        "mehfils/by-handle/<str:handle>",
        views.PublicByHandleView.as_view(),
        name="mehfil-by-handle",
    ),
    # Keep the 15-digit lookup last so the named routes above win.
    path("mehfils/<str:mehfil_id>", views.PublicByMehfilIdView.as_view(), name="mehfil-detail"),
]
