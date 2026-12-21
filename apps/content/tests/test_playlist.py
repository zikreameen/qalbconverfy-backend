"""Playlists hold videos and loops from the same Mehfil, once each."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.content import services
from apps.content.tests.helpers import image_asset, video_asset

pytestmark = pytest.mark.django_db


@pytest.fixture
def creator(make_mehfil, user):
    return make_mehfil(owner=user, handle="curator")


def published_video(mehfil, user, **kwargs):
    content = services.create_content(
        mehfil=mehfil,
        kind="video",
        media_asset_ids=[str(video_asset(user).id)],
        title="Episode",
        **kwargs,
    )
    return services.publish_content(content=content)


def test_playlist_title_is_validated(creator):
    with pytest.raises(ValidationError):
        services.create_playlist(mehfil=creator, title="   ")
    playlist = services.create_playlist(mehfil=creator, title="Best of")
    assert playlist.title == "Best of"


def test_only_videos_and_loops_can_be_added(creator, user):
    playlist = services.create_playlist(mehfil=creator, title="Mix")
    post = services.create_content(
        mehfil=creator, kind="post", media_asset_ids=[str(image_asset(user).id)]
    )
    services.publish_content(content=post)

    with pytest.raises(ValidationError) as excinfo:
        services.add_to_playlist(playlist=playlist, content=post)
    assert "videos and loops" in str(excinfo.value)


def test_drafts_cannot_be_added(creator, user):
    playlist = services.create_playlist(mehfil=creator, title="Mix")
    draft = services.create_content(
        mehfil=creator, kind="video", media_asset_ids=[str(video_asset(user).id)], title="Draft"
    )
    with pytest.raises(ValidationError):
        services.add_to_playlist(playlist=playlist, content=draft)


def test_foreign_content_is_refused(creator, make_user):
    from apps.content.tests.helpers import video_asset as make_video
    from apps.mehfils.models import Mehfil

    other_user = make_user(email="other-curator@example.com")
    other_mehfil = Mehfil.objects.create(owner=other_user, handle="othercurator", name="Other")
    other_video = services.create_content(
        mehfil=other_mehfil,
        kind="video",
        media_asset_ids=[str(make_video(other_user).id)],
        title="Theirs",
    )
    services.publish_content(content=other_video)
    playlist = services.create_playlist(mehfil=creator, title="Mix")

    with pytest.raises(ValidationError):
        services.add_to_playlist(playlist=playlist, content=other_video)


def test_adding_twice_keeps_one_item(creator, user):
    playlist = services.create_playlist(mehfil=creator, title="Mix")
    video = published_video(creator, user)

    first = services.add_to_playlist(playlist=playlist, content=video)
    second = services.add_to_playlist(playlist=playlist, content=video)

    assert first.pk == second.pk
    assert playlist.items.count() == 1
