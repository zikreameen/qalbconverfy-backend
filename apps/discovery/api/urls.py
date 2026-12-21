from __future__ import annotations

from django.urls import path

from apps.discovery.api import views

app_name = "discovery"

urlpatterns = [
    path("feed/following", views.FollowingFeedView.as_view(), name="feed-following"),
    path("feed/explore", views.ExploreView.as_view(), name="feed-explore"),
    path("hashtags/<str:key>/content", views.HashtagContentView.as_view(), name="hashtag-content"),
    path("search", views.SearchView.as_view(), name="search"),
]
