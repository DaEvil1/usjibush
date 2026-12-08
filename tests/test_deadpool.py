import calendar
import datetime

import pytest


# --- month helpers (independent of the app's own code) ---------------------------

def _shift(n: int) -> tuple:
    today = datetime.date.today()
    index = today.year * 12 + today.month - 1 + n
    return index // 12, index % 12 + 1


def _key(ym):
    return f"{ym[0]:04d}-{ym[1]:02d}"


def _name(ym):
    return calendar.month_name[ym[1]]


def _label(ym):
    return f"{_name(ym)} {ym[0]}"


NEXT, CURRENT, PREVIOUS = _shift(1), _shift(0), _shift(-1)


def _first_day(ym):
    return datetime.datetime(ym[0], ym[1], 1)


def _guess(db, ym, user, amount, submitted_at="on_time"):
    """Insert a guess. submitted_at: 'on_time' (before the month), 'late' (now) or None (unknown)."""
    if submitted_at == "on_time":
        submitted_at = _first_day(ym) - datetime.timedelta(days=2)
    elif submitted_at == "late":
        submitted_at = datetime.datetime.now()
    db.execute("INSERT INTO deadpool (month, year, user_id, amount, submitted_at) "
               'VALUES (%s, %s, (SELECT id FROM "user" WHERE username = %s), %s, %s)',
               (_name(ym), ym[0], user, amount, submitted_at))
    return db.execute("SELECT max(id) FROM deadpool").fetchone()[0]


def _result(db, ym, amount):
    db.execute("INSERT INTO deadpool_result (month, year, amount) VALUES (%s, %s, %s)", (_name(ym), ym[0], amount))


def _winners(db, ym=PREVIOUS):
    return sorted(r[0] for r in db.execute(
        'SELECT u.username FROM deadpool d JOIN "user" u ON u.id = d.user_id '
        "WHERE d.is_winner AND d.month = %s AND d.year = %s", (_name(ym), ym[0])))


@pytest.fixture
def players(make_user):
    make_user("bob")
    make_user("carl")


# --- player page ------------------------------------------------------------------

def test_page_shows_next_month_and_no_results(login):
    resp = login().get("/deadpool")
    assert resp.status_code == 200
    assert f"Deadpool guess for {_name(NEXT)}" in resp.text
    assert "No results available." in resp.text


def test_guess_is_stored_for_next_month_with_time(login, db):
    c = login("alice")
    resp = c.post("/deadpool", data={"month": _key(NEXT), "amount": "7"})
    assert resp.status_code == 302 and resp.headers["location"] == f"/deadpool?saved={_key(NEXT)}"
    month, year, amount, submitted_at = db.execute("SELECT month, year, amount, submitted_at FROM deadpool").fetchone()
    assert (month, year, amount) == (_name(NEXT), NEXT[0], 7)
    assert submitted_at is not None
    page = c.get(resp.headers["location"]).text
    assert f"Your guess for {_label(NEXT)} is saved." in page
    assert 'value="7"' in page


def test_new_guess_replaces_old_one(login, db):
    c = login("alice")
    c.post("/deadpool", data={"month": _key(NEXT), "amount": "7"})
    c.post("/deadpool", data={"month": _key(NEXT), "amount": "11"})
    assert db.execute("SELECT amount FROM deadpool").fetchall() == [(11,)]


@pytest.mark.parametrize("amount,message", [("abc", "whole number"), ("-3", "cannot be negative"), ("", "whole number")])
def test_invalid_amount_is_rejected(login, db, amount, message):
    resp = login().post("/deadpool", data={"month": _key(NEXT), "amount": amount})
    assert resp.status_code == 400
    assert message in resp.text
    assert db.execute("SELECT count(*) FROM deadpool").fetchone()[0] == 0


@pytest.mark.parametrize("month", [_key(_shift(2)), _key(CURRENT), _key(_shift(-2)), "2020-01", "garbage", "2026-13"])
def test_guess_outside_the_allowed_months_is_rejected(login, db, month):
    resp = login().post("/deadpool", data={"month": month, "amount": "3"})
    assert resp.status_code == 400
    assert db.execute("SELECT count(*) FROM deadpool").fetchone()[0] == 0


