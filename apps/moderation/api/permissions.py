from __future__ import annotations

from rest_framework.permissions import BasePermission


class IsStaffUser(BasePermission):
    message = "Staff access required."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and user.is_authenticated and user.is_staff)
