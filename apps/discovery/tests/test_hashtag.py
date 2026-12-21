"""Hashtag pages."""

from __future__ import annotations

from urllib.parse import quote

import pytest

from apps.discovery import services
from apps.engagement.tests.helpers import published_post

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(make_mehfil, make_user):
    creator_user = make_user(email="creator@example.com")
    creator = make_mehfil(owner=creator_user, handle="tagcreator")
    viewer = make_mehfil(owner=make_user(email="viewer@example.com"), handle="tagviewer")
    return {"creator": creator, "creator_user": creator_user, "viewer": viewer}


def test_hashtag_page_lists_matching_published_content(world, anon_client):
    published_post(world["creator"], world["creator_user"], caption="मेरा #इश्क़")
    published_post(world["creator"], world["creator_user"], caption="no tag here")

    response = anon_client.get(f"/api/v1/hashtags/{quote('इश्क़')}/content")

    assert response.status_code == 200
    captions = [item["caption"] for item in response.json()["results"]]
    assert captions == ["मेरा #इश्क़"]


def test_hashtag_lookup_is_case_insensitive(world, anon_client):
    published_post(world["creator"], world["creator_user"], caption="#Ishq #ishq")

    assert anon_client.get("/api/v1/hashtags/Ishq/content").json()["results"]
    assert anon_client.get("/api/v1/hashtags/ISHQ/content").json()["results"]


def test_hashtag_page_hides_private_content(world, anon_client):
    published_post(world["creator"], world["creator_user"], caption="#secret", visibility="private")

    assert anon_client.get("/api/v1/hashtags/secret/content").json()["results"] == []


def test_hashtag_normalisation_strips_the_hash():
    assert services.normalise_hashtag("#Ishq") == "ishq"
    assert services.normalise_hashtag("इश्क़") == "इश्क़"
    assert services.normalise_hashtag("") == ""
