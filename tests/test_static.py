from pathlib import Path

import pytest

BUNDLE = Path(__file__).resolve().parent.parent / "src" / "static" / "js" / "app.review_burger.min.js"


@pytest.mark.skipif(not BUNDLE.exists(), reason="client bundle not built (cd src/client && npx webpack --no-watch)")
def test_review_form_bundle_is_served(client, db):
    resp = client.get("/static/js/app.review_burger.min.js")
    assert resp.status_code == 200
    assert "review_burger" in resp.text or "createApp" in resp.text


def test_static_files_are_served(client, db):
    assert client.get("/static/css/style.css").status_code == 200
    assert client.get("/static/img/favicon.ico").status_code == 200
