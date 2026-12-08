import calendar
import datetime
import re

import pytest

# (year, month, result, [(player, guess, winner, late)])
MONTHS = [
    (2024, 12, 10, [("alice", 9, True, False), ("bob", 14, False, False), ("carl", 20, False, False)]),
    (2025, 1, 5, [("alice", 5, True, False), ("bob", 7, False, False)]),
    (2025, 6, 8, [("bob", 8, True, False), ("carl", 9, False, True)]),
    (2025, 11, 3, [("carl", 4, True, False), ("alice", 1, False, False)]),
    (2025, 12, 6, [("alice", 6, True, False), ("bob", 2, False, False)]),
]


def _add_season(db, name, start, end):
    db.execute("INSERT INTO deadpool_season (name, start_year, start_month, end_year, end_month) "
               "VALUES (%s, %s, %s, %s, %s)", (name, *start, *end))
    return db.execute("SELECT id FROM deadpool_season WHERE name = %s", (name,)).fetchone()[0]


@pytest.fixture
def history(login, make_user, db):
    c = login("alice")
    make_user("bob")
    make_user("carl")
    for year, month, result, guesses in MONTHS:
        name = calendar.month_name[month]
        db.execute("INSERT INTO deadpool_result (month, year, amount) VALUES (%s, %s, %s)", (name, year, result))
        for player, amount, winner, late in guesses:
            submitted = (datetime.datetime(year, month, 1) + datetime.timedelta(days=3) if late
                         else datetime.datetime(year, month, 1) - datetime.timedelta(days=3))
            db.execute("INSERT INTO deadpool (month, year, user_id, amount, is_winner, submitted_at) "
                       'VALUES (%s, %s, (SELECT id FROM "user" WHERE username = %s), %s, %s, %s)',
                       (name, year, player, amount, winner, submitted))
    # a guess for a month without a result never counts
    db.execute("INSERT INTO deadpool (month, year, user_id, amount) "
               "VALUES ('October', 2025, (SELECT id FROM \"user\" WHERE username = 'alice'), 3)")
    ids = {
        "2025": _add_season(db, "2025", (2025, 1), (2025, 12)),
        "dec-nov": _add_season(db, "Dec-Nov", (2024, 12), (2025, 11)),
    }
    return c, ids


def _section(page, start, end):
    return page[page.index(start):page.index(end, page.index(start))]


def _standings(page):
    table = _section(page, "<h2>Standings</h2>", "</table>")
    rows = re.findall(r"<tr class=\"[^\"]*\">\s*<td class=\"num\">\d+</td>\s*<td>([^<]+)</td>((?:\s*<td class=\"num\">.*?</td>)+)", table)
    return [(name, re.findall(r'<td class="num">(?:<strong>)?([^<]+)', cells)) for name, cells in rows]


def _standing_names(page):
    return [name for name, _ in _standings(page)]


def _guess_rows(page):
    table = _section(page, "<h2>All guesses", "</table>")
    return re.findall(r'<td class="nowrap">([^<]+)</td>\s*<td>([^<]+)</td>', table)


def test_history_requires_login(client, db):
    assert client.get("/deadpool/history").headers["location"] == "/"


def test_deadpool_page_links_to_history(login):
    assert 'href="/deadpool/history"' in login().get("/deadpool").text


def test_default_is_the_season_with_the_latest_result(history):
    c, ids = history
    page = c.get("/deadpool/history").text
    assert "<h2 class=\"range-title\">2025 (January 2025 – December 2025)</h2>" in page
    assert f'<option value="{ids["2025"]}" selected>' in page
    assert "4 months with a result, 8 guesses" in page
    # wins first, then total off: carl (1 win, off 2) before bob (1 win, off 6)
    assert _standings(page) == [
        ("alice", ["3", "2", "2", "2", "0.67", "0"]),
        ("carl", ["2", "1", "0", "2", "1.00", "1"]),
        ("bob", ["3", "1", "1", "6", "2.00", "0"]),
    ]


def test_december_to_november_season(history):
    c, ids = history
    page = c.get(f"/deadpool/history?season={ids['dec-nov']}").text
    assert "Dec-Nov (December 2024 – November 2025)" in page
    assert "4 months with a result" in page
    assert _standing_names(page) == ["alice", "bob", "carl"]
    months = _section(page, "<h2>Months</h2>", "</table>")
    assert "December 2024" in months and "December 2025" not in months


