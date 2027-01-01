"""The block of the translation under «Язык · Language» in Settings (ticket 8.2.02, spec 4.3 of stage 8.2): in each state,
in both languages, the asking that goes on while there is work and stops with the answer that says how it ended. On the
real core with the fake sources of `test_tracker_translation`; the client keeps one event loop, so a pass goes on between
requests."""

import asyncio
import re
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import language
from app.runtime import Health
from app.tracker.text_models import TitleText
from app.web import create_web_app
from test_tracker_translation import EN, GAME, MOVIE, RU, World
from web_helpers import error_markup, settings_section, without_icons

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
ASKS = 'hx-get="/settings/translation" hx-trigger="every 3s" hx-swap="outerHTML"'


@pytest.fixture
def world():
    world = World()
    world.put(GAME, 1)
    world.put(MOVIE, 2)
    return world


@pytest.fixture
def client(world, tmp_path):
    app = create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=world.tracker)
    with TestClient(app, follow_redirects=False) as client:
        assert client.post("/login", data={"password": PASSWORD}).status_code == 303
        yield client


def block(html):
    return re.search(r'<div id="translation".*?</div>', without_icons(html), re.S).group(0)


def words(html):
    return re.sub(r"<[^>]+>", "", block(html)).strip()


def page(client):
    return client.get("/settings?open=app").text


def asking(client):
    return client.get("/settings/translation", headers=HTMX).text


def ended(world):
    until = time.monotonic() + 5
    while world.tracker._translation.running:
        assert time.monotonic() < until, "the pass does not end"
        time.sleep(0.005)


def hold(world, kind):
    """The source answers only after the switch this returns is thrown."""
    switch = {"on": False}

    async def wait():
        while not switch["on"]:
            await asyncio.sleep(0.005)

    world.sources[kind].during = wait
    return switch


def test_without_work_the_block_is_empty_and_stands_under_the_hint(client):
    html = page(client)
    section = settings_section(html, "app")

    assert words(html) == "" and "hx-get" not in block(html)
    assert section.index('id="language"') < section.index("за несколько минут") < section.index('id="translation"') < section.index("sign-in-line")


@pytest.mark.parametrize("spoken, counting, done", [
    (EN, "Names and descriptions: 1 of 2 done", "Names and descriptions of titles are in English"),
    (RU, "Названия и описания: готово 1 из 2", "Названия и описания тайтлов — на русском"),
])
def test_the_block_counts_while_the_pass_works_and_then_says_it_has_ended(client, world, spoken, counting, done):
    if spoken is RU:  # an English list whose Russian was never stored
        world.save(EN)
        with world.sessions() as session:
            session.execute(delete(TitleText).where(TitleText.language == RU))
            session.commit()
        world.sources[MOVIE].calls.clear()
    switch = hold(world, MOVIE)

    answer = client.post("/settings/save/language", data={"language": spoken.value}, headers=HTMX)

    assert answer.headers["HX-Redirect"] == "/settings?open=app" and language.current() is spoken
    until = time.monotonic() + 5
    while not world.sources[MOVIE].calls and time.monotonic() < until:
        time.sleep(0.005)
    assert words(page(client)) == words(asking(client)) == counting
    assert ASKS in block(page(client)) and ASKS in block(asking(client))
    switch["on"] = True
    ended(world)
    last = asking(client)
    assert words(last) == done and "hx-get" not in last
    assert words(page(client)) == ""  # a page opened later shows no line


def test_a_silent_source_is_a_red_line_and_the_block_asks_no_more(client, world):
    world.sources[MOVIE].fails["2"] = ConnectionError("down")

    client.post("/settings/save/language", data={"language": "en"}, headers=HTMX)
    ended(world)

    for html in (page(client), asking(client)):
        assert error_markup("TMDb does not answer: 1 title waits, I will try again at 12:30") in block(html)
        assert "hx-get" not in block(html) and "Names and descriptions:" not in block(html)


def test_titles_without_a_name_in_the_language_are_counted_apart(client, world):
    world.sources[MOVIE].nameless.add("2")

    client.post("/settings/save/language", data={"language": "en"}, headers=HTMX)
    ended(world)

    assert words(asking(client)).endswith("are in English, except 1: their source has no translation")


def test_opened_as_a_page_it_leads_to_settings_and_is_closed_without_a_sign_in(client):
    answer = client.get("/settings/translation")

    assert answer.status_code == 303 and answer.headers["location"] == "/settings?open=app"
    client.cookies.clear()
    assert 'id="translation"' not in client.get("/settings/translation", headers=HTMX).text
