from __future__ import annotations

from django.urls import path

from apps.notifications.api import views

app_name = "notifications"

urlpatterns = [
    path("me/notifications", views.NotificationListView.as_view(), name="list"),
    path(
        "me/notifications/unread-count",
        views.UnreadCountView.as_view(),
        name="unread-count",
    ),
    path(
        "me/notifications/read-all",
        views.NotificationReadAllView.as_view(),
        name="read-all",
    ),
    path(
        "me/notifications/<uuid:notification_id>/read",
        views.NotificationReadView.as_view(),
        name="read",
    ),
    path(
        "me/notification-preferences",
        views.PreferenceView.as_view(),
        name="preferences",
    ),
    path("me/push-devices", views.DeviceRegisterView.as_view(), name="devices"),
    path(
        "me/push-devices/<str:token>",
        views.DeviceDeleteView.as_view(),
        name="device-delete",
    ),
]
