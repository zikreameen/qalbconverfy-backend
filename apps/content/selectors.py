"""Read-side queries with the visibility seam M7 plugs into.

The follower / close-friend / block rules arrive in M7; this module already
routes every read through :func:`visible_content`, so M7 only registers a hook
(``settings.CONTENT_VISIBILITY_HOOK``) and nothing else changes.
"""

from __future__ import annotations

from collections.abc import Callable

from django.db.models import Q, QuerySet
from django.utils.module_loading import import_string

from apps.content.constants import ContentStatus, Visibility
from apps.content.models import Content

VisibilityHook = Callable[[QuerySet, object], QuerySet]


def _visibility_hook() -> VisibilityHook | None:
    from django.conf import settings

    path = getattr(settings, "CONTENT_VISIBILITY_HOOK", "") or ""
    if not path:
        return None
    hook = import_string(path)
    return hook if callable(hook) else None


def visible_content(*, viewer_mehfil=None) -> QuerySet[Content]:
    """Published, unexpired, undeleted content the viewer may read.

    The social graph (M7) owns the visibility rules when a hook is configured;
    without one, only public content and the viewer's own posts are returned.
    The hook must receive the whole published set, otherwise followers-only
    posts would be filtered out before it can grant them.
    """
    queryset: QuerySet[Content] = Content.objects.published().not_expired().with_relations()

    hook = _visibility_hook()
    if hook is not None:
        return hook(queryset, viewer_mehfil)

    condition = Q(visibility=Visibility.PUBLIC)
    if viewer_mehfil is not None:
        condition |= Q(mehfil=viewer_mehfil)
    return queryset.filter(condition)


def content_for_mehfil(mehfil, *, viewer_mehfil=None) -> QuerySet[Content]:
    return visible_content(viewer_mehfil=viewer_mehfil).filter(mehfil=mehfil)


def content_detail(content_id, *, viewer_mehfil=None):
    return visible_content(viewer_mehfil=viewer_mehfil).filter(id=content_id).first()


def drafts_for(mehfil) -> QuerySet[Content]:
    return (
        Content.objects.alive().filter(mehfil=mehfil, status=ContentStatus.DRAFT).with_relations()
    )


def content_for_owner(mehfil) -> QuerySet[Content]:
    return Content.objects.alive().filter(mehfil=mehfil).with_relations()
