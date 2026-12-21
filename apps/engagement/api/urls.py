from __future__ import annotations

from django.urls import path

from apps.engagement.api import views

app_name = "engagement"

urlpatterns = [
    path("content/<uuid:content_id>/like", views.LikeView.as_view(), name="content-like"),
    path("content/<uuid:content_id>/likes", views.LikeListView.as_view(), name="content-likes"),
    path(
        "content/<uuid:content_id>/comments",
        views.CommentCreateView.as_view(),
        name="content-comment-create",
    ),
    path(
        "content/<uuid:content_id>/comments/list",
        views.CommentListView.as_view(),
        name="content-comments",
    ),
    path("content/<uuid:content_id>/save", views.SaveView.as_view(), name="content-save"),
    path("content/<uuid:content_id>/repost", views.RepostView.as_view(), name="content-repost"),
    path("content/<uuid:content_id>/view", views.ViewCountView.as_view(), name="content-view"),
    path("comments/<uuid:comment_id>/edit", views.CommentUpdateView.as_view(), name="comment-edit"),
    path(
        "comments/<uuid:comment_id>/delete",
        views.CommentDeleteView.as_view(),
        name="comment-delete",
    ),
    path(
        "comments/<uuid:comment_id>/pin/<str:action>",
        views.CommentPinView.as_view(),
        name="comment-pin",
    ),
    path("comments/<uuid:comment_id>/like", views.CommentLikeView.as_view(), name="comment-like"),
    path("me/saved", views.MySavedView.as_view(), name="me-saved"),
    path("me/collections", views.CollectionListView.as_view(), name="me-collections"),
]
