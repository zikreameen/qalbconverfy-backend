"""Content API: create, read, list, update, publish, delete, drafts."""

from __future__ import annotations

import datetime as dt

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.content.constants import ContentStatus
from apps.content.models import Content
from apps.content.tests.helpers import image_asset, video_asset

pytestmark = pytest.mark.django_db

CREATE_URL = "/api/v1/content"


@pytest.fixture
def creator(make_mehfil, user):
    return make_mehfil(owner=user, handle="creator", name="Creator")


def payload(kind="post", assets=(), **extra):
    data = {"kind": kind, "caption": "hello #world", "media": [str(a.id) for a in assets]}
    data.update(extra)
    return data


def test_create_draft(auth_client, creator, user, settings):
    settings.CLOUDINARY_CLOUD_NAME = "qalb-demo"
    asset = image_asset(user)

    response = auth_client.post(CREATE_URL, payload(assets=[asset]), format="json")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == ContentStatus.DRAFT
    assert body["kind"] == "post"
    assert body["media"][0]["url"].startswith("https://")
    assert body["hashtags"] == ["world"]
    assert body["mehfil"]["handle"] == "creator"
    asset.refresh_from_db()
    assert asset.status == "attached"


def test_create_requires_a_mehfil(auth_client, user):
    response = auth_client.post(CREATE_URL, payload(assets=[image_asset(user)]), format="json")
    assert response.status_code == 404


def test_create_requires_authentication(api_client):
    response = api_client.post(CREATE_URL, {"kind": "post"}, format="json")
    assert response.status_code == 403


def test_create_rejects_someone_elses_asset(auth_client, creator, make_user):
    foreign = image_asset(make_user(email="stranger@example.com"))

    response = auth_client.post(CREATE_URL, payload(assets=[foreign]), format="json")

    assert response.status_code == 400
    assert "media" in response.json()["error"]["details"]


def test_create_is_idempotent(auth_client, creator, user):
    asset = image_asset(user)
    headers = {"HTTP_IDEMPOTENCY_KEY": "content-create-001"}

    first = auth_client.post(CREATE_URL, payload(assets=[asset]), format="json", **headers)
    second = auth_client.post(CREATE_URL, payload(assets=[asset]), format="json", **headers)

    assert first.status_code == second.status_code == 201
    assert second["Idempotency-Replayed"] == "true"
    assert first.json()["id"] == second.json()["id"]
    assert Content.objects.count() == 1


def test_publish_then_public_detail(auth_client, anon_client, creator, user):
    created = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user)]), format="json"
    ).json()

    published = auth_client.post(f"{CREATE_URL}/{created['id']}/publish")
    assert published.status_code == 200
    assert published.json()["status"] == ContentStatus.PUBLISHED

    public = anon_client.get(f"{CREATE_URL}/{created['id']}")
    assert public.status_code == 200
    assert "status" not in public.json()  # owner-only field
    assert public.json()["caption"] == "hello #world"


def test_private_content_is_hidden_from_anonymous(anon_client, auth_client, creator, user):
    created = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user)], visibility="private"), format="json"
    ).json()
    auth_client.post(f"{CREATE_URL}/{created['id']}/publish")

    assert anon_client.get(f"{CREATE_URL}/{created['id']}").status_code == 404
    assert auth_client.get(f"{CREATE_URL}/{created['id']}").status_code == 200


def test_update_caption_reparses_hashtags(auth_client, creator, user):
    created = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user)], caption="#first"), format="json"
    ).json()

    response = auth_client.patch(
        f"{CREATE_URL}/{created['id']}/edit",
        {"caption": "now #second and #third @creator"},
        format="json",
    )

    assert response.status_code == 200
    body = response.json()
    assert sorted(body["hashtags"]) == ["second", "third"]
    assert body["mentions"] == ["creator"]