def test_all_time(history):
    c, _ = history
    page = c.get("/deadpool/history?season=all").text
    assert "<h2 class=\"range-title\">All time</h2>" in page
    assert "5 months with a result, 11 guesses" in page
    assert _standings(page)[0] == ("alice", ["4", "3", "2", "3", "0.75", "0"])


def test_custom_month_range_overrides_season(history):
    c, ids = history
    page = c.get(f"/deadpool/history?season={ids['2025']}&from=2025-06&to=2025-11").text
    assert "June 2025 – November 2025" in page
    assert '<option value="" selected>Custom range</option>' in page
    assert "2 months with a result" in page
    assert _standing_names(page) == ["bob", "carl", "alice"]


def test_open_ended_and_reversed_ranges(history):
    c, _ = history
    assert "3 months with a result" in c.get("/deadpool/history?from=2025-06").text
    assert "2 months with a result" in c.get("/deadpool/history?from=2025-01&to=2024-12").text  # swapped


@pytest.mark.parametrize("query,expected", [
    ("sort=avg_off&dir=asc", ["alice", "carl", "bob"]),
    ("sort=total_off&dir=desc", ["bob", "alice", "carl"]),
    ("sort=player&dir=desc", ["carl", "bob", "alice"]),
    ("sort=months&dir=asc", ["carl", "alice", "bob"]),
    ("sort=nonsense", ["alice", "carl", "bob"]),
])
def test_standings_sorting(history, query, expected):
    c, _ = history
    assert _standing_names(c.get(f"/deadpool/history?{query}").text) == expected


def test_guesses_filter_and_sort(history):
    c, _ = history
    page = c.get("/deadpool/history?season=all&player=bob").text
    assert "<h2>All guesses by bob</h2>" in page
    assert _guess_rows(page) == [("December 2025", "bob"), ("June 2025", "bob"),
                                 ("January 2025", "bob"), ("December 2024", "bob")]
    page = c.get("/deadpool/history?season=all&player=bob&gsort=off&gdir=asc").text
    assert [label for label, _ in _guess_rows(page)] == ["June 2025", "January 2025", "December 2025", "December 2024"]
    # the standings still show everyone, with the chosen player highlighted
    assert len(_standings(page)) == 3
    assert '<tr class="highlight">' in page


def test_sort_links_keep_filters_and_the_other_table(history):
    c, ids = history
    page = c.get(f"/deadpool/history?season={ids['dec-nov']}&player=carl&gsort=guess&gdir=desc").text
    assert (f'href="/deadpool/history?season={ids["dec-nov"]}&amp;player=carl&amp;gsort=guess&amp;gdir=desc'
            f'&amp;sort=total_off&amp;dir=asc"') in page
    assert (f'href="/deadpool/history?season={ids["dec-nov"]}&amp;player=carl&amp;sort=wins&amp;dir=desc'
            f'&amp;gsort=guess&amp;gdir=asc"') in page


def test_months_summary(history):
    c, _ = history
    months = _section(c.get("/deadpool/history?season=all").text, "<h2>Months</h2>", "</table>")
    assert re.search(r"June 2025</td>\s*<td class=\"num\">8</td>\s*<td class=\"num\">2</td>\s*<td>bob</td>"
                     r"\s*<td class=\"num\">0</td>", months)


def test_empty_history(login):
    page = login().get("/deadpool/history").text
    assert "All time" in page
    assert "No results in this range." in page


# --- managing seasons ------------------------------------------------------------

def _seasons(db):
    return db.execute("SELECT name, start_year, start_month, end_year, end_month FROM deadpool_season "
                      "ORDER BY id").fetchall()


