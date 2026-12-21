"""Per-kind rules: media counts, durations, titles, polls, captions."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings

from apps.content import services
from apps.content.tests.helpers import image_asset, video_asset

pytestmark = pytest.mark.django_db


@pytest.fixture
def mehfil(make_mehfil, user):
    return make_mehfil(owner=user, handle="creator")


def create(mehfil, kind, assets, **kwargs):
    return services.create_content(
        mehfil=mehfil,
        kind=kind,
        media_asset_ids=[str(asset.id) for asset in assets],
        **kwargs,
    )


def test_post_accepts_one_to_ten_media(mehfil, user):
    content = create(mehfil, "post", [image_asset(user)], caption="single")
    assert content.media.count() == 1

    ten = [image_asset(user) for _ in range(10)]
    content = create(mehfil, "post", ten, caption="carousel")
    assert content.media.count() == 10


def test_post_rejects_more_than_ten_media(mehfil, user):
    assets = [image_asset(user) for _ in range(11)]
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "post", assets)
    assert "media" in excinfo.value.message_dict


def test_post_requires_at_least_one_media(mehfil):
    with pytest.raises(ValidationError):
        create(mehfil, "post", [], caption="text only")


def test_post_rejects_audio(mehfil, user):
    asset = image_asset(user, kind="audio", mime="audio/mpeg", size_bytes=1024)
    with pytest.raises(ValidationError):
        create(mehfil, "post", [asset])


def test_loop_accepts_a_vertical_video_up_to_three_minutes(mehfil, user):
    content = create(mehfil, "loop", [video_asset(user, duration_ms=180_000)])
    assert content.kind == "loop"


def test_loop_rejects_a_long_video(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "loop", [video_asset(user, duration_ms=180_001)])
    assert "180 seconds" in str(excinfo.value)


def test_loop_rejects_a_landscape_video(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "loop", [video_asset(user, width=1920, height=1080)])
    assert "vertical" in str(excinfo.value)


def test_loop_rejects_two_videos(mehfil, user):
    with pytest.raises(ValidationError):
        create(mehfil, "loop", [video_asset(user), video_asset(user)])


def test_video_requires_a_title_and_accepts_two_hours(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "video", [video_asset(user, duration_ms=7_200_000)])
    assert "title" in excinfo.value.message_dict

    content = create(
        mehfil,
        "video",
        [video_asset(user, duration_ms=7_200_000)],
        title="A long one",
        description="x" * 5000,
        chapters=[{"title": "Intro", "start_ms": 0}, {"title": "Main", "start_ms": 60_000}],
    )
    assert content.title == "A long one"
    assert len(content.chapters) == 2


def test_video_rejects_over_two_hours(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "video", [video_asset(user, duration_ms=7_200_001)], title="Too long")
    assert "2 hours" in str(excinfo.value)


def test_video_rejects_unordered_chapters(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(
            mehfil,
            "video",
            [video_asset(user)],
            title="Chapters",
            chapters=[{"title": "B", "start_ms": 5_000}, {"title": "A", "start_ms": 1_000}],
        )
    assert "ordered" in str(excinfo.value)


def test_video_title_length_is_capped(mehfil, user):
    with pytest.raises(ValidationError):
        create(mehfil, "video", [video_asset(user)], title="t" * 101)


def test_story_accepts_an_image_or_a_short_video(mehfil, user):
    assert create(mehfil, "story", [image_asset(user)]).kind == "story"
    assert create(mehfil, "story", [video_asset(user, duration_ms=60_000)]).kind == "story"


def test_story_rejects_a_long_video(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "story", [video_asset(user, duration_ms=60_001)])
    assert "60 seconds" in str(excinfo.value)


def test_community_post_is_text_with_an_optional_poll(mehfil):
    content = create(
        mehfil,
        "community",
        [],
        caption="Which one?",
        poll={"question": "Pick one", "options": ["A", "B"]},
    )
    assert content.poll["options"] == ["A", "B"]


def test_community_post_requires_text(mehfil):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "community", [], caption="   ")
    assert "caption" in excinfo.value.message_dict


def test_community_poll_needs_two_to_four_options(mehfil):
    with pytest.raises(ValidationError):
        create(
            mehfil,
            "community",
            [],
            caption="Poll",
            poll={"question": "Pick", "options": ["only"]},
        )


def test_only_community_posts_take_a_poll(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(
            mehfil,
            "post",
            [image_asset(user)],
            caption="x",
            poll={"question": "q", "options": ["a", "b"]},
        )
    assert "poll" in excinfo.value.message_dict


def test_caption_length_is_capped(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "post", [image_asset(user)], caption="c" * 2201)
    assert "caption" in excinfo.value.message_dict


def test_title_is_rejected_for_non_video_kinds(mehfil, user):
    with pytest.raises(ValidationError) as excinfo:
        create(mehfil, "post", [image_asset(user)], caption="x", title="Nope")
    assert "title" in excinfo.value.message_dict


def test_hashtags_and_mentions_are_stored(mehfil, user, make_mehfil):
    other = make_mehfil(owner=make_user_for(user, "mentioned"), handle="Zoya")
    content = create(
        mehfil,
        "post",
        [image_asset(user)],
        caption="मेरा #इश्क़ और #Love @zoya",
    )

    assert sorted(link.hashtag.key for link in content.hashtags.all()) == ["love", "इश्क़"]
    assert [mention.mehfil for mention in content.mentions.all()] == [other]


def make_user_for(user, email_prefix):
    from apps.accounts.models import User

    return User.objects.create_user(
        email=f"{email_prefix}@example.com",
        password="Str0ng-Passphrase-42",
        display_name=email_prefix.title(),
        date_of_birth=user.date_of_birth,
    )


def test_unknown_mentions_are_parsed_but_not_linked(mehfil, user):
    content = create(mehfil, "post", [image_asset(user)], caption="hi @nobodyhere")
    assert content.mentions.count() == 0


@override_settings(CONTENT_MAX_HASHTAGS=2)
def test_hashtag_cap_applies_to_storage(mehfil, user):
    content = create(mehfil, "post", [image_asset(user)], caption="#a #b #c #d")
    assert content.hashtags.count() == 2
