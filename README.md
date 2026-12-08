# usjibush

## Tests

Functional tests start the real app against a real Postgres and drive it over HTTP.
They wipe the database (except roles and burger locations), so use a throwaway one:

```
docker run -d --name usjibush-test-pg -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:17-alpine
pip install -r requirements.txt -r requirements-dev.txt
DB_USER=test DB_PASSWORD=test DB_PORT=55432 pytest
```

Known bugs are marked `xfail` with the reason; once one is fixed its test passes,
and pytest then fails until the marker is removed. CI (`.github/workflows/ci.yml`)
builds the client bundle and runs the tests on every push and pull request.

## Deploying

See [docs/deploy.md](docs/deploy.md).
