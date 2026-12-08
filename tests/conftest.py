"""Functional tests: start the real app against a real Postgres and drive it over HTTP.

Database settings come from DB_USER, DB_PASSWORD, DB_HOST and DB_PORT (the
database is the one named after DB_USER). Everything in it except the roles and
burger locations is wiped before every test, so never point this at real data.
"""
import os, socket, subprocess, sys, time
from pathlib import Path

import bcrypt, httpx, psycopg, pytest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
LOG_FILE = Path(__file__).resolve().parent / "app_under_test.log"

DB_ENV = {
    "DB_USER": os.getenv("DB_USER", "postgres"),
    "DB_PASSWORD": os.getenv("DB_PASSWORD", "postgres"),
    "DB_HOST": os.getenv("DB_HOST", "127.0.0.1"),
    "DB_PORT": os.getenv("DB_PORT", "5432"),
}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def base_url():
    port = _free_port()
    env = {k: v for k, v in os.environ.items() if k != "DB_NAME"}
    env.update(DB_ENV)
    log = open(LOG_FILE, "w")
    proc = subprocess.Popen(
        [sys.executable, "-c",
         f"from app import app; app.run(host='127.0.0.1', port={port}, single_process=True, access_log=False)"],
        cwd=SRC_DIR, env=env, stdout=log, stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 30
    while True:
        if proc.poll() is not None:
            raise RuntimeError(f"App exited with {proc.returncode}, see {LOG_FILE}")
        try:
            httpx.get(url + "/", timeout=1)
            break
        except httpx.HTTPError:
            if time.time() > deadline:
                proc.kill()
                raise RuntimeError(f"App did not start within 30s, see {LOG_FILE}")
            time.sleep(0.3)
    yield url
    proc.terminate()
    proc.wait(timeout=10)
    log.close()


@pytest.fixture
def db(base_url):
    """Autocommit connection to the app's database, emptied before each test."""
    conn = psycopg.connect(
        user=DB_ENV["DB_USER"], password=DB_ENV["DB_PASSWORD"],
        host=DB_ENV["DB_HOST"], port=DB_ENV["DB_PORT"], dbname=DB_ENV["DB_USER"],
        autocommit=True,
    )
    conn.execute('TRUNCATE "user", deadpool, deadpool_result, deadpool_season, burger_review, approved_user_email '
                 "RESTART IDENTITY CASCADE")
    yield conn
    conn.close()


@pytest.fixture
def make_user(db):
    def _make(username: str, password: str = "secret", admin: bool = False) -> str:
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=4)).decode()
        db.execute(
            'INSERT INTO "user" (username, password_hash, approved, role_id) '
            "VALUES (%s, %s, true, (SELECT id FROM role WHERE name = %s))",
            (username, pw_hash, "admin" if admin else "user"),
        )
        return username
    return _make


@pytest.fixture
def client(base_url):
    with httpx.Client(base_url=base_url, follow_redirects=False, timeout=10) as c:
        yield c


@pytest.fixture
def login(base_url, make_user):
    """Create a user and return an httpx client that is logged in as them."""
    clients = []

    def _login(username: str = "alice", password: str = "secret", admin: bool = False):
        make_user(username, password, admin)
        c = httpx.Client(base_url=base_url, follow_redirects=False, timeout=10)
        clients.append(c)
        resp = c.post("/login", data={"username": username, "password": password})
        assert resp.status_code == 302 and resp.headers["location"] == "/profile", resp.text
        # The app sets the session cookie with Secure, which httpx will not send over
        # plain http, so send it explicitly the way a browser would over https.
        session_cookie = next(h.split(";")[0] for h in resp.headers.get_list("set-cookie")
                              if h.startswith("session_token="))
        c.headers["cookie"] = session_cookie
        return c

    yield _login
    for c in clients:
        c.close()
