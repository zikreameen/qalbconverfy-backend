from __future__ import annotations

from django.urls import path

from apps.social.api import views

app_name = "social"

urlpatterns = [
    path("me/follow-requests", views.FollowRequestListView.as_view(), name="follow-requests"),
    path(
        "me/follow-requests/<uuid:follow_id>/<str:action>",
        views.FollowRequestDecisionView.as_view(),
        name="follow-request-decision",
    ),
    path("me/close-friends", views.CloseFriendListView.as_view(), name="close-friends"),
    path("mehfils/<str:mehfil_id>/follow", views.FollowView.as_view(), name="follow"),
    path("mehfils/<str:mehfil_id>/followers", views.FollowersListView.as_view(), name="followers"),
    path("mehfils/<str:mehfil_id>/following", views.FollowingListView.as_view(), name="following"),
    path(
        "mehfils/<str:mehfil_id>/relationship",
        views.RelationshipView.as_view(),
        name="relationship",
    ),
    path("mehfils/<str:mehfil_id>/block", views.BlockView.as_view(), name="block"),
    path("mehfils/<str:mehfil_id>/mute", views.MuteView.as_view(), name="mute"),
    path(
        "mehfils/<str:mehfil_id>/close-friend",
        views.CloseFriendView.as_view(),
        name="close-friend",
    ),
]
