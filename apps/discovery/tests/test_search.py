"""Search: content captions, Mehfil handles/names, visibility and limits."""

from __future__ import annotations

import pytest
from django.db import connection

from apps.discovery import search_backends, services
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db

SEARCH_URL = "/api/v1/search"


@pytest.fixture
def world(make_mehfil, make_user):
    creator_user = make_user(email="creator@example.com")
    creator = make_mehfil(owner=creator_user, handle="ishqcreator", name="Ishq Studio")
    other_user = make_user(email="other@example.com")
    other = make_mehfil(owner=other_user, handle="quietcreator", name="Quiet Studio")
    viewer = make_mehfil(owner=make_user(email="viewer@example.com"), handle="searchviewer")
    return {
        "creator": creator,
        "creator_user": creator_user,
        "other": other,
        "other_user": other_user,
        "viewer": viewer,
    }


def test_content_search_matches_the_caption(world, anon_client):
    published_post(world["creator"], world["creator_user"], caption="मेरा इश्क़ और sukoon")
    published_post(world["other"], world["other_user"], caption="something else")

    response = anon_client.get(SEARCH_URL, {"q": "sukoon", "type": "content"})

    assert response.status_code == 200
    captions = [item["caption"] for item in response.json()["content"]]
    assert captions == ["मेरा इश्क़ और sukoon"]


def test_search_excludes_private_and_unpublished_content(world, anon_client):
    published_post(
        world["creator"], world["creator_user"], caption="secret sukoon", visibility="private"
    )
    from apps.content import services as content_services
    from apps.content.tests.helpers import image_asset

    content_services.create_content(
        mehfil=world["creator"],
        kind="post",
        caption="draft sukoon",
        media_asset_ids=[str(image_asset(world["creator_user"]).id)],
    )

    response = anon_client.get(SEARCH_URL, {"q": "sukoon", "type": "content"})

    assert response.json()["content"] == []


def test_mehfil_search_by_handle_and_name(world, anon_client):
    response = anon_client.get(SEARCH_URL, {"q": "ishq", "type": "mehfils"})

    assert response.status_code == 200
    handles = [item["handle"] for item in response.json()["mehfils"]]
    assert "ishqcreator" in handles


def test_private_mehfils_are_not_searchable(world, anon_client):
    world["other"].visibility = "private"
    world["other"].save(update_fields=["visibility"])

    response = anon_client.get(SEARCH_URL, {"q": "quiet", "type": "mehfils"})

    assert response.json()["mehfils"] == []


def test_search_returns_both_scopes_by_default(world, anon_client):
    published_post(world["creator"], world["creator_user"], caption="ishq is love")

    response = anon_client.get(SEARCH_URL, {"q": "ishq"})

    body = response.json()
    assert body["content"]
    assert body["mehfils"]


def test_short_query_returns_an_explanation(anon_client):
    response = anon_client.get(SEARCH_URL, {"q": "a"})

    assert response.status_code == 200
    assert response.json()["content"] == []
    assert "at least 2 characters" in response.json()["detail"]


def test_missing_query_is_handled(anon_client):
    response = anon_client.get(SEARCH_URL)
    assert response.status_code == 200
    assert response.json()["content"] == []


def test_limit_is_clamped(anon_client):
    response = anon_client.get(SEARCH_URL, {"q": "ishq", "limit": "999"})
    assert response.status_code == 200
    assert anon_client.get(SEARCH_URL, {"q": "ishq", "limit": "abc"}).status_code == 200


def test_backend_choice_is_configurable(settings):
    settings.SEARCH_BACKEND = "apps.discovery.search_backends.DatabaseSearchBackend"
    assert search_backends.get_search_backend().name == "database"


def test_meilisearch_stub_fails_loudly(settings):
    settings.SEARCH_BACKEND = "apps.discovery.search_backends.MeilisearchSearchBackend"
    with pytest.raises(NotImplementedError) as excinfo:
        search_backends.get_search_backend()
    assert "not implemented in M9" in str(excinfo.value)


@pytest.mark.skipif(connection.vendor == "sqlite", reason="full text search is PostgreSQL only")
def test_postgres_full_text_ranking(world):
    published_post(world["creator"], world["creator_user"], caption="sukoon aur ishq dono")
    published_post(world["other"], world["other_user"], caption="random words here")

    results = services.search_content("sukoon", world["viewer"], limit=5)

    assert [item.caption for item in results] == ["sukoon aur ishq dono"]
