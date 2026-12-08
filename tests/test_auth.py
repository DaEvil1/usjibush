import pytest

PROTECTED_PAGES = ["/profile", "/deadpool", "/review_burger", "/burger_reviews", "/burger_review_submitted",
                   "/admin/deadpool", "/deadpool/history"]
PROTECTED_POSTS = ["/deadpool", "/admin/deadpool/result", "/admin/deadpool/winners", "/admin/deadpool/seasons",
                   "/admin/deadpool/seasons/1", "/review_burger",
                   "/change_password"]


def test_login_page_renders(client, db):
    resp = client.get("/")
    assert resp.status_code == 200
    assert '<form action="/login"' in resp.text


@pytest.mark.parametrize("username,password", [("alice", "wrong"), ("nobody", "secret")])
def test_login_rejects_bad_credentials(client, make_user, username, password):
    make_user("alice", "secret")
    resp = client.post("/login", data={"username": username, "password": password})
    assert resp.status_code == 200
    assert "Invalid credentials" in resp.text
    assert "session_token" not in resp.cookies


def test_login_sets_session_and_shows_profile(login):
    c = login("alice", "secret")
    assert c.headers["cookie"].startswith("session_token=")
    resp = c.get("/profile")
    assert resp.status_code == 200
    assert "Welcome, alice!" in resp.text


def test_logged_in_user_is_sent_from_login_page_to_profile(login):
    resp = login().get("/")
    assert resp.status_code == 302 and resp.headers["location"] == "/profile"


@pytest.mark.parametrize("path", PROTECTED_PAGES)
def test_pages_require_login(client, db, path):
    resp = client.get(path)
    assert resp.status_code == 302 and resp.headers["location"] == "/"


@pytest.mark.parametrize("path", PROTECTED_POSTS)
def test_posts_require_login(client, db, path):
    resp = client.post(path, data={"amount": "1"})
    assert resp.status_code == 302 and resp.headers["location"] == "/"
    assert db.execute("SELECT count(*) FROM deadpool").fetchone()[0] == 0


def test_unknown_session_token_is_rejected(client, db):
    client.cookies.set("session_token", "forged")
    resp = client.get("/profile")
    assert resp.status_code == 302 and resp.headers["location"] == "/"


def test_rest_review_requires_login(client, db):
    assert client.get("/rest/burger_review/1").status_code == 401


def test_logout_ends_session(login):
    c = login()
    resp = c.get("/logout")
    assert resp.status_code == 302 and resp.headers["location"] == "/"
    resp = c.get("/profile")
    assert resp.status_code == 302 and resp.headers["location"] == "/"


def _change(c, current, new, confirm):
    return c.post("/change_password", data={
        "current_password": current, "new_password": new, "confirm_new_password": confirm})


def test_change_password_rejects_mismatch(login):
    c = login("alice", "secret")
    assert "New passwords do not match" in _change(c, "secret", "new1", "new2").text


def test_change_password_rejects_wrong_current(login):
    c = login("alice", "secret")
    assert "Incorrect password" in _change(c, "wrong", "new1", "new1").text


def test_change_password_works(login, client):
    c = login("alice", "secret")
    assert "Password changed" in _change(c, "secret", "n3w-pass", "n3w-pass").text
    old = client.post("/login", data={"username": "alice", "password": "secret"})
    assert "Invalid credentials" in old.text
    new = client.post("/login", data={"username": "alice", "password": "n3w-pass"})
    assert new.status_code == 302 and new.headers["location"] == "/profile"