def test_admin_adds_edits_and_deletes_a_season(login, db):
    admin = login("alice", admin=True)
    resp = admin.post("/admin/deadpool/seasons", data={"name": "2026", "start": "2025-12", "end": "2026-11"})
    assert resp.status_code == 302 and resp.headers["location"] == "/admin/deadpool?season_saved=1#seasons"
    assert _seasons(db) == [("2026", 2025, 12, 2026, 11)]
    page = admin.get(resp.headers["location"]).text
    assert "Seasons saved." in page
    assert 'value="2025-12"' in page and 'value="2026-11"' in page

    season_id = db.execute("SELECT id FROM deadpool_season").fetchone()[0]
    admin.post(f"/admin/deadpool/seasons/{season_id}",
               data={"action": "save", "name": "2026 (Jan-Dec)", "start": "2026-01", "end": "2026-12"})
    assert _seasons(db) == [("2026 (Jan-Dec)", 2026, 1, 2026, 12)]

    admin.post(f"/admin/deadpool/seasons/{season_id}", data={"action": "delete"})
    assert _seasons(db) == []


@pytest.mark.parametrize("data,message", [
    ({"name": "x", "start": "2026-05", "end": "2026-04"}, "can&#39;t end before it starts"),
    ({"name": " ", "start": "2026-01", "end": "2026-12"}, "needs a name"),
    ({"name": "x", "start": "nope", "end": "2026-12"}, "Invalid month"),
])
def test_invalid_season_is_rejected(login, db, data, message):
    resp = login("alice", admin=True).post("/admin/deadpool/seasons", data=data)
    assert resp.status_code == 400
    assert message in resp.text
    assert _seasons(db) == []


def test_season_names_are_unique(login, db):
    admin = login("alice", admin=True)
    admin.post("/admin/deadpool/seasons", data={"name": "2026", "start": "2026-01", "end": "2026-12"})
    resp = admin.post("/admin/deadpool/seasons", data={"name": "2026", "start": "2025-12", "end": "2026-11"})
    assert resp.status_code == 400
    assert "already a season called 2026" in resp.text
    assert len(_seasons(db)) == 1


def test_only_admins_manage_seasons(login, db):
    _add_season(db, "2025", (2025, 1), (2025, 12))
    bob = login("bob")
    resp = bob.post("/admin/deadpool/seasons", data={"name": "x", "start": "2026-01", "end": "2026-12"})
    assert resp.status_code == 302 and resp.headers["location"] == "/"
    season_id = db.execute("SELECT id FROM deadpool_season").fetchone()[0]
    bob.post(f"/admin/deadpool/seasons/{season_id}", data={"action": "delete"})
    assert _seasons(db) == [("2025", 2025, 1, 2025, 12)]



def _text(html):
    return re.sub(r"\s+", " ", html)


def test_leader_banner(history):
    c, _ = history
    page = _text(c.get("/deadpool/history").text)
    # 2025: alice won January and December, bob and carl one month each
    assert "<strong>alice</strong> is on top with 2 wins." in page
    assert 'src="/static/img/bernt-trophy.svg"' in page


def test_leader_banner_ties_go_to_the_closest(history):
    c, _ = history
    # November-December 2025: carl and alice one win each; carl was 1 off in total, alice 2
    page = _text(c.get("/deadpool/history?from=2025-11&to=2025-12").text)
    assert "<strong>carl</strong> is on top with 1 win." in page


def test_no_leader_banner_without_winners(login):
    assert "is on top" not in login().get("/deadpool/history").text


def test_winners_get_the_bernt_trophy(history):
    c, _ = history
    guesses = _section(c.get("/deadpool/history").text, "<h2>All guesses", "</table>")
    assert guesses.count('class="trophy"') == 4
    assert "&#127942;" not in guesses
    assert 'class="trophy"' in c.get("/deadpool").text


def test_history_months_are_picked_from_dropdowns(history):
    c, _ = history
    page = c.get("/deadpool/history?from=2024-12&to=2025-06").text
    assert 'type="month"' not in page
    assert '<option value="2024-12" selected>December 2024</option>' in page
    assert '<option value="2025-06" selected>June 2025</option>' in page


def test_admin_season_months_are_dropdowns_reaching_back_to_old_seasons(login, db):
    _add_season(db, "Old", (2019, 12), (2020, 11))
    page = login("alice", admin=True).get("/admin/deadpool").text
    seasons = _section(page, 'id="seasons"', "</section>")
    assert 'type="month"' not in seasons
    assert '<option value="2019-12" selected>December 2019</option>' in seasons
    assert '<option value="2020-11" selected>November 2020</option>' in seasons
    assert seasons.count("Pick a month") == 2