def test_late_guess_offered_only_for_previous_month(login, db):
    page = login().get("/deadpool").text
    assert f"Missed {_label(PREVIOUS)}?" in page
    assert f'<input type="hidden" name="month" value="{_key(PREVIOUS)}">' in page
    for n in (0, -2, -3):
        assert f'value="{_key(_shift(n))}"' not in page


def test_late_guess_is_stored_and_marked_late_and_offered_once(login, db):
    c = login("alice")
    resp = c.post("/deadpool", data={"month": _key(PREVIOUS), "amount": "5"})
    assert resp.status_code == 302
    rows = db.execute("SELECT month, year, amount, submitted_at >= %s FROM deadpool", (_first_day(PREVIOUS),)).fetchall()
    assert rows == [(_name(PREVIOUS), PREVIOUS[0], 5, True)]
    page = c.get("/deadpool").text
    assert "Missed " not in page
    again = c.post("/deadpool", data={"month": _key(PREVIOUS), "amount": "6"})
    assert again.status_code == 400
    assert "You already have a guess" in again.text
    assert db.execute("SELECT amount FROM deadpool").fetchall() == [(5,)]


def test_no_late_guess_when_already_guessed_on_time(login, db):
    c = login("alice")
    _guess(db, PREVIOUS, "alice", 4)
    assert "Missed " not in c.get("/deadpool").text
    resp = c.post("/deadpool", data={"month": _key(PREVIOUS), "amount": "6"})
    assert resp.status_code == 400
    assert db.execute("SELECT amount FROM deadpool").fetchall() == [(4,)]


def test_no_guess_once_a_month_has_a_result(login, db):
    _result(db, PREVIOUS, 4)
    c = login()
    assert "Missed " not in c.get("/deadpool").text
    resp = c.post("/deadpool", data={"month": _key(PREVIOUS), "amount": "5"})
    assert resp.status_code == 400
    assert "already has a result" in resp.text
    assert db.execute("SELECT count(*) FROM deadpool").fetchone()[0] == 0


def test_results_shown_with_winner_and_late_marker(login, players, db):
    c = login("alice")
    _guess(db, PREVIOUS, "alice", 9)
    _guess(db, PREVIOUS, "bob", 30, submitted_at="late")
    _result(db, PREVIOUS, 10)
    db.execute("UPDATE deadpool SET is_winner = (amount = 9)")
    page = c.get("/deadpool").text
    assert f"{_label(PREVIOUS)} <span class=\"result\">Result: 10</span>" in page
    assert "<strong>alice</strong>" in page
    assert '<span class="badge late">late</span>' in page
    assert "No results available." not in page


# --- admin ------------------------------------------------------------------------

def test_admin_link_only_for_admins(login):
    bob_page = login("bob").get("/deadpool").text
    alice_page = login("alice", admin=True).get("/deadpool").text
    assert 'href="/admin/deadpool"' not in bob_page
    assert '<li><a href="/admin/deadpool">Admin</a></li>' in alice_page
    assert "Admin panel" in alice_page


def test_admin_panel_is_for_admins_only(login, db):
    bob = login("bob")
    assert bob.get("/admin/deadpool").headers["location"] == "/"
    resp = bob.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "5"})
    assert resp.status_code == 302 and resp.headers["location"] == "/"
    assert db.execute("SELECT count(*) FROM deadpool_result").fetchone()[0] == 0


def test_admin_panel_lists_months_waiting_for_a_result(login, players, db):
    _guess(db, _shift(-3), "bob", 4)
    _guess(db, NEXT, "carl", 6)
    page = login("alice", admin=True).get("/admin/deadpool").text
    waiting = page[page.index("Waiting for a result"):page.index("In progress")]
    assert f'id="month-{_key(PREVIOUS)}"' in waiting  # previous month, even without guesses
    assert f'id="month-{_key(_shift(-3))}"' in waiting  # older month with guesses but no result
    in_progress = page[page.index("In progress"):page.index("<h2>Settled")]
    assert _label(NEXT) in in_progress and "carl" in in_progress


