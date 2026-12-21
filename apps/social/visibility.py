"""Content visibility rules, plugged into ``apps.content.selectors``.

M6 left a seam (``settings.CONTENT_VISIBILITY_HOOK``); this module is the M7
implementation. It receives the already-filtered queryset (published, unexpired,
public-or-own) and narrows it with the viewer's social graph:

* blocks hide content in both directions;
* ``followers`` content is visible to accepted followers;
* ``close_friends`` content is visible to the owner's Qalb Circles list;
* a **private** Mehfil only shows anything to its owner and accepted followers;
* anonymous viewers see public content on public Mehfils only.
"""

from __future__ import annotations

from django.db.models import Q, QuerySet

from apps.content.constants import Visibility
from apps.mehfils.constants import MehfilVisibility
from apps.mehfils.models import Mehfil
from apps.social.constants import FollowState
from apps.social.models import Block, CloseFriend, Follow


def filter_visible_content(queryset: QuerySet, viewer_mehfil: Mehfil | None):
    public_on_public = Q(visibility=Visibility.PUBLIC, mehfil__visibility=MehfilVisibility.PUBLIC)

    if viewer_mehfil is None:
        return queryset.filter(public_on_public)

    accepted_follows = Follow.objects.filter(
        follower=viewer_mehfil, state=FollowState.ACCEPTED
    ).values("followee_id")
    # Close-friend content is granted by the *author*: these are the Mehfils
    # that put the viewer in their Qalb Circles list.
    close_authors = CloseFriend.objects.filter(friend=viewer_mehfil).values("owner_id")
    blocked_ids = list(
        Block.objects.filter(Q(blocker=viewer_mehfil) | Q(blocked=viewer_mehfil)).values_list(
            "blocker_id", "blocked_id"
        )
    )
    hidden: set = set()
    for blocker_id, blocked_id in blocked_ids:
        hidden.add(blocker_id)
        hidden.add(blocked_id)
    hidden.discard(viewer_mehfil.pk)

    visible = (
        Q(mehfil=viewer_mehfil)  # your own content, whatever the visibility
        | public_on_public
        # Accepted followers see public and followers-only posts, even on a
        # private Mehfil (that is what accepting the request grants).
        | Q(
            mehfil_id__in=accepted_follows,
            visibility__in=[Visibility.PUBLIC, Visibility.FOLLOWERS],
        )
        | Q(mehfil_id__in=close_authors, visibility=Visibility.CLOSE_FRIENDS)
    )

    queryset = queryset.filter(visible)
    if hidden:
        queryset = queryset.exclude(mehfil_id__in=hidden)
    return queryset
