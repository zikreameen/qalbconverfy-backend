from __future__ import annotations

from django.urls import path

from apps.content.api import views

app_name = "content"

urlpatterns = [
    path("content", views.ContentCreateView.as_view(), name="content-create"),
    path("content/drafts", views.MyDraftsView.as_view(), name="content-drafts"),
    path("content/<uuid:content_id>", views.ContentDetailView.as_view(), name="content-detail"),
    path(
        "content/<uuid:content_id>/publish",
        views.ContentPublishView.as_view(),
        name="content-publish",
    ),
    path(
        "content/<uuid:content_id>/edit", views.ContentUpdateView.as_view(), name="content-update"
    ),
    path(
        "content/<uuid:content_id>/delete", views.ContentDeleteView.as_view(), name="content-delete"
    ),
    path(
        "mehfils/<str:mehfil_id>/content",
        views.MehfilContentListView.as_view(),
        name="mehfil-content",
    ),
]
