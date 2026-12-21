"""Helpers for the engagement tests."""

from __future__ import annotations

from apps.content import services as content_services
from apps.content.tests.helpers import image_asset


def published_post(mehfil, owner_user, *, kind="post", caption="post", **overrides):
    content = content_services.create_content(
        mehfil=mehfil,
        kind=kind,
        media_asset_ids=[str(image_asset(owner_user).id)],
        caption=caption,
        **overrides,
    )
    return content_services.publish_content(content=content)