def test_update_requires_ownership(auth_client, creator, make_user):
    from apps.content import services
    from apps.mehfils.models import Mehfil

    other_user = make_user(email="other-owner@example.com")
    other_mehfil = Mehfil.objects.create(owner=other_user, handle="othercreator", name="Other")
    foreign = services.create_content(mehfil=other_mehfil, kind="community", caption="hi")

    response = auth_client.patch(
        f"{CREATE_URL}/{foreign.id}/edit", {"caption": "hijacked"}, format="json"
    )

    assert response.status_code == 404


def test_delete_is_soft(auth_client, creator, user):
    created = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user)]), format="json"
    ).json()

    assert auth_client.delete(f"{CREATE_URL}/{created['id']}/delete").status_code == 204

    content = Content.objects.get(id=created["id"])
    assert content.deleted_at is not None
    assert auth_client.get(f"{CREATE_URL}/{created['id']}").status_code == 404


def test_drafts_list(auth_client, creator, user):
    auth_client.post(CREATE_URL, payload(assets=[image_asset(user)]), format="json")
    auth_client.post(CREATE_URL, payload(assets=[image_asset(user)]), format="json")

    response = auth_client.get(f"{CREATE_URL}/drafts")

    assert response.status_code == 200
    assert len(response.json()["results"]) == 2


def test_list_by_mehfil_is_newest_first_and_published_only(auth_client, anon_client, creator, user):
    first = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user)], caption="one"), format="json"
    ).json()
    second = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user)], caption="two"), format="json"
    ).json()
    auth_client.post(f"{CREATE_URL}/{first['id']}/publish")
    auth_client.post(f"{CREATE_URL}/{second['id']}/publish")

    response = anon_client.get(f"/api/v1/mehfils/{creator.mehfil_id}/content")

    assert response.status_code == 200
    captions = [item["caption"] for item in response.json()["results"]]
    assert captions == ["two", "one"]


def test_list_unknown_mehfil_is_404(anon_client):
    assert anon_client.get("/api/v1/mehfils/123456789012345/content").status_code == 404


def test_detail_uses_a_constant_number_of_queries(auth_client, anon_client, creator, user):
    created = auth_client.post(
        CREATE_URL, payload(assets=[image_asset(user), image_asset(user)]), format="json"
    ).json()
    auth_client.post(f"{CREATE_URL}/{created['id']}/publish")

    with CaptureQueriesContext(connection) as queries:
        response = anon_client.get(f"{CREATE_URL}/{created['id']}")

    assert response.status_code == 200
    # content + media + hashtags + hashtag + mentions + mention mehfil (+ auth)
    assert len(queries.captured_queries) <= 8


def test_list_query_count_does_not_grow_with_items(auth_client, anon_client, creator, user):
    def publish_one(caption: str) -> None:
        created = auth_client.post(
            CREATE_URL, payload(assets=[image_asset(user)], caption=caption), format="json"
        ).json()
        auth_client.post(f"{CREATE_URL}/{created['id']}/publish")

    publish_one("only")
    url = f"/api/v1/mehfils/{creator.mehfil_id}/content"
    with CaptureQueriesContext(connection) as one_item:
        assert anon_client.get(url).status_code == 200

    for index in range(4):
        publish_one(f"extra {index}")

    with CaptureQueriesContext(connection) as five_items:
        response = anon_client.get(url)

    assert len(response.json()["results"]) == 5
    assert len(five_items.captured_queries) == len(one_item.captured_queries)


def test_expired_story_disappears(auth_client, anon_client, creator, user):
    created = auth_client.post(
        CREATE_URL,
        payload(kind="story", assets=[video_asset(user, duration_ms=15_000)]),
        format="json",
    ).json()
    auth_client.post(f"{CREATE_URL}/{created['id']}/publish")
    assert anon_client.get(f"{CREATE_URL}/{created['id']}").status_code == 200

    Content.objects.filter(id=created["id"]).update(
        expires_at=timezone.now() - dt.timedelta(minutes=1)
    )

    assert anon_client.get(f"{CREATE_URL}/{created['id']}").status_code == 404
