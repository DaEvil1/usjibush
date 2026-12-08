"""Filtering, sorting and summarising burger reviews for the /burger_reviews overview."""
from urllib.parse import urlencode

# key in the URL -> (column title, field in the review row)
COLUMNS = {
    "date": ("Date", "date"),
    "burger": ("Burger", "burger_name"),
    "place": ("Place", "location"),
    "reviewer": ("Reviewer", "username"),
    "overall": ("Overall", "overall_rating"),
    "bun": ("Bun", "bun_rating"),
    "patty": ("Patty", "patty_rating"),
    "toppings": ("Toppings", "toppings_rating"),
    "fries": ("Fries", "fries_rating"),
    "taste": ("Taste", "taste_total_rating"),
    "place_rating": ("Location", "location_rating"),
    "value": ("Value", "value_rating"),
    "x_factor": ("X", "x_factor_rating"),
}
TEXT_COLUMNS = {"burger", "place", "reviewer"}
DEFAULT_SORT = "date"

REMARK_FIELDS = [
    ("Bun", "bun_remarks"), ("Patty", "patty_remarks"), ("Toppings", "toppings_remarks"),
    ("Fries", "fries_remarks"), ("Taste", "taste_total_remarks"), ("Location", "location_remarks"),
    ("Value", "value_remarks"), ("X-factor", "x_factor_remarks"), ("Overall", "overall_remarks"),
]
MIN_RATING_OPTIONS = ["1", "2", "3", "3.5", "4", "4.5"]


def _arg(args, name):
    value = args.get(name)
    return value.strip() if value and value.strip() else None


def _matches(review, place, reviewer, text, min_rating):
    if place and review["location"] != place:
        return False
    if reviewer and review["username"] != reviewer:
        return False
    if min_rating is not None and (review["overall_rating"] or 0) < min_rating:
        return False
    if text:
        haystack = " ".join(str(review.get(f) or "") for f in
                            ["burger_name", "location", "username"] + [f for _, f in REMARK_FIELDS])
        if text.lower() not in haystack.lower():
            return False
    return True


def _sorted(reviews, sort, descending):
    field = COLUMNS[sort][1]

    def key(review):
        value = review.get(field)
        if isinstance(value, str):
            value = value.lower()
        return value

    present = [r for r in reviews if r.get(field) is not None]
    missing = [r for r in reviews if r.get(field) is None]
    # stable tie-breaker: newest first
    present.sort(key=lambda r: (r["date"], r["id"]), reverse=True)
    present.sort(key=key, reverse=descending)
    return present + missing  # unrated (e.g. fries) always last


def leaderboard(reviews):
    places: dict = {}
    for r in reviews:
        places.setdefault(r["location"], []).append(r)
    rows = []
    for place, place_reviews in places.items():
        best = max(place_reviews, key=lambda r: r["overall_rating"])
        rows.append({
            "place": place,
            "review_count": len(place_reviews),
            "average": round(sum(r["overall_rating"] for r in place_reviews) / len(place_reviews), 2),
            "best_burger": best["burger_name"],
            "best_review_id": best["id"],
        })
    rows.sort(key=lambda row: (-row["average"], row["place"]))
    return rows


def score_class(score):
    if score is None:
        return ""
    if score >= 4:
        return "score-high"
    if score >= 3:
        return "score-mid"
    return "score-low"


def build(reviews: list, args) -> dict:
    place = _arg(args, "place")
    reviewer = _arg(args, "reviewer")
    text = _arg(args, "q")
    min_raw = _arg(args, "min")
    try:
        min_rating = float(min_raw) if min_raw else None
    except ValueError:
        min_rating, min_raw = None, None
    sort = _arg(args, "sort")
    if sort not in COLUMNS:
        sort = DEFAULT_SORT
    default_dir = "asc" if sort in TEXT_COLUMNS else "desc"
    direction = _arg(args, "dir")
    if direction not in ("asc", "desc"):
        direction = default_dir

    shown = _sorted([r for r in reviews if _matches(r, place, reviewer, text, min_rating)], sort, direction == "desc")

    filters = {"place": place, "reviewer": reviewer, "q": text, "min": min_raw}
    columns = []
    for key, (title, _) in COLUMNS.items():
        if key == sort:
            next_dir = "asc" if direction == "desc" else "desc"
        else:
            next_dir = "asc" if key in TEXT_COLUMNS else "desc"
        query = {k: v for k, v in filters.items() if v}
        query.update(sort=key, dir=next_dir)
        columns.append({
            "key": key,
            "title": title,
            "url": "/burger_reviews?" + urlencode(query),
            "active": key == sort,
            "direction": direction if key == sort else None,
        })

    for r in shown:
        r["score_class"] = score_class(r["overall_rating"])
        r["remarks"] = [(label, r[f]) for label, f in REMARK_FIELDS if r.get(f)]

    return {
        "reviews": shown,
        "total": len(reviews),
        "columns": columns,
        "filters": filters,
        "places": sorted({r["location"] for r in reviews}),
        "reviewers": sorted({r["username"] for r in reviews}),
        "min_rating_options": MIN_RATING_OPTIONS,
        "leaderboard": leaderboard(shown),
        "is_filtered": any(filters.values()),
    }
