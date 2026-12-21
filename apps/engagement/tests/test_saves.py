"""Saves and collections."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.engagement import selectors, services
from apps.engagement.constants import DEFAULT_COLLECTION_NAME
from apps.engagement.models import Collection, Save
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(make_mehfil, make_user):
    user = make_user(email="author@example.com")
    return make_mehfil(owner=user, handle="authors"), user


@pytest.fixture
def post(author):
    mehfil, user = author
    return published_post(mehfil, user)


@pytest.fixture
def fan(make_mehfil):
    return make_mehfil(handle="fans")


def test_save_creates_the_default_collection(post, fan):
    result = services.save_content(content=post, mehfil=fan)

    assert result["saved"] is True
    assert result["save_count"] == 1
    collection = Collection.objects.get(owner=fan)
    assert collection.name == DEFAULT_COLLECTION_NAME
    assert str(collection.pk) == result["collection_id"]
    post.refresh_from_db()
    assert post.save_count == 1


def test_saving_twice_is_idempotent(post, fan):
    services.save_content(content=post, mehfil=fan)
    second = services.save_content(content=post, mehfil=fan)

    assert second["created"] is False
    assert second["save_count"] == 1
    assert Save.objects.count() == 1


def test_save_into_a_custom_collection(post, fan):
    collection = services.create_collection(owner=fan, name="Recipes")

    services.save_content(content=post, mehfil=fan, collection=collection)

    assert Save.objects.get(mehfil=fan).collection_id == collection.pk


def test_saving_again_moves_the_item(post, fan):
    recipes = services.create_collection(owner=fan, name="Recipes")
    services.save_content(content=post, mehfil=fan)

    services.save_content(content=post, mehfil=fan, collection=recipes)

    assert Save.objects.get(mehfil=fan).collection_id == recipes.pk
    post.refresh_from_db()
    assert post.save_count == 1


def test_cannot_save_into_someone_elses_collection(post, fan, make_mehfil):
    other = make_mehfil(handle="fans2")
    foreign = services.create_collection(owner=other, name="Theirs")

    with pytest.raises(ValidationError):
        services.save_content(content=post, mehfil=fan, collection=foreign)


def test_unsave_decrements(post, fan):
    services.save_content(content=post, mehfil=fan)

    result = services.unsave_content(content=post, mehfil=fan)

    assert result["removed"] is True
    post.refresh_from_db()
    assert post.save_count == 0
    assert Save.objects.count() == 0


def test_unsave_without_save_is_harmless(post, fan):
    result = services.unsave_content(content=post, mehfil=fan)
    assert result["removed"] is False


def test_collection_name_rules(fan):
    with pytest.raises(ValidationError):
        services.create_collection(owner=fan, name="   ")
    with pytest.raises(ValidationError):
        services.create_collection(owner=fan, name="x" * 61)

    collection = services.create_collection(owner=fan, name="  Best   of  ")
    assert collection.name == "Best of"


def test_duplicate_collection_name_is_refused(fan):
    services.create_collection(owner=fan, name="Recipes")
    with pytest.raises(ValidationError):
        services.create_collection(owner=fan, name="Recipes")


def test_saved_list_is_newest_first(post, fan, author):
    mehfil, user = author
    second_post = published_post(mehfil, user, caption="second")
    services.save_content(content=post, mehfil=fan)
    services.save_content(content=second_post, mehfil=fan)

    saved = list(selectors.saved_for(fan))

    assert [row.content_id for row in saved] == [second_post.pk, post.pk]
    assert saved[0].collection.name == DEFAULT_COLLECTION_NAME


def test_collections_are_annotated_with_totals(post, fan):
    recipes = services.create_collection(owner=fan, name="Recipes")
    services.save_content(content=post, mehfil=fan, collection=recipes)

    totals = {row.name: row.save_total for row in selectors.collections_for(fan)}

    assert totals["Recipes"] == 1
