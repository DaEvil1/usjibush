"""Deadpool: monthly guesses, late guesses, results and winners.

Months are stored as an English month name plus a year. In Python a month is a
(year, month_number) tuple, and in forms and URLs it is the key "YYYY-MM".

Rules:
- The normal guess is for next month. A guess counts as late when it was
  (last) submitted after its month began.
- A player who missed last month can add one late guess for it, as long as they
  have no guess for it yet and it has no result. Late guesses can't be changed.
- When the admin saves a result, the suggested winners are the on-time guesses
  closest to it (ties share the win); if nobody guessed on time, all guesses are
  considered. The admin can then tick or untick winners freely.
- Seasons are named ranges of months (e.g. January-December, or December of the
  year before to November) that the history page sums up.
"""
import calendar, datetime

import psycopg

SETTLED_MONTHS_SHOWN = 12
ADMIN_SETTLED_MONTHS_SHOWN = 6

ALL_GUESSES_SQL = """
SELECT
d.id,
u.username,
d.year,
EXTRACT(MONTH FROM to_date(d.month, 'FMMonth'))::int AS month_number,
d.amount,
d.is_winner,
d.submitted_at,
COALESCE(d.submitted_at >= to_date(d.month || ' ' || d.year, 'FMMonth YYYY'), false) AS late
FROM deadpool d
JOIN "user" u ON u.id = d.user_id
ORDER BY d.amount, u.username
"""

ALL_RESULTS_SQL = """
SELECT year, EXTRACT(MONTH FROM to_date(month, 'FMMonth'))::int AS month_number, amount
FROM deadpool_result
"""

FIND_GUESS_SQL = """
SELECT d.id FROM deadpool d
WHERE d.user_id = (SELECT id FROM "user" WHERE username = %(username)s)
AND d.month = %(month)s AND d.year = %(year)s
"""

UPDATE_GUESS_SQL = """
UPDATE deadpool SET amount = %(amount)s, submitted_at = now()
WHERE id = %(id)s
"""

ADD_GUESS_SQL = """
INSERT INTO deadpool (user_id, month, year, amount, submitted_at)
VALUES ((SELECT id FROM "user" WHERE username = %(username)s), %(month)s, %(year)s, %(amount)s, now())
"""

FIND_RESULT_SQL = """
SELECT id FROM deadpool_result WHERE month = %(month)s AND year = %(year)s
"""

UPDATE_RESULT_SQL = """
UPDATE deadpool_result SET amount = %(amount)s WHERE month = %(month)s AND year = %(year)s
"""

ADD_RESULT_SQL = """
INSERT INTO deadpool_result (month, year, amount) VALUES (%(month)s, %(year)s, %(amount)s)
"""

SET_WINNERS_SQL = """
UPDATE deadpool SET is_winner = (id = ANY(%(ids)s))
WHERE month = %(month)s AND year = %(year)s
"""


LIST_SEASONS_SQL = """
SELECT id, name, start_year, start_month, end_year, end_month
FROM deadpool_season
ORDER BY start_year DESC, start_month DESC, name
"""

ADD_SEASON_SQL = """
INSERT INTO deadpool_season (name, start_year, start_month, end_year, end_month)
VALUES (%(name)s, %(start_year)s, %(start_month)s, %(end_year)s, %(end_month)s)
"""

UPDATE_SEASON_SQL = """
UPDATE deadpool_season
SET name = %(name)s, start_year = %(start_year)s, start_month = %(start_month)s,
    end_year = %(end_year)s, end_month = %(end_month)s
WHERE id = %(id)s
"""

DELETE_SEASON_SQL = """
DELETE FROM deadpool_season WHERE id = %(id)s
"""

# --- months -------------------------------------------------------------------

def add_months(ym: tuple, n: int) -> tuple:
    index = ym[0] * 12 + (ym[1] - 1) + n
    return index // 12, index % 12 + 1


def month_key(ym: tuple) -> str:
    return f"{ym[0]:04d}-{ym[1]:02d}"


def parse_month_key(key) -> tuple:
    try:
        year, month = (int(part) for part in str(key).split("-"))
    except ValueError:
        raise ValueError("Invalid month")
    if not 1 <= month <= 12:
        raise ValueError("Invalid month")
    return year, month


