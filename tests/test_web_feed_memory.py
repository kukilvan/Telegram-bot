"""The Лента in the browser, 9.2c.05 (spec 2.4 and 3.3 of 9.2c · 2): `POST /feed/blocks/{block}` and the cookie
`feed_blocks` with its value and attributes, the page and the answer to a press drawn from it, the sign-in and the
`Origin` check of the route; «Позже» under the date lines of its months, quarters and years with the day in the pill of an
exact date."""

import re
from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker import movie_events
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import GameState, Release
from app.tracker.models import ExternalId, GamePlatformRecord, SourceSnapshot, TitleKind
from app.tracker.platforms import WORLD
from app.tracker.release_dates import ReleaseDate
from app.web import create_web_app
from test_web_feed import (
    HTMX, MSK, NOW, PASSWORD, TODAY, FakeSender, FakeSequelSource, FakeSource, at, block_of, days_of, head_of, put_event,
    put_season, put_title, rows_of,
)

BLOCKS = ("recent", "soon", "later")
PC = 6


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def client(session_factory, tmp_path):
    """The web signed in, on the real core: a film can be marked watched through it."""
    tracker = Tracker(
        session_factory, clock=lambda: NOW.replace(tzinfo=timezone.utc), sender=FakeSender(),
        sources={"movie": FakeSource()}, sequel_sources={"movie": FakeSequelSource()}, default_tz=MSK,
    )
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker)
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def fold(client, block, opened, **headers):
    return client.post(f"/feed/blocks/{block}", data={"open": "1"} if opened else {}, headers={**HTMX, **headers})


def set_cookies(response):
    return [line for line in response.headers.get_list("set-cookie") if line.startswith("feed_blocks=")]


def stored(response):
    """The value of the cookie the answer sets."""
    [line] = set_cookies(response)
    return line.split(";")[0].removeprefix("feed_blocks=")


def opened(html):
    return [block for block in BLOCKS if head_of(html, block)[0]]


# ---- the request -------------------------------------------------------------------------------------------------

def test_a_fold_or_an_unfold_sets_the_one_block_and_writes_the_whole_value(client, session_factory):
    put_title(session_factory, "Укрытие")  # an empty list has no blocks
    steps = (
        ("later", True, "soon-later"), ("recent", True, "recent-soon-later"), ("soon", False, "recent-later"),
        ("later", False, "recent"), ("recent", False, "none"), ("soon", False, "none"), ("soon", True, "soon"),
        ("soon", True, "soon"),
    )
    for block, now_open, value in steps:
        response = fold(client, block, now_open)

        assert (response.status_code, response.content, stored(response)) == (204, b"", value), (block, now_open)
    assert opened(client.get("/").text) == ["soon"]


def test_the_cookie_lasts_400_days_is_for_the_server_alone_and_secure_only_under_https(client):
    [plain] = set_cookies(fold(client, "later", True))
    secure_client = TestClient(client.app, base_url="https://localhost", follow_redirects=False)
    assert secure_client.post("/login", data={"password": PASSWORD}).status_code == 303
    [secure] = set_cookies(fold(secure_client, "later", True))

    for line in (plain, secure):
        attributes = [part.strip().lower() for part in line.split(";")[1:]]
        assert {"path=/", "max-age=34560000", "httponly", "samesite=lax"} <= set(attributes), line
    assert "secure" not in plain.lower() and secure.lower().split("; ").count("secure") == 1


def test_an_unknown_block_is_not_found_and_leaves_the_cookie(client, session_factory):
    put_title(session_factory, "Укрытие")
    fold(client, "later", True)

    response = fold(client, "other", True)

    assert response.status_code == 404 and set_cookies(response) == []
    assert opened(client.get("/").text) == ["soon", "later"]


def test_the_fold_needs_a_sign_in_and_refuses_a_foreign_origin(client):
    anonymous = TestClient(client.app, follow_redirects=False)

    pressed = fold(anonymous, "later", True)
    plain = anonymous.post("/feed/blocks/later", data={"open": "1"})
    foreign = fold(client, "later", True, Origin="http://evil.example")

    assert pressed.status_code == 401 and pressed.headers["HX-Redirect"] == "/login"
    assert plain.status_code == 303 and foreign.status_code == 403
    for response in (pressed, plain, foreign):
        assert set_cookies(response) == []


