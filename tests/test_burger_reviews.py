import pytest

REVIEW = {
    "location": "3",  # Holy Cow
    "date": "2025-01-10",
    "burger_name": "Holy Moly",
    "bun_rating": "4", "bun_remarks": "soft brioche",
    "patty_rating": "5", "patty_remarks": "juicy",
    "toppings_rating": "4", "toppings_remarks": "",
    "fries_rating": "3", "fries_remarks": "",
    "taste_total_rating": "5", "taste_total_remarks": "",
    "location_rating": "4", "location_remarks": "",
    "value_rating": "3", "value_remarks": "",
    "x_factor_rating": "1", "x_factor_remarks": "",
    "overall_remarks": "Best so far",
}


def _submit(c, **changes):
    resp = c.post("/review_burger", data={**REVIEW, **changes})
    assert resp.status_code == 302 and resp.headers["location"] == "/burger_review_submitted", resp.text
    return resp


def test_burger_locations_endpoint(client, db):
    resp = client.get("/rest/burger_locations")
    assert resp.status_code == 200
    names = [loc["name"] for loc in resp.json()]
    assert len(names) == 12
    assert names == sorted(names)
    assert "Holy Cow" in names


def test_review_form_renders(login):
    resp = login().get("/review_burger")
    assert resp.status_code == 200
    assert '<form action="/review_burger"' in resp.text


def test_submit_review_is_stored(login, db):
    c = login("alice")
    _submit(c)
    assert c.get("/burger_review_submitted").status_code == 200
    rows = db.execute(
        "SELECT burger_name, burger_location_id, date::text, bun_rating, bun_remarks, fries_rating, x_factor_rating "
        "FROM burger_review").fetchall()
    assert rows == [("Holy Moly", 3, "2025-01-10", 4, "soft brioche", 3, 1)]


def test_resubmitting_same_location_updates_review(login, db):
    c = login("alice")
    _submit(c)
    _submit(c, burger_name="Holy Moly v2", bun_rating="2", overall_remarks="Changed my mind")
    rows = db.execute("SELECT burger_name, bun_rating, overall_remarks FROM burger_review").fetchall()
    assert rows == [("Holy Moly v2", 2, "Changed my mind")]


def test_each_user_has_own_review(login, db):
    _submit(login("alice"))
    _submit(login("bob"), burger_name="Other")
    assert db.execute("SELECT count(*) FROM burger_review").fetchone()[0] == 2


def test_overall_remarks_saved_on_first_submission(login, db):
    _submit(login("alice"))
    assert db.execute("SELECT overall_remarks FROM burger_review").fetchone()[0] == "Best so far"


def test_review_without_fries(login, db):
    """Fries are optional in the form; an unselected rating is posted as an empty string."""
    resp = login("alice").post("/review_burger", data={**REVIEW, "fries_rating": ""})
    assert resp.status_code == 302
    assert db.execute("SELECT fries_rating FROM burger_review").fetchone()[0] is None


def test_rest_review_returns_own_review(login):
    c = login("alice")
    _submit(c)
    data = c.get("/rest/burger_review/3").json()
    assert data["burger_name"] == "Holy Moly"
    assert data["patty_rating"] == 5
    assert data["date"] == "2025-01-10"


def test_rest_review_does_not_return_other_users_review(login):
    _submit(login("alice"))
    resp = login("bob").get("/rest/burger_review/3")
    assert resp.status_code == 200
    data = resp.json()
    assert data.get("burger_name") is None
    assert data["bun_rating"] is None


def test_reviews_page_lists_reviews(login):
    c = login("alice")
    _submit(c)
    _submit(login("bob"), location="1", date="2025-02-01", burger_name="Bien Classic")
    page = c.get("/burger_reviews")
    assert page.status_code == 200
    assert "Holy Moly" in page.text and "Bien Classic" in page.text
    assert "Holy Cow" in page.text and "Bien Snackbar" in page.text
    assert page.text.index("Bien Classic") < page.text.index("Holy Moly"), "newest first"


def test_reviews_page_escapes_html(login):
    c = login("alice")
    _submit(c, bun_remarks="<script>alert(1)</script>")
    page = c.get("/burger_reviews").text
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_single_review_page(login, db):
    c = login("alice")
    _submit(c)
    review_id = db.execute("SELECT id FROM burger_review").fetchone()[0]
    page = c.get(f"/burger_review/{review_id}")
    assert page.status_code == 200
    assert "Holy Moly" in page.text and "Holy Cow" in page.text and "soft brioche" in page.text
    assert "Best so far" in page.text


def test_reviews_page_links_to_single_review(login, db):
    c = login("alice")
    _submit(c)
    review_id = db.execute("SELECT id FROM burger_review").fetchone()[0]
    assert f'href="/burger_review/{review_id}"' in c.get("/burger_reviews").text


def test_single_review_page_unknown_id(login):
    assert login().get("/burger_review/999").status_code == 404


def test_single_review_page_requires_login(client, db):
    resp = client.get("/burger_review/1")
    assert resp.status_code == 302 and resp.headers["location"] == "/"


def test_overall_rating_shown(login, db):
    c = login("alice")
    _submit(c)  # (4+5+4+3+5+4+3+1) / 8
    _submit(login("bob"), location="1", fries_rating="")  # (4+5+4+5+4+3+1) / 7, fries not counted
    alice_page = c.get("/burger_review/1").text
    bob_page = c.get("/burger_review/2").text
    assert "<strong>Overall Rating:</strong> 3.63/5" in alice_page
    assert "<strong>Overall Rating:</strong> 3.71/5" in bob_page
    assert "<strong>Fries Rating:</strong> Not rated" in bob_page
    overview = c.get("/burger_reviews").text
    assert ">3.63</span>" in overview and ">3.71</span>" in overview
