"""Comments: threads, edit window, pinning, deletion and comment likes."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from freezegun import freeze_time

from apps.content.models import Content
from apps.engagement import services
from apps.engagement.models import Comment, OutboxEvent
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(make_mehfil, make_user):
    user = make_user(email="author@example.com")
    return make_mehfil(owner=user, handle="authorc"), user


@pytest.fixture
def post(author):
    mehfil, user = author
    return published_post(mehfil, user)


@pytest.fixture
def fan(make_mehfil):
    return make_mehfil(handle="fanc")


def test_comment_increments_counter_and_emits_event(post, fan):
    comment = services.create_comment(content=post, author=fan, text="  wah  ")

    assert comment.text == "wah"
    post.refresh_from_db()
    assert post.comment_count == 1
    assert OutboxEvent.objects.filter(type="comment", actor=fan, comment=comment).exists()


def test_empty_comment_is_rejected(post, fan):
    with pytest.raises(ValidationError):
        services.create_comment(content=post, author=fan, text="   ")


def test_long_comment_is_rejected(post, fan):
    with pytest.raises(ValidationError):
        services.create_comment(content=post, author=fan, text="x" * 2201)


def test_reply_is_one_level(post, fan, make_mehfil):
    parent = services.create_comment(content=post, author=fan, text="parent")
    other = make_mehfil(handle="fanc2")
    reply = services.create_comment(content=post, author=other, text="reply", parent=parent)

    assert reply.parent_id == parent.pk
    post.refresh_from_db()
    assert post.comment_count == 2
    assert OutboxEvent.objects.filter(type="reply").exists()

    with pytest.raises(ValidationError) as excinfo:
        services.create_comment(content=post, author=fan, text="reply to reply", parent=reply)
    assert "one level" in str(excinfo.value)


def test_reply_must_belong_to_the_same_content(post, fan, make_user, make_mehfil):
    mehfil, user = author_of(post)
    other_post = published_post(mehfil, user, caption="other")
    parent = services.create_comment(content=other_post, author=fan, text="elsewhere")

    with pytest.raises(ValidationError):
        services.create_comment(content=post, author=fan, text="reply", parent=parent)


def author_of(post):
    return post.mehfil, post.mehfil.owner


def test_edit_within_the_window(post, fan):
    comment = services.create_comment(content=post, author=fan, text="first")
    created = comment.created_at

    with freeze_time(created + dt.timedelta(minutes=5)):
        updated = services.edit_comment(comment=comment, author=fan, text="second")

    assert updated.text == "second"
    assert updated.edited_at is not None


def test_edit_after_the_window_is_refused(post, fan):
    comment = services.create_comment(content=post, author=fan, text="first")
    created = comment.created_at

    with freeze_time(created + dt.timedelta(minutes=16)), pytest.raises(ValidationError) as excinfo:
        services.edit_comment(comment=comment, author=fan, text="too late")
    assert "15 minutes" in str(excinfo.value)


def test_only_the_author_can_edit(post, fan, make_mehfil):
    comment = services.create_comment(content=post, author=fan, text="mine")
    intruder = make_mehfil(handle="intruder")

    with pytest.raises(ValidationError):
        services.edit_comment(comment=comment, author=intruder, text="hacked")


def test_author_can_delete_and_counter_drops(post, fan):
    comment = services.create_comment(content=post, author=fan, text="bye")

    services.delete_comment(comment=comment, actor=fan)

    comment.refresh_from_db()
    post.refresh_from_db()
    assert comment.deleted_at is not None
    assert comment.text == ""
    assert post.comment_count == 0


def test_content_owner_can_delete_someone_elses_comment(post, fan):
    comment = services.create_comment(content=post, author=fan, text="spam")

    services.delete_comment(comment=comment, actor=post.mehfil)

    comment.refresh_from_db()
    assert comment.deleted_at is not None


def test_a_stranger_cannot_delete(post, fan, make_mehfil):
    comment = services.create_comment(content=post, author=fan, text="mine")
    stranger = make_mehfil(handle="strangerc")

    with pytest.raises(ValidationError):
        services.delete_comment(comment=comment, actor=stranger)


def test_delete_is_idempotent(post, fan):
    comment = services.create_comment(content=post, author=fan, text="bye")
    services.delete_comment(comment=comment, actor=fan)
    services.delete_comment(comment=comment, actor=fan)
    post.refresh_from_db()
    assert post.comment_count == 0


def test_only_the_content_owner_can_pin(post, fan, make_mehfil):
    comment = services.create_comment(content=post, author=fan, text="nice")

    with pytest.raises(ValidationError):
        services.pin_comment(comment=comment, actor=fan)

    pinned = services.pin_comment(comment=comment, actor=post.mehfil)
    assert pinned.pinned is True


def test_pinning_unpins_the_previous_one(post, fan, make_mehfil):
    first = services.create_comment(content=post, author=fan, text="first")
    second = services.create_comment(
        content=post, author=make_mehfil(handle="fanc3"), text="second"
    )
    services.pin_comment(comment=first, actor=post.mehfil)

    services.pin_comment(comment=second, actor=post.mehfil)

    first.refresh_from_db()
    second.refresh_from_db()
    assert first.pinned is False
    assert second.pinned is True


def test_replies_cannot_be_pinned(post, fan):
    parent = services.create_comment(content=post, author=fan, text="parent")
    reply = services.create_comment(content=post, author=fan, text="reply", parent=parent)

    with pytest.raises(ValidationError):
        services.pin_comment(comment=reply, actor=post.mehfil)


def test_comment_likes_toggle(post, fan, make_mehfil):
    comment = services.create_comment(content=post, author=fan, text="nice")
    other = make_mehfil(handle="fanc4")

    services.like_comment(comment=comment, mehfil=other)
    services.like_comment(comment=comment, mehfil=other)
    comment.refresh_from_db()
    assert comment.like_count == 1

    services.unlike_comment(comment=comment, mehfil=other)
    services.unlike_comment(comment=comment, mehfil=other)
    comment.refresh_from_db()
    assert comment.like_count == 0


def test_comments_on_expired_story_are_refused(author, fan):
    mehfil, user = author
    story = published_post(mehfil, user, kind="story")
    Content.objects.filter(pk=story.pk).update(expires_at=timezone.now() - dt.timedelta(minutes=1))
    story.refresh_from_db()

    with pytest.raises(ValidationError):
        services.create_comment(content=story, author=fan, text="late")


def test_deleted_comments_are_hidden_from_the_thread(post, fan):
    from apps.engagement import selectors

    comment = services.create_comment(content=post, author=fan, text="bye")
    services.delete_comment(comment=comment, actor=fan)

    assert list(selectors.comments_for(post)) == []
    assert Comment.objects.filter(id=comment.id).exists()