def test_admin_sets_first_result_and_closest_on_time_guess_is_suggested(login, players, db):
    admin = login("alice", admin=True)
    _guess(db, PREVIOUS, "alice", 8)
    _guess(db, PREVIOUS, "bob", 10, submitted_at="late")  # exact, but late
    _guess(db, PREVIOUS, "carl", 15)
    resp = admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "10"})
    assert resp.status_code == 302
    assert resp.headers["location"] == f"/admin/deadpool?saved={_key(PREVIOUS)}#month-{_key(PREVIOUS)}"
    assert db.execute("SELECT month, year, amount FROM deadpool_result").fetchall() == [(_name(PREVIOUS), PREVIOUS[0], 10)]
    assert _winners(db) == ["alice"]
    page = admin.get(resp.headers["location"]).text
    assert f"Saved {_label(PREVIOUS)}." in page
    assert '<span class="badge suggested">suggested</span>' in page
    assert '<span class="badge late">late</span>' in page


def test_closest_guess_wins_not_lowest(login, players, db):
    admin = login("alice", admin=True)
    for user, amount in [("alice", 2), ("bob", 9), ("carl", 14)]:
        _guess(db, PREVIOUS, user, amount)
    admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "10"})
    assert _winners(db) == ["bob"]


def test_ties_share_and_changed_result_moves_the_winner(login, players, db):
    admin = login("alice", admin=True)
    for user, amount in [("alice", 8), ("bob", 12), ("carl", 20)]:
        _guess(db, PREVIOUS, user, amount)
    admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "10"})
    assert _winners(db) == ["alice", "bob"]
    admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "19"})
    assert _winners(db) == ["carl"]
    assert db.execute("SELECT count(*) FROM deadpool_result").fetchone()[0] == 1


def test_guesses_without_a_time_count_as_on_time(login, players, db):
    admin = login("alice", admin=True)
    _guess(db, PREVIOUS, "bob", 10, submitted_at=None)
    _guess(db, PREVIOUS, "carl", 30)
    admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "10"})
    assert _winners(db) == ["bob"]


def test_only_late_guesses_are_still_suggested(login, players, db):
    admin = login("alice", admin=True)
    _guess(db, PREVIOUS, "bob", 10, submitted_at="late")
    _guess(db, PREVIOUS, "carl", 30, submitted_at="late")
    admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "12"})
    assert _winners(db) == ["bob"]


def test_admin_adjusts_winners(login, players, db):
    admin = login("alice", admin=True)
    _guess(db, PREVIOUS, "alice", 8)
    bob_id = _guess(db, PREVIOUS, "bob", 11, submitted_at="late")
    carl_id = _guess(db, PREVIOUS, "carl", 15)
    admin.post("/admin/deadpool/result", data={"month": _key(PREVIOUS), "amount": "10"})
    assert _winners(db) == ["alice"]
    resp = admin.post("/admin/deadpool/winners", data={"month": _key(PREVIOUS), "winner": [str(bob_id), str(carl_id)]})
    assert resp.status_code == 302
    assert _winners(db) == ["bob", "carl"]
    admin.post("/admin/deadpool/winners", data={"month": _key(PREVIOUS)})
    assert _winners(db) == []


def test_winners_need_a_result_first(login, players, db):
    bob_id = _guess(db, PREVIOUS, "bob", 11)
    resp = login("alice", admin=True).post("/admin/deadpool/winners",
                                           data={"month": _key(PREVIOUS), "winner": [str(bob_id)]})
    assert resp.status_code == 400
    assert "Save a result" in resp.text
    assert _winners(db) == []


def test_winner_from_another_month_is_rejected(login, players, db):
    _result(db, PREVIOUS, 10)
    other_id = _guess(db, _shift(-2), "bob", 11)
    resp = login("alice", admin=True).post("/admin/deadpool/winners",
                                           data={"month": _key(PREVIOUS), "winner": [str(other_id)]})
    assert resp.status_code == 400
    assert _winners(db, _shift(-2)) == []


@pytest.mark.parametrize("month", [_key(CURRENT), _key(NEXT)])
def test_no_result_for_a_month_that_is_not_over(login, db, month):
    resp = login("alice", admin=True).post("/admin/deadpool/result", data={"month": month, "amount": "5"})
    assert resp.status_code == 400
    assert "not over yet" in resp.text
    assert db.execute("SELECT count(*) FROM deadpool_result").fetchone()[0] == 0
