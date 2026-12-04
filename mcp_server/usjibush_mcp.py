"""MCP server that looks things up in Usjibush through its read-only /api.

Configuration (environment variables):
    USJIBUSH_URL        Base URL of the site, e.g. https://usjibush.example.com
    USJIBUSH_API_TOKEN  One of the tokens in the server's API_TOKENS
"""
import json
import os

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    "usjibush",
    instructions=(
        "Usjibush is a private site for a group of friends. It holds burger reviews "
        "(each user rates a burger place on bun, patty, toppings, fries, taste, location, "
        "value 1-5 and x-factor 0-1; overall_rating is their average) and the monthly "
        "'deadpool' guessing game (users guess an amount for next month; an admin enters "
        "the real amount after the month ends and winners are marked). All tools are read-only."
    ),
)


def _get(path: str, params: dict | None = None):
    base_url = os.environ.get("USJIBUSH_URL", "").rstrip("/")
    token = os.environ.get("USJIBUSH_API_TOKEN", "")
    if not base_url or not token:
        raise RuntimeError("Set USJIBUSH_URL and USJIBUSH_API_TOKEN for the usjibush MCP server")
    params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}
    resp = httpx.get(
        f"{base_url}/api{path}",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=20,
    )
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("error", resp.text)
        except ValueError:
            detail = resp.text
        raise RuntimeError(f"Usjibush API {resp.status_code}: {detail}")
    return resp.json()


def _text(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1)


@mcp.tool()
def list_burger_locations() -> str:
    """List burger places, ranked by average overall rating, with review count and last review date."""
    return _text(_get("/locations"))


@mcp.tool()
def search_burger_reviews(
    location: str | None = None,
    user: str | None = None,
    search: str | None = None,
    limit: int = 100,
) -> str:
    """Find burger reviews, newest first.

    Args:
        location: Burger place name (partial, case-insensitive) or its id.
        user: Exact username of the reviewer (case-insensitive).
        search: Text to look for in the burger name and all remarks.
        limit: Max number of reviews (1-500).
    """
    return _text(_get("/reviews", {"location": location, "user": user, "search": search, "limit": limit}))


@mcp.tool()
def get_burger_review(review_id: int) -> str:
    """Get one burger review with all ratings and remarks."""
    return _text(_get(f"/reviews/{review_id}"))


@mcp.tool()
def list_users() -> str:
    """List the users with role, number of burger reviews, deadpool guesses and deadpool wins."""
    return _text(_get("/users"))


@mcp.tool()
def get_deadpool(year: int | None = None) -> str:
    """Deadpool results: for each settled month the real amount and everyone's guesses
    (winners marked), plus how many guesses are in for the open round (amounts stay hidden).

    Args:
        year: Only months in this year.
    """
    return _text(_get("/deadpool", {"year": year}))


def main():
    mcp.run()


if __name__ == "__main__":
    main()