def test_each_box_sends_its_change_waiting_for_the_one_before_and_swaps_nothing(client, session_factory):
    put_title(session_factory, "Укрытие")

    html = client.get("/").text

    for block in BLOCKS:
        [box] = re.findall(rf'<input class="fold visually-hidden" type="checkbox" id="block-{block}"[^>]*>', html)
        for attribute in (f'hx-post="/feed/blocks/{block}"', 'hx-trigger="change"', 'hx-swap="none"',
                          'hx-sync="#feed:queue all"'):
            assert attribute in box, (block, attribute)


# ---- the page drawn from the cookie ------------------------------------------------------------------------------

@pytest.mark.parametrize("cookie, expected", [
    (None, ["soon"]), ("none", []), ("recent", ["recent"]), ("later-recent", ["recent", "later"]),
    ("recent-soon-later", ["recent", "soon", "later"]), ("soon-xyz", ["soon"]), ("later-xyz", ["later"]),
    ("garbage", ["soon"]), ("", ["soon"]), ("none-later", ["later"]),
])
def test_the_page_opens_the_blocks_the_cookie_names(client, session_factory, cookie, expected):
    put_title(session_factory, "Укрытие")
    if cookie is not None:
        client.cookies.set("feed_blocks", cookie)

    page = client.get("/")

    assert opened(page.text) == expected and set_cookies(page) == []  # reading it writes nothing


def test_the_next_browser_keeps_its_own_blocks(client, session_factory):
    put_title(session_factory, "Укрытие")
    fold(client, "later", True)
    other = TestClient(client.app, follow_redirects=False)
    assert other.post("/login", data={"password": PASSWORD}).status_code == 303

    assert opened(client.get("/").text) == ["soon", "later"] and opened(other.get("/").text) == ["soon"]


@pytest.mark.parametrize("cookie, expected", [
    (None, ["recent", "soon"]), ("none", ["recent"]), ("later", ["recent", "later"]),
])
def test_a_press_in_recent_answers_with_it_open_and_the_others_as_stored(client, session_factory, cookie, expected):
    film = put_title(session_factory, "Дюна", TitleKind.MOVIE)
    put_event(session_factory, film, movie_events.RELEASED, "🎬 Дюна — вышел в кино", at(0, 7))
    if cookie is not None:
        client.cookies.set("feed_blocks", cookie)

    answer = client.post(f"/feed/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and opened(answer.text) == expected and set_cookies(answer) == []
    assert opened(client.get("/").text) == [block for block in expected if block != "recent"]


# ---- «Позже» -----------------------------------------------------------------------------------------------------

def put_game(session_factory, name, released):
    """A game on the PC with its full release as the stored text of a date («2027-Q1», «2027-03-12»)."""
    title_id = put_title(session_factory, name, TitleKind.GAME)
    state = GameState(platforms=(PC,), releases=(
        Release(platform=PC, region=WORLD, type="full", date=ReleaseDate.parse(released)),)).state()
    with session_factory() as session:
        session.add(ExternalId(title_id=title_id, source="igdb", external_id=str(title_id), role="primary"))
        session.add(SourceSnapshot(title_id=title_id, source="igdb", state=state, observed_at=NOW))
        session.add(GamePlatformRecord(title_id=title_id, platform="pc", playing=True))
        session.commit()


def test_later_stands_under_the_lines_of_its_months_quarters_and_years(client, session_factory):
    put_game(session_factory, "Год", "2027")
    put_game(session_factory, "Квартал", "2027-Q1")
    put_game(session_factory, "Март", "2027-03")
    put_game(session_factory, "Декабрь", "2026-12-11")
    show = put_title(session_factory, "Укрытие")
    put_season(session_factory, show, 3, {1: datetime(2027, 1, 9, 12)})

    html = client.get("/").text

    assert days_of(html, "later") == ["Декабрь 2026", "Январь 2027", "Март 2027", "1 квартал 2027", "2027 год"]
    assert rows_of(html, "later") == [
        "Декабрь Выход на ПК 11 дек", "Укрытие Сезон 3 — премьера 9 янв", "Март Выход на ПК",
        "Квартал Выход на ПК", "Год Выход на ПК",
    ]
    assert block_of(html, "later").count('class="pill"') == 2  # only the exact days
    assert head_of(html, "later")[1] == "5 тайтлов"  # over the rows of all the groups
    year = block_of(html, "later").split('<span class="day-big">2027 год</span>')[1]
    assert year.startswith("</h3>")  # a year has no small word
    assert '<span class="day-big">Январь</span> <span class="day-small">2027</span>' in html
    assert TODAY == date(2026, 10, 30)  # the days above are all further than the 14 days of «Скоро»
