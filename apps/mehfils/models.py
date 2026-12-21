"""Mehfil data model.

A Mehfil is the public creator profile. One per account for now, but nothing in
the schema assumes it: every relationship hangs off ``Mehfil`` and the
uniqueness rule lives in the service layer, so lifting the "one per account"
limit later is a service change, not a migration.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.mehfils.constants import MehfilStatus, MehfilVisibility
from apps.mehfils.handles import validate_handle
from apps.mehfils.mehfil_id import generate_mehfil_id, validate_mehfil_id

if TYPE_CHECKING:  # pragma: no cover
    from apps.accounts.models import User


class MehfilQuerySet(models.QuerySet["Mehfil"]):
    def active(self) -> MehfilQuerySet:
        return self.filter(status=MehfilStatus.ACTIVE)

    def for_owner(self, owner: User) -> MehfilQuerySet:
        return self.filter(owner=owner)

    def with_owner(self) -> MehfilQuerySet:
        return self.select_related("owner")


class Mehfil(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mehfils"
    )
    # Permanent public identifier: 15 digits, Luhn-checked, never reused.
    mehfil_id = models.CharField(max_length=15, unique=True, editable=False)
    handle = models.CharField(max_length=30)
    handle_key = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=60)
    bio = models.CharField(max_length=300, blank=True, default="")
    avatar_url = models.URLField(max_length=500, blank=True, default="")
    banner_url = models.URLField(max_length=500, blank=True, default="")
    links = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=20, choices=MehfilStatus.choices, default=MehfilStatus.ACTIVE, db_index=True
    )
    # Staff-controlled: never writable by the owner through the API.
    is_monetized = models.BooleanField(default=False)
    subdomain_enabled = models.BooleanField(default=True)
    # A private Mehfil keeps its profile visible but gates its content behind
    # an accepted follow request.
    visibility = models.CharField(
        max_length=20, choices=MehfilVisibility.choices, default=MehfilVisibility.PUBLIC
    )
    # Denormalised social counters, maintained with F() and reconciled by a task.
    followers_count = models.PositiveIntegerField(default=0)
    following_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MehfilQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Mehfil"
        verbose_name_plural = "Mehfils"
        constraints = [
            models.CheckConstraint(
                condition=Q(mehfil_id__regex=r"^[1-9][0-9]{14}$"),
                name="mehfils_mehfil_id_format",
            ),
            models.CheckConstraint(
                condition=Q(handle_key__regex=r"^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])$"),
                name="mehfils_handle_key_format",
            ),
            models.CheckConstraint(
                condition=Q(status__in=MehfilStatus.values),
                name="mehfils_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(visibility__in=MehfilVisibility.values),
                name="mehfils_visibility_valid",
            ),
        ]
        indexes = [
            models.Index(fields=("owner", "status"), name="mehfils_owner_status"),
            models.Index(fields=("status", "-created_at"), name="mehfils_status_created"),
        ]

    def __str__(self) -> str:
        return f"@{self.handle} ({self.mehfil_id})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.handle:
            display, key = validate_handle(self.handle)
            self.handle = display
            self.handle_key = key

        if self._state.adding:
            if not self.mehfil_id:
                self.mehfil_id = generate_mehfil_id()
        else:
            # Application-level guard; a database trigger backs it up.
            original = (
                type(self).objects.filter(pk=self.pk).values_list("mehfil_id", flat=True).first()
            )
            if original is not None and original != self.mehfil_id:
                raise ValidationError(
                    {"mehfil_id": "The Mehfil ID is permanent and cannot be changed."}
                )
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        try:
            display, key = validate_handle(self.handle)
        except ValidationError as exc:
            raise ValidationError({"handle": exc.messages}) from exc
        self.handle = display
        self.handle_key = key
        if self.mehfil_id:
            validate_mehfil_id(self.mehfil_id)

    # -- derived ------------------------------------------------------------
    @property
    def profile_url(self) -> str:
        return f"{settings.PUBLIC_BASE_URL}/@{self.handle}"

    @property
    def is_active(self) -> bool:
        return self.status == MehfilStatus.ACTIVE

    @property
    def owner_id_str(self) -> str:
        return str(self.owner_id)


class MehfilHandleHistory(models.Model):
    """Every handle a Mehfil has released, and until when it stays reserved.

    Also the record used to count "2 changes per 14 days": one row per change.
    """

    id = models.BigAutoField(primary_key=True)
    mehfil = models.ForeignKey(Mehfil, on_delete=models.CASCADE, related_name="handle_history")
    handle = models.CharField(max_length=30)
    handle_key = models.CharField(max_length=30, db_index=True)
    changed_at = models.DateTimeField(auto_now_add=True)
    reserved_until = models.DateTimeField()

    class Meta:
        ordering = ("-changed_at",)
        indexes = [
            models.Index(fields=("handle_key", "reserved_until"), name="mehfils_history_key_until"),
            models.Index(fields=("mehfil", "-changed_at"), name="mehfils_history_mehfil_changed"),
        ]

    def __str__(self) -> str:
        return f"@{self.handle} released {self.changed_at:%Y-%m-%d}"
