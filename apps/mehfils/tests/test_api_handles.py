def test_handle_change_accepts_post_and_rejects_patch(auth_client, make_user, make_mehfil):
    """The claim screen once sent PATCH and got a bare 405; lock the verb down."""
    user = make_user(email="verb@example.com")
    make_mehfil(owner=user, handle="verbowner")
    auth_client.force_login(user)

    patched = auth_client.patch("/api/v1/mehfils/me/handle", {"handle": "verb.new"}, format="json")
    assert patched.status_code == 405
    assert patched.json()["error"]["code"] == "method_not_allowed"
    assert "POST" in patched.json()["error"]["message"]

    posted = auth_client.post("/api/v1/mehfils/me/handle", {"handle": "verb.new"}, format="json")
    assert posted.status_code == 200
    assert posted.json()["handle"] == "verb.new"
