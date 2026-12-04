# Usjibush MCP server

Lets an MCP client (Claude Code, Claude Desktop, …) look things up in Usjibush.
It is read-only and talks to the site's `/api` with a bearer token.

Tools: `list_burger_locations`, `search_burger_reviews`, `get_burger_review`,
`list_users`, `get_deadpool`.

## 1. Turn the API on (server)

Add one or more comma-separated tokens to the site's `.env` and restart it:

```
API_TOKENS=<token>
```

Make a token with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
Give each person their own token so one can be revoked without the others.

## 2. Install and register the MCP server (your machine)

```
python -m venv %USERPROFILE%\.venvs\usjibush-mcp
%USERPROFILE%\.venvs\usjibush-mcp\Scripts\pip install "git+https://github.com/DaEvil1/usjibush#subdirectory=mcp_server"
claude mcp add usjibush -s user -e USJIBUSH_URL=https://<site> -e USJIBUSH_API_TOKEN=<token> -- %USERPROFILE%\.venvs\usjibush-mcp\Scripts\usjibush-mcp.exe
```

## API

All endpoints are `GET` and need `Authorization: Bearer <token>`.

| Endpoint | What |
| --- | --- |
| `/api/locations` | Burger places ranked by average overall rating |
| `/api/reviews?location=&user=&search=&limit=` | Reviews, newest first (`location` = name part or id, `search` = text in burger name/remarks) |
| `/api/reviews/<id>` | One review |
| `/api/users` | Users with review/deadpool stats (no password hashes) |
| `/api/deadpool?year=` | Settled months with result and all guesses, plus the guess count for the open round |

`overall_rating` uses the same formula as the review form: the average of all ratings, with fries only counted when rated.
