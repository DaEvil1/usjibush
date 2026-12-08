import re

import pytest

# (reviewer, place id, date, burger, ratings: bun patty toppings fries taste place value x, remark)
# Holy Cow = 3, Bien Snackbar = 1, Royal Burger = 2
REVIEWS = [
    ("alice", 3, "2025-01-10", "Holy Moly", (4, 5, 4, 3, 5, 4, 3, 1), "soft brioche"),     # 3.63
    ("bob", 1, "2025-03-01", "Bien Classic", (5, 5, 5, None, 5, 5, 4, 1), "great bun"),  # 4.29
    ("carl", 2, "2025-02-01", "Royal Mess", (2, 2, 3, 1, 2, 3, 2, 0), None),              # 1.88
    ("bob", 3, "2024-12-24", "Holy Xmas", (3, 3, 3, 2, 3, 3, 3, 0), "pickles!"),          # 2.50
]


@pytest.fixture
def seeded(login, make_user, db):
    c = login("alice")
    make_user("bob")
    make_user("carl")
    for user, place, date, burger, r, remark in REVIEWS:
        db.execute(
            "INSERT INTO burger_review (user_id, burger_location_id, date, burger_name, bun_rating, bun_remarks, "
            "patty_rating, toppings_rating, fries_rating, taste_total_rating, location_rating, value_rating, "
            'x_factor_rating) VALUES ((SELECT id FROM "user" WHERE username = %s), %s, %s, %s, %s, %s, '
            "%s, %s, %s, %s, %s, %s, %s)",
            (user, place, date, burger, r[0], remark, *r[1:]))
    return c


def _burgers(page: str) -> list:
    """Burger names in the reviews table, in order."""
    table = page[page.index('class="data-table reviews-table"'):]
    return re.findall(r'<td class="burger">\s*<a href="/burger_review/\d+">([^<]+)</a>', table)


def test_default_is_newest_first(seeded):
    page = seeded.get("/burger_reviews").text
    assert _burgers(page) == ["Bien Classic", "Royal Mess", "Holy Moly", "Holy Xmas"]
    assert "Showing 4 of 4 reviews" in page


@pytest.mark.parametrize("query,expected", [
    ("sort=overall&dir=desc", ["Bien Classic", "Holy Moly", "Holy Xmas", "Royal Mess"]),
    ("sort=overall&dir=asc", ["Royal Mess", "Holy Xmas", "Holy Moly", "Bien Classic"]),
    ("sort=burger&dir=asc", ["Bien Classic", "Holy Moly", "Holy Xmas", "Royal Mess"]),
    ("sort=reviewer&dir=desc", ["Royal Mess", "Bien Classic", "Holy Xmas", "Holy Moly"]),
    ("sort=date&dir=asc", ["Holy Xmas", "Holy Moly", "Royal Mess", "Bien Classic"]),
    # unrated fries always last, whatever the direction
    ("sort=fries&dir=desc", ["Holy Moly", "Holy Xmas", "Royal Mess", "Bien Classic"]),
    ("sort=fries&dir=asc", ["Royal Mess", "Holy Xmas", "Holy Moly", "Bien Classic"]),
    # unknown values fall back to the default
    ("sort=nonsense&dir=sideways", ["Bien Classic", "Royal Mess", "Holy Moly", "Holy Xmas"]),
])
def test_sorting(seeded, query, expected):
    assert _burgers(seeded.get(f"/burger_reviews?{query}").text) == expected


@pytest.mark.parametrize("query,expected", [
    ("place=Holy+Cow", ["Holy Moly", "Holy Xmas"]),
    ("reviewer=bob", ["Bien Classic", "Holy Xmas"]),
    ("q=brioche", ["Holy Moly"]),
    ("q=PICKLES", ["Holy Xmas"]),
    ("q=royal", ["Royal Mess"]),
    ("min=3.5", ["Bien Classic", "Holy Moly"]),
    ("min=abc", ["Bien Classic", "Royal Mess", "Holy Moly", "Holy Xmas"]),
    ("place=Holy+Cow&reviewer=bob", ["Holy Xmas"]),
    ("place=Holy+Cow&min=4.5", []),
])
def test_filters(seeded, query, expected):
    page = seeded.get(f"/burger_reviews?{query}").text
    if expected:
        assert _burgers(page) == expected
    else:
        assert "No reviews match." in page
    assert f"Showing {len(expected)} of 4 reviews" in page


def test_filter_form_and_sort_links_keep_state(seeded):
    page = seeded.get("/burger_reviews?place=Holy+Cow&sort=overall&dir=desc").text
    assert '<option value="Holy Cow" selected>Holy Cow</option>' in page
    assert 'href="/burger_reviews?place=Holy+Cow&amp;sort=overall&amp;dir=asc"' in page  # toggles direction
    assert 'href="/burger_reviews?place=Holy+Cow&amp;sort=burger&amp;dir=asc"' in page
    assert 'aria-sort="descending"' in page
    assert 'name="sort" value="overall"' in page  # filtering again keeps the sort
    assert 'href="/burger_reviews">Reset</a>' in page


def test_ranking_by_average(seeded):
    page = seeded.get("/burger_reviews").text
    ranking = page[page.index("Ranking"):page.index('class="filters"')]
    places = re.findall(r"<td>([^<]+)</td>\s*<td class=\"num\"><span class=\"score", ranking)
    assert places == ["Bien Snackbar", "Holy Cow", "Royal Burger"]
    assert ">3.06</span>" in ranking  # Holy Cow: (3.625 + 2.5) / 2, rounded
    assert ">Holy Moly</a>" in ranking  # best burger at Holy Cow


def test_ranking_follows_the_filter(seeded):
    page = seeded.get("/burger_reviews?reviewer=bob").text
    ranking = page[page.index("Ranking"):page.index('class="filters"')]
    assert "(filtered)" in ranking
    assert "Royal Burger" not in ranking


def test_remarks_are_expandable(seeded):
    page = seeded.get("/burger_reviews").text
    assert "<summary>Remarks</summary>" in page
    assert "<dt>Bun</dt><dd>soft brioche</dd>" in page


def test_overview_escapes_html(seeded, db):
    db.execute("UPDATE burger_review SET burger_name = '<b>bold</b>', bun_remarks = '<script>x()</script>'")
    page = seeded.get("/burger_reviews?q=bold").text
    assert "<script>x()</script>" not in page and "<b>bold</b>" not in page
    assert "&lt;b&gt;bold&lt;/b&gt;" in page


def test_empty_overview(login):
    page = login().get("/burger_reviews").text
    assert "Showing 0 of 0 reviews" in page
    assert "Ranking" not in page
