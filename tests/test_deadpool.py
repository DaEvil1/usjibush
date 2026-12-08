import datetime

import pytest


def _next_month():
    nxt = datetime.date.today().replace(day=28) + datetime.timedelta(days=4)
    return nxt.strftime("%B"), nxt.year


def _previous_month():
    prev = datetime.date.today().replace(day=1) - datetime.timedelta(days=1)
    return prev.strftime("%B"), prev.year


def test_page_shows_next_month_and_no_results(login):
    resp = login().get("/deadpool")
    assert resp.status_code == 200
    assert f"Deadpool guess for {_next_month()[0]}" in resp.text
    assert "No results available." in resp.text


def test_guess_is_stored_for_next_month(login, db):
    c = login("alice")
    resp = c.post("/deadpool", data={"amount": "7"})
    assert resp.status_code == 302 and resp.headers["location"] == "/deadpool"
    month, year = _next_month()
    assert db.execute("SELECT month, year, amount FROM deadpool").fetchall() == [(month, year, 7)]
    assert 'value="7"' in c.get("/deadpool").text


def test_new_guess_replaces_old_one(login, db):
    c = login("alice")
    c.post("/deadpool", data={"amount": "7"})
    c.post("/deadpool", data={"amount": "11"})
    assert db.execute("SELECT amount FROM deadpool").fetchall() == [(11,)]


def test_admin_controls_only_for_admins(login):
    assert "Admin Controls" not in login("bob").get("/deadpool").text
    assert "Admin Controls" in login("alice", admin=True).get("/deadpool").text


def test_non_admin_cannot_set_result(login, db):
    resp = login("bob").post("/deadpool_result", data={"amount": "5"})
    assert resp.status_code == 302 and resp.headers["location"] == "/"
    assert db.execute("SELECT count(*) FROM deadpool_result").fetchone()[0] == 0


def test_admin_sets_first_result_for_previous_month(login, db):
    resp = login("alice", admin=True).post("/deadpool_result", data={"amount": "5"})
    assert resp.status_code == 302 and resp.headers["location"] == "/deadpool"
    assert db.execute("SELECT month, year, amount FROM deadpool_result").fetchall() == [(*_previous_month(), 5)]


def test_first_result_marks_winner(login, make_user, db):
    month, year = _previous_month()
    admin = login("alice", admin=True)
    make_user("bob")
    for user, amount in [("alice", 6), ("bob", 9)]:
        db.execute("INSERT INTO deadpool (month, year, user_id, amount) "
                   'VALUES (%s, %s, (SELECT id FROM "user" WHERE username = %s), %s)', (month, year, user, amount))
    admin.post("/deadpool_result", data={"amount": "5"})
    winners = db.execute('SELECT u.username FROM deadpool d JOIN "user" u ON u.id = d.user_id '
                         "WHERE d.is_winner").fetchall()
    assert winners == [("alice",)]
    assert "<strong>alice: 6</strong>" in admin.get("/deadpool").text


def test_admin_updates_result_and_winner_is_marked(login, make_user, db):
    month, year = _previous_month()
    admin = login("alice", admin=True)
    make_user("bob")
    make_user("carl")
    db.execute("INSERT INTO deadpool_result (month, year, amount) VALUES (%s, %s, 1)", (month, year))
    for user, amount in [("alice", 4), ("bob", 9), ("carl", 12)]:
        db.execute("INSERT INTO deadpool (month, year, user_id, amount) "
                   'VALUES (%s, %s, (SELECT id FROM "user" WHERE username = %s), %s)', (month, year, user, amount))

    resp = admin.post("/deadpool_result", data={"amount": "3"})
    assert resp.status_code == 302 and resp.headers["location"] == "/deadpool"
    assert db.execute("SELECT amount FROM deadpool_result").fetchall() == [(3,)]
    winners = db.execute('SELECT u.username FROM deadpool d JOIN "user" u ON u.id = d.user_id '
                         "WHERE d.is_winner").fetchall()
    assert winners == [("alice",)]  # 4 is both the lowest and the closest guess to 3

    page = admin.get("/deadpool").text
    assert f"<strong>{month}</strong>" in page
    assert "<strong>alice: 4</strong>" in page
    assert "bob: 9" in page and "<strong>bob" not in page
    assert 'value="3"' in page  # admin form shows the stored result


def _guess(db, month, year, user, amount):
    db.execute("INSERT INTO deadpool (month, year, user_id, amount) "
               'VALUES (%s, %s, (SELECT id FROM "user" WHERE username = %s), %s)', (month, year, user, amount))


def _winners(db):
    return sorted(r[0] for r in db.execute(
        'SELECT u.username FROM deadpool d JOIN "user" u ON u.id = d.user_id WHERE d.is_winner'))


def test_closest_guess_wins_not_lowest(login, make_user, db):
    month, year = _previous_month()
    admin = login("alice", admin=True)
    make_user("bob")
    make_user("carl")
    for user, amount in [("alice", 2), ("bob", 9), ("carl", 14)]:
        _guess(db, month, year, user, amount)
    admin.post("/deadpool_result", data={"amount": "10"})
    assert _winners(db) == ["bob"]


def test_tied_guesses_both_win_and_changed_result_moves_winner(login, make_user, db):
    month, year = _previous_month()
    admin = login("alice", admin=True)
    make_user("bob")
    make_user("carl")
    for user, amount in [("alice", 8), ("bob", 12), ("carl", 20)]:
        _guess(db, month, year, user, amount)
    admin.post("/deadpool_result", data={"amount": "10"})
    assert _winners(db) == ["alice", "bob"]
    admin.post("/deadpool_result", data={"amount": "19"})
    assert _winners(db) == ["carl"]
