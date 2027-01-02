"""The files of `/static` (ticket 9.2e.10, spec 9.2e · 3, 5): a file asked by its current fingerprint may be kept for a
year; asked without one or by an old one it answers as before."""

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.web import create_web_app
from app.web.static_files import static_address

STATIC = Path(__file__).resolve().parent.parent / "app" / "web" / "static"
PASSWORD = "long-enough-password"
KEEP = "public, max-age=31536000, immutable"


@pytest.fixture
def client(tmp_path):
    app = create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "secret")
    client = TestClient(app, follow_redirects=False)
    client.post("/login", data={"password": PASSWORD, "next": "/"})
    assert client.cookies
    return client


@pytest.mark.parametrize("name", ["style.css", "htmx.min.js", "copy.js", "outside.js", "icons/icon.svg"])
def test_a_file_asked_by_its_current_fingerprint_is_kept_for_a_year(client, name):
    fingerprint = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:12]

    answer = client.get(static_address(name))
    again = client.get(static_address(name), headers={"If-None-Match": answer.headers["etag"]})

    assert static_address(name) == f"/static/{name}?v={fingerprint}"
    assert answer.status_code == 200 and answer.headers["cache-control"] == KEEP
    assert again.status_code == 304 and again.headers["cache-control"] == KEEP


@pytest.mark.parametrize("address", [
    "/static/style.css", "/static/style.css?v=", "/static/style.css?v=000000000000",
    f"/static/htmx.min.js?v={static_address('style.css').rsplit('=', 1)[1]}",  # the fingerprint of another file
    "/static/manifest.webmanifest",
])
def test_any_other_address_of_a_file_is_answered_as_before(client, address):
    answer = client.get(address)

    assert answer.status_code == 200 and "cache-control" not in answer.headers


def test_a_file_that_is_not_there_is_not_kept(client):
    answer = client.get("/static/nowhere.css?v=000000000000")

    assert answer.status_code == 404 and "immutable" not in answer.headers.get("cache-control", "")


def test_a_kept_file_names_no_cookie(client):
    """`Vary: Cookie` would make Safari ask again after every page (the cookie is renewed by each), and a cache between
    must never keep a cookie beside a public file."""
    answer = client.get(static_address("style.css"))

    assert "set-cookie" not in answer.headers and "cookie" not in answer.headers.get("vary", "").lower()


def test_head_answers_like_get(client):
    assert client.head(static_address("style.css")).headers["cache-control"] == KEEP


def test_the_logo_of_tmdb_is_the_file_it_gives_open_and_keeps_its_own_colours(client):
    """The name of the file on the page of its logos ends with this fingerprint: its terms allow no change. Its colours are
    in a `<style>` of the file, which the policy of the pages forbids."""
    client.cookies.clear()

    answer = client.get(static_address("tmdb.svg"))

    assert answer.status_code == 200 and answer.headers["content-type"].startswith("image/svg+xml")
    assert hashlib.sha256(answer.content).hexdigest() == "8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c"
    assert answer.headers["content-security-policy"] == (
        "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
    )
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert "unsafe-inline" not in client.get("/login").headers["content-security-policy"]