def month_name(ym: tuple) -> str:
    return calendar.month_name[ym[1]]


def month_label(ym: tuple) -> str:
    return f"{month_name(ym)} {ym[0]}"


def current_month() -> tuple:
    today = datetime.date.today()
    return today.year, today.month


def month_options(months=()) -> list:
    """Months to pick from in a dropdown, newest first: from the earliest of the given
    months (and at least three years back) to a year ahead."""
    current = current_month()
    first = min([(current[0] - 3, 1), *months])
    ym, last, options = add_months(current, 12), first, []
    while ym >= last:
        options.append({"key": month_key(ym), "label": month_label(ym)})
        ym = add_months(ym, -1)
    return options


def parse_amount(value) -> int:
    try:
        amount = int(str(value).strip())
    except ValueError:
        raise ValueError("The amount must be a whole number")
    if amount < 0:
        raise ValueError("The amount cannot be negative")
    return amount


def suggest_winner_ids(guesses: list, result: int) -> list:
    if result is None or not guesses:
        return []
    eligible = [g for g in guesses if not g["late"]] or guesses
    best = min(abs(g["amount"] - result) for g in eligible)
    return [g["id"] for g in eligible if abs(g["amount"] - result) == best]


class Deadpool:

    def __init__(self, db_adapter):
        self.db = db_adapter

    async def _load(self):
        """All guesses grouped by month, and all results."""
        guesses: dict = {}
        for g in await self.db.fetchall(ALL_GUESSES_SQL):
            g["submitted_at"] = g["submitted_at"].strftime("%Y-%m-%d %H:%M") if g["submitted_at"] else None
            guesses.setdefault((g["year"], g["month_number"]), []).append(g)
        results = {(r["year"], r["month_number"]): r["amount"] for r in await self.db.fetchall(ALL_RESULTS_SQL)}
        return guesses, results

    async def load(self):
        """(guesses by month, results by month) for the history page."""
        return await self._load()

    def _month(self, ym, guesses, results) -> dict:
        month_guesses = guesses.get(ym, [])
        result = results.get(ym)
        suggested = set(suggest_winner_ids(month_guesses, result))
        rows = []
        for g in month_guesses:
            rows.append({
                **g,
                "difference": abs(g["amount"] - result) if result is not None else None,
                "suggested": g["id"] in suggested,
            })
        if result is not None:
            rows.sort(key=lambda g: (g["difference"], g["username"]))
        return {
            "key": month_key(ym),
            "label": month_label(ym),
            "result": result,
            "guesses": rows,
        }

    # --- players ---------------------------------------------------------------

    @staticmethod
    def _own_guess(guesses, ym, username):
        return next((g for g in guesses.get(ym, []) if g["username"] == username), None)

    def _late_month_open(self, guesses, results, username) -> bool:
        previous = add_months(current_month(), -1)
        return previous not in results and self._own_guess(guesses, previous, username) is None

    async def player_page(self, username: str) -> dict:
        guesses, results = await self._load()
        current = current_month()
        next_month = add_months(current, 1)
        previous = add_months(current, -1)
        settled = sorted((ym for ym in results if ym < current), reverse=True)[:SETTLED_MONTHS_SHOWN]
        return {
            "next_month": {"key": month_key(next_month), "label": month_label(next_month),
                           "name": month_name(next_month), "guess": self._own_guess(guesses, next_month, username)},
            "late_month": ({"key": month_key(previous), "label": month_label(previous)}
                           if self._late_month_open(guesses, results, username) else None),
            "settled_months": [self._month(ym, guesses, results) for ym in settled],
        }

    async def submit_guess(self, username: str, key, amount) -> tuple:
        amount = parse_amount(amount)
        ym = parse_month_key(key)
        guesses, results = await self._load()
        current = current_month()
        params = {"username": username, "month": month_name(ym), "year": ym[0], "amount": amount}
        if ym == add_months(current, 1):
            existing = await self.db.fetchone(FIND_GUESS_SQL, params)
            if existing:
                await self.db.execute(UPDATE_GUESS_SQL, {**params, "id": existing[0]["id"]})
            else:
                await self.db.execute(ADD_GUESS_SQL, params)
            return ym
        if ym != add_months(current, -1):
            raise ValueError(f"You can't guess for {month_label(ym)}")
        if ym in results:
            raise ValueError(f"{month_label(ym)} already has a result")
        if self._own_guess(guesses, ym, username):
            raise ValueError(f"You already have a guess for {month_label(ym)}")
        await self.db.execute(ADD_GUESS_SQL, params)
        return ym

    # --- seasons ---------------------------------------------------------------

    async def seasons(self) -> list:
        rows = await self.db.fetchall(LIST_SEASONS_SQL)
        seasons = []
        for r in rows:
            start, end = (r["start_year"], r["start_month"]), (r["end_year"], r["end_month"])
            seasons.append({
                "id": r["id"],
                "name": r["name"],
                "start": start,
                "end": end,
                "start_key": month_key(start),
                "end_key": month_key(end),
                "label": f"{r['name']} ({month_label(start)} – {month_label(end)})",
            })
        return seasons

    @staticmethod
    def _season_params(name, start_key, end_key) -> dict:
        name = (name or "").strip()
        if not name:
            raise ValueError("The season needs a name")
        start, end = parse_month_key(start_key), parse_month_key(end_key)
        if end < start:
            raise ValueError("The season can't end before it starts")
        return {"name": name, "start_year": start[0], "start_month": start[1],
                "end_year": end[0], "end_month": end[1]}

    async def save_season(self, season_id, name, start_key, end_key) -> None:
        params = self._season_params(name, start_key, end_key)
        try:
            if season_id is None:
                await self.db.execute(ADD_SEASON_SQL, params)
            else:
                await self.db.execute(UPDATE_SEASON_SQL, {**params, "id": season_id})
        except psycopg.errors.UniqueViolation:
            raise ValueError(f"There is already a season called {params['name']}")

    async def delete_season(self, season_id: int) -> None:
        await self.db.execute(DELETE_SEASON_SQL, {"id": season_id})

    # --- admin -----------------------------------------------------------------

    async def admin_page(self) -> dict:
        guesses, results = await self._load()
        current = current_month()
        previous = add_months(current, -1)
        awaiting = {ym for ym in guesses if ym < current and ym not in results}
        if previous not in results:
            awaiting.add(previous)
        settled = sorted((ym for ym in results), reverse=True)[:ADMIN_SETTLED_MONTHS_SHOWN]
        in_progress = [current, add_months(current, 1)]
        seasons = await self.seasons()
        return {
            "seasons": seasons,
            "month_options": month_options([*guesses, *results,
                                            *(parse_month_key(s[k]) for s in seasons for k in ("start_key", "end_key"))]),
            "awaiting": [self._month(ym, guesses, results) for ym in sorted(awaiting, reverse=True)],
            "in_progress": [self._month(ym, guesses, results) for ym in in_progress],
            "settled": [self._month(ym, guesses, results) for ym in settled],
        }

    async def set_result(self, key, amount) -> tuple:
        """Save the result for a finished month and mark the suggested winners."""
        amount = parse_amount(amount)
        ym = parse_month_key(key)
        if ym >= current_month():
            raise ValueError(f"{month_label(ym)} is not over yet")
        params = {"month": month_name(ym), "year": ym[0], "amount": amount}
        if await self.db.fetchone(FIND_RESULT_SQL, params):
            await self.db.execute(UPDATE_RESULT_SQL, params)
        else:
            await self.db.execute(ADD_RESULT_SQL, params)
        guesses, results = await self._load()
        winner_ids = suggest_winner_ids(guesses.get(ym, []), results[ym])
        await self.db.execute(SET_WINNERS_SQL, {**params, "ids": winner_ids})
        return ym

    async def set_winners(self, key, guess_ids: list) -> tuple:
        ym = parse_month_key(key)
        guesses, results = await self._load()
        if ym not in results:
            raise ValueError(f"Save a result for {month_label(ym)} first")
        valid_ids = {g["id"] for g in guesses.get(ym, [])}
        try:
            ids = [int(i) for i in guess_ids]
        except ValueError:
            raise ValueError("Invalid guess")
        if not set(ids) <= valid_ids:
            raise ValueError("Invalid guess")
        await self.db.execute(SET_WINNERS_SQL, {"month": month_name(ym), "year": ym[0], "ids": ids})
        return ym
