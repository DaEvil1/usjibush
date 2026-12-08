"""Deadpool history: past results for a season or a range of months, with standings.

Only settled months (months with a result) count. The range is, in order of precedence:
custom from/to months, a chosen season, "all" for all time, or by default the newest
season that contains the latest settled month (all time if there is none).
"""
from urllib.parse import urlencode

from deadpool import month_key, month_label, month_options, parse_month_key

# key -> (title, default direction, is text)
STANDINGS_COLUMNS = {
    "player": ("Player", "asc", True),
    "months": ("Months", "desc", False),
    "wins": ("Wins", "desc", False),
    "exact": ("Exact", "desc", False),
    "total_off": ("Total off", "asc", False),
    "avg_off": ("Avg off", "asc", False),
    "late": ("Late", "asc", False),
}
GUESS_COLUMNS = {
    "month": ("Month", "desc", False),
    "player": ("Player", "asc", True),
    "guess": ("Guess", "desc", False),
    "result": ("Result", "desc", False),
    "off": ("Off by", "asc", False),
    "winner": ("Winner", "desc", False),
    "late": ("Late", "desc", False),
}


def _arg(args, name):
    value = args.get(name)
    return value.strip() if value and value.strip() else None


def _month_arg(args, name):
    try:
        return parse_month_key(_arg(args, name)) if _arg(args, name) else None
    except ValueError:
        return None


def _sort_state(args, sort_param, dir_param, columns, default):
    sort = _arg(args, sort_param)
    if sort not in columns:
        sort = default
    direction = _arg(args, dir_param)
    if direction not in ("asc", "desc"):
        direction = columns[sort][1]
    return sort, direction


def _sorted(rows, field_for, sort, direction, tie_break):
    rows = sorted(rows, key=tie_break)
    return sorted(rows, key=lambda r: field_for(r, sort), reverse=direction == "desc")


def _header_links(columns, sort, direction, base_query, sort_param, dir_param):
    links = []
    for key, (title, default_dir, _) in columns.items():
        if key == sort:
            next_dir = "asc" if direction == "desc" else "desc"
        else:
            next_dir = default_dir
        query = {**base_query, sort_param: key, dir_param: next_dir}
        links.append({
            "key": key,
            "title": title,
            "url": "/deadpool/history?" + urlencode(query),
            "active": key == sort,
            "direction": direction if key == sort else None,
        })
    return links


def _choose_range(args, seasons, settled):
    """Returns (start, end, selected, label); start/end None means open-ended."""
    start, end = _month_arg(args, "from"), _month_arg(args, "to")
    if start or end:
        if start and end and end < start:
            start, end = end, start
        label = f"{month_label(start) if start else 'the start'} – {month_label(end) if end else 'now'}"
        return start, end, "custom", label
    season_arg = _arg(args, "season")
    if season_arg == "all":
        return None, None, "all", "All time"
    chosen = next((s for s in seasons if str(s["id"]) == season_arg), None)
    if chosen is None and season_arg is None and settled:
        latest = max(settled)
        chosen = next((s for s in seasons if s["start"] <= latest <= s["end"]), None)
    if chosen is None:
        return None, None, "all", "All time"
    return chosen["start"], chosen["end"], str(chosen["id"]), chosen["label"]


def build(guesses: dict, results: dict, seasons: list, args) -> dict:
    all_settled = sorted(results)
    start, end, selected, range_label = _choose_range(args, seasons, all_settled)
    months = [ym for ym in all_settled if (start is None or ym >= start) and (end is None or ym <= end)]
    player = _arg(args, "player")

    rows = []
    month_summaries = []
    for ym in sorted(months, reverse=True):
        result = results[ym]
        month_rows = []
        for g in guesses.get(ym, []):
            month_rows.append({
                "ym": ym,
                "key": month_key(ym),
                "label": month_label(ym),
                "player": g["username"],
                "guess": g["amount"],
                "result": result,
                "off": abs(g["amount"] - result),
                "winner": bool(g["is_winner"]),
                "late": bool(g["late"]),
            })
        rows.extend(month_rows)
        month_summaries.append({
            "key": month_key(ym),
            "label": month_label(ym),
            "result": result,
            "guess_count": len(month_rows),
            "winners": sorted(r["player"] for r in month_rows if r["winner"]),
            "best_off": min((r["off"] for r in month_rows), default=None),
        })

    # standings over everyone in the range
    players: dict = {}
    for r in rows:
        p = players.setdefault(r["player"], {"player": r["player"], "months": 0, "wins": 0, "exact": 0,
                                             "total_off": 0, "late": 0})
        p["months"] += 1
        p["wins"] += r["winner"]
        p["exact"] += r["off"] == 0
        p["total_off"] += r["off"]
        p["late"] += r["late"]
    for p in players.values():
        p["avg_off"] = round(p["total_off"] / p["months"], 2)

    # whoever has the most wins, the fewest total off among them breaking ties
    most_wins = max((p["wins"] for p in players.values()), default=0)
    top = [p for p in players.values() if p["wins"] == most_wins and most_wins > 0]
    fewest_off = min((p["total_off"] for p in top), default=0)
    leaders = sorted((p["player"] for p in top if p["total_off"] == fewest_off), key=str.lower)

    sort, direction = _sort_state(args, "sort", "dir", STANDINGS_COLUMNS, "wins")
    standings = _sorted(
        players.values(),
        lambda p, key: p[key].lower() if key == "player" else p[key],
        sort, direction,
        # default order for ties: more wins, then closer overall, then name
        tie_break=lambda p: (-p["wins"], p["total_off"], p["player"].lower()),
    )

    gsort, gdir = _sort_state(args, "gsort", "gdir", GUESS_COLUMNS, "month")
    guess_rows = [r for r in rows if player is None or r["player"] == player]
    guess_rows = _sorted(
        guess_rows,
        lambda r, key: r["ym"] if key == "month" else (r["player"].lower() if key == "player" else r[key]),
        gsort, gdir,
        tie_break=lambda r: (tuple(-x for x in r["ym"]), r["off"], r["player"].lower()),
    )

    filters = {
        "season": selected if selected not in ("custom",) else None,
        "from": month_key(start) if selected == "custom" and start else None,
        "to": month_key(end) if selected == "custom" and end else None,
        "player": player,
    }
    filter_query = {k: v for k, v in filters.items() if v}
    standings_links = _header_links(STANDINGS_COLUMNS, sort, direction,
                                    {**filter_query, "gsort": gsort, "gdir": gdir}, "sort", "dir")
    guess_links = _header_links(GUESS_COLUMNS, gsort, gdir,
                                {**filter_query, "sort": sort, "dir": direction}, "gsort", "gdir")

    return {
        "range_label": range_label,
        "selected_season": selected,
        "season_options": [{"value": str(s["id"]), "label": s["label"]} for s in seasons],
        "filters": filters,
        "sort_state": {"sort": sort, "dir": direction, "gsort": gsort, "gdir": gdir},
        "players": sorted({g["username"] for month in guesses.values() for g in month}, key=str.lower),
        "standings": standings,
        "leaders": leaders,
        "month_options": month_options([*guesses, *results, *(s["start"] for s in seasons), *(s["end"] for s in seasons)]),
        "leader_wins": most_wins,
        "standings_columns": standings_links,
        "months": month_summaries,
        "guesses": guess_rows,
        "guess_columns": guess_links,
        "totals": {"months": len(months), "guesses": len(rows)},
        "is_filtered": bool(filter_query),
    }
