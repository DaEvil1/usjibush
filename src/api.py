"""Read-only JSON API, meant for scripts and the Usjibush MCP server.

Every request needs ``Authorization: Bearer <token>``, where the token is one of
the comma-separated values in the ``API_TOKENS`` environment variable. When
``API_TOKENS`` is empty the API is switched off.
"""
import functools, hmac, json, os

from sanic import Blueprint, response
from sanic.request import Request

import sql_templates

api = Blueprint("api", url_prefix="/api")

_dumps = functools.partial(json.dumps, default=str, ensure_ascii=False)

MAX_LIMIT = 500


def _json(data, status: int = 200):
    return response.json(data, status=status, dumps=_dumps)


def _configured_tokens() -> list:
    return [t.strip() for t in os.getenv("API_TOKENS", "").split(",") if t.strip()]


@api.on_request
async def require_token(request: Request):
    tokens = _configured_tokens()
    if not tokens:
        return _json({"error": "API is disabled (API_TOKENS is not set)"}, status=503)
    header = request.headers.get("authorization", "")
    scheme, _, supplied = header.partition(" ")
    if scheme.lower() != "bearer" or not supplied:
        return _json({"error": "Missing bearer token"}, status=401)
    if not any(hmac.compare_digest(supplied.strip().encode(), t.encode()) for t in tokens):
        return _json({"error": "Invalid token"}, status=401)


def _arg(request: Request, name: str):
    value = request.args.get(name)
    return value.strip() if value and value.strip() else None


def _int_arg(request: Request, name: str, default=None):
    value = _arg(request, name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"'{name}' must be an integer")


@api.exception(ValueError)
async def bad_request(request: Request, exception: ValueError):
    return _json({"error": str(exception)}, status=400)


@api.get("/")
async def index(request: Request):
    return _json({
        "endpoints": {
            "GET /api/locations": "Burger locations with review count and average overall rating",
            "GET /api/reviews": "Burger reviews; query: location (name or id), user, search (text in name/remarks), limit",
            "GET /api/reviews/<id>": "One burger review",
            "GET /api/users": "Users with their review and deadpool stats",
            "GET /api/deadpool": "Deadpool results and guesses per settled month; query: year",
        }
    })


@api.get("/locations")
async def locations(request: Request):
    db = request.app.ctx.db_adapter
    return _json(await db.fetchall(sql_templates.API_BURGER_LOCATIONS_SQL))


async def _reviews(request: Request, **filters):
    params = {"id": None, "location": None, "username": None, "search": None, "limit": 100}
    params.update(filters)
    return await request.app.ctx.db_adapter.fetchall(sql_templates.API_BURGER_REVIEWS_SQL, params)


@api.get("/reviews")
async def reviews(request: Request):
    limit = max(1, min(_int_arg(request, "limit", 100), MAX_LIMIT))
    return _json(await _reviews(
        request,
        location=_arg(request, "location"),
        username=_arg(request, "user"),
        search=_arg(request, "search"),
        limit=limit,
    ))


@api.get("/reviews/<review_id:int>")
async def review(request: Request, review_id: int):
    found = await _reviews(request, id=review_id, limit=1)
    if not found:
        return _json({"error": f"No review with id {review_id}"}, status=404)
    return _json(found[0])


@api.get("/users")
async def users(request: Request):
    return _json(await request.app.ctx.db_adapter.fetchall(sql_templates.API_USERS_SQL))


@api.get("/deadpool")
async def deadpool(request: Request):
    db = request.app.ctx.db_adapter
    rows = await db.fetchall(sql_templates.API_DEADPOOL_RESULTS_SQL, {"year": _int_arg(request, "year")})
    months: dict = {}
    for row in rows:
        key = (row["year"], row["month"])
        if key not in months:
            months[key] = {
                "month": row["month"],
                "year": row["year"],
                "result_amount": row["result_amount"],
                "guesses": [],
            }
        if row["username"] is not None:
            months[key]["guesses"].append({
                "username": row["username"],
                "amount": row["guess_amount"],
                "is_winner": row["is_winner"],
            })
    open_round = await db.fetchone(sql_templates.API_DEADPOOL_OPEN_ROUND_SQL)
    return _json({
        "settled_months": list(months.values()),
        "open_round": open_round[0] if open_round else None,
    })
