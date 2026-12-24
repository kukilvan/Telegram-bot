"""«Профиль Steam» in Настройки (spec 6 of stage 6.6): the field, its slot and the block under it, the save with HTMX and
without, the refusals, «Проверить сейчас», the block that asks for itself while a check runs and stops when it ends, the
line under «Игры»; the line of the library under that of the wishlist (spec 6 of stage 6.7). On the real core with a fake Steam; the client keeps one event loop, so a check goes on between requests."""

import asyncio
import re
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.providers.igdb import IgdbError
from app.providers.steam import SteamError, SteamKeyRefused
from app.runtime import Health
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import TitleKind
from app.tracker.sources.steam_wishlist import Wish
from app.tracker.wishlist import BAD_LINK, NO_SUCH_PROFILE, NOT_SAVED
from app.tracker.wishlist_rows import (
    ADDING_SHORT, CHECKING, EVERY, FAILED, HIDDEN, HIDDEN_SHORT, LIBRARY_FAILED, LIBRARY_HIDDEN, LIBRARY_KEY, LIBRARY_READING,
    NO_PROFILE, READING, profile_link,
)
from app.web import create_web_app
from web_helpers import error_markup, notice_markup, settings_section, without_icons
from wishlist_fakes import FakeGames, FakeLibrary

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
NOW = datetime(2026, 12, 24, 11, 5, tzinfo=timezone.utc)  # 14:05 in Moscow
ONE = "76561190000000001"
ASKS = 'hx-get="/settings/steam-wishlist" hx-trigger="every 2s" hx-swap="outerHTML"'
READ = "Вишлист Steam: 2 игры, проверен сегодня в 14:05"


class FakeSender:
    async def send(self, message, actions=()):
        pass


class FakeSteam:
    def __init__(self):
        self.answer = (Wish("10", None), Wish("20", None))
        self.held = False
        self.asked = 0

    async def profile(self, path):
        if path == "id/broken":
            raise SteamError("down")
        return None if path == "id/nobody" else ONE

    async def wishlist(self, profile):
        self.asked += 1
        while self.held:
            await asyncio.sleep(0.005)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def steam():
    return FakeSteam()


@pytest.fixture
def igdb():
    return FakeGames()


@pytest.fixture
def library():
    return FakeLibrary(enabled=False)  # no key: the pages of the wishlist alone


@pytest.fixture
def client(steam, igdb, library, tmp_path):
    tracker = Tracker(
        create_session_factory("sqlite://"), clock=lambda: NOW, sender=FakeSender(), default_tz=ZoneInfo("Europe/Moscow"),
        sources={TitleKind.GAME: igdb}, wishlist_source=steam, library_source=library,
    )
    app = create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker)
    with TestClient(app, follow_redirects=False) as client:
        assert client.post("/login", data={"password": PASSWORD}).status_code == 303
        client.core = tracker
        yield client


def save(client, text, headers=HTMX):
    return client.post("/settings/steam-profile", data={"steam_profile": text}, headers=headers)


def ended(client):
    """Wait for the check to end."""
    until = time.monotonic() + 5
    while client.core._wishlist.running:
        assert time.monotonic() < until, "the check does not end"
        time.sleep(0.005)


def block(html):
    found = re.search(r'<div id="steam-wishlist".*?</div>', without_icons(html), re.S)
    return found.group(0) if found else None


def line(html):
    """The line under «Игры» and whether it is red."""
    found = re.search(r'<span id="line-games" class="section-line( trouble)?"[^>]*>(.*?)</span>(?=\s*(?:</span>|$|<))', html, re.S)
    rest = html[found.start():]
    inner = re.match(r'<span[^>]*>((?:<span class="whole">[^<]*</span>|[^<])*)</span>', rest).group(1)
    return re.sub(r"<[^>]+>", "", inner), found.group(1) is not None


def field(html):
    return re.search(r'<input id="steam_profile"[^>]*>', html).group(0)


def slot(html):
    return re.search(r'<div id="slot-steam-profile" class="group-slot">(.*?)</div>', without_icons(html), re.S).group(1).strip()


def test_without_a_profile_the_field_is_empty_and_the_hint_says_what_comes(client):
    html = client.get("/settings").text
    games = settings_section(html, "games")

    assert 'type="text" inputmode="url"' in field(html) and 'value="" placeholder="Ссылка на профиль"' in field(html)
    assert '<label class="settings-caption" for="steam_profile">Профиль Steam</label>' in games
    assert games.index('id="store_country"') < games.index('id="steam_profile"') < games.index('id="steam-wishlist"')
    assert f'<p class="hint">{NO_PROFILE}</p>' in block(html) and "<button" not in block(html) and "hx-get" not in block(html)
    assert line(html) == ("ПК, PS5 · Израиль", False)
    assert re.search(r'<form class="settings-group" method="post" action="/settings/steam-profile" hx-post="/settings/steam-profile" '
                     r'hx-trigger="change, submit" hx-target="#slot-steam-profile" hx-sync="#settings:queue all"', html)
    assert "будут сами попадать в «Хочу поиграть»" in block(html)


def test_a_save_answers_at_once_and_the_block_asks_until_the_check_ends(client, steam):
    steam.held = True

    answer = save(client, "https://steamcommunity.com/id/primer/")

    html = without_icons(answer.text)
    assert answer.status_code == 200 and html.split('<div id="settings-notice"')[0].strip() == ""
    assert notice_markup("Сохранено") in html and '<section id="settings-now"' in html and "<input" not in html
    assert READING in block(html) and ASKS in block(html) and 'hx-swap-oob="true"' in block(html)
    assert '<button type="submit" class="secondary small" disabled>' in block(html) and EVERY in block(html)
    assert line(html) == (f"ПК, PS5 · Израиль · {ADDING_SHORT}", False)

    asking = client.get("/settings/steam-wishlist", headers=HTMX).text
    assert READING in block(asking) and ASKS in block(asking) and "hx-swap-oob" not in block(asking)
    steam.held = False
    ended(client)
    done = client.get("/settings/steam-wishlist", headers=HTMX).text
    assert READ in block(done) and "hx-get" not in block(done) and " disabled" not in block(done)
    assert line(done) == ("ПК, PS5 · Израиль · вишлист: 2", False) and 'id="line-games"' in done
    assert '<span class="whole">вишлист: 2</span>' in done


def test_the_first_add_shows_how_far_it_is_and_a_failure_of_igdb_what_is_left(client, igdb):
    igdb.fails[0] = IgdbError("down")
    igdb.gate = asyncio.Event()  # nobody sets it before the page is read
    save(client, ONE)
    until = time.monotonic() + 5
    while not igdb.asked:
        assert time.monotonic() < until, "IGDB is not asked"
        client.get("/settings/steam-wishlist", headers=HTMX)

    html = client.get("/settings/steam-wishlist", headers=HTMX).text
    assert "Добавляю игры из вишлиста: 0 из 2" in block(html) and ASKS in block(html)
    assert line(html) == (f"ПК, PS5 · Израиль · {ADDING_SHORT}", False)

    client.portal.call(igdb.gate.set)
    ended(client)
    html = client.get("/settings").text
    assert "IGDB не ответил: осталось добавить 2 игры, попробую ещё раз через полчаса" in block(html)
    assert "hx-get" not in block(html) and line(html) == ("ПК, PS5 · Израиль · вишлист: 2", False)


def test_after_a_reload_the_field_shows_the_number_of_the_profile(client):
    save(client, "steamcommunity.com/id/primer")
    ended(client)

    html = client.get("/settings").text
    assert f'value="{profile_link(ONE)}"' in field(html) and READ in block(html)
    assert line(html) == ("ПК, PS5 · Израиль · вишлист: 2", False)


def test_a_change_of_another_group_of_the_section_keeps_the_words_of_the_wishlist(client):
    save(client, ONE)
    ended(client)

    answer = client.post("/settings/save/country", data={"store_country": "us"}, headers=HTMX).text

    assert line(answer) == ("ПК, PS5 · США · вишлист: 2", False) and block(answer) is None


@pytest.mark.parametrize("typed, text", [
    ("https://example.com", BAD_LINK), ("steamcommunity.com/id/nobody", NO_SUCH_PROFILE), ("steamcommunity.com/id/broken", NOT_SAVED),
])
def test_a_refusal_stands_under_the_field_and_the_old_profile_stays(client, steam, typed, text):
    save(client, ONE)
    ended(client)

    pressed = save(client, typed)
    plain = save(client, typed, headers={})

    assert pressed.status_code == 200 and error_markup(text) in without_icons(pressed.text) and block(pressed.text) is None
    assert "Сохранено" not in pressed.text
    assert plain.status_code == 400 and slot(plain.text) == error_markup(text) and f'value="{typed}"' in field(plain.text)
    assert 'id="fold-games" autocomplete="off" aria-controls="fold-games-body" checked' in plain.text
    page = client.get("/settings").text
    assert f'value="{profile_link(ONE)}"' in field(page) and slot(page) == "" and steam.asked == 1


def test_what_was_typed_is_text_not_markup(client):
    assert "<b>x" not in save(client, '"><b>x', headers={}).text


def test_an_empty_field_takes_the_button_away_and_brings_the_hint(client):
    save(client, ONE)
    ended(client)

    answer = save(client, "").text

    assert NO_PROFILE in block(answer) and "<button" not in block(answer) and line(answer) == ("ПК, PS5 · Израиль", False)


def test_check_now_twice_is_one_check(client, steam):
    save(client, ONE)
    ended(client)
    steam.held = True

    first, second = (client.post("/settings/steam-wishlist/check", headers=HTMX).text for _ in range(2))

    for html in (first, second):
        assert CHECKING in block(html) and ASKS in block(html) and line(html)[0].endswith("вишлист: 2")
    steam.held = False
    ended(client)
    assert steam.asked == 2 and READ in block(client.get("/settings/steam-wishlist", headers=HTMX).text)


def test_the_block_asking_for_itself_renews_no_cookie(client, steam):
    """It asks every 2 seconds: a cookie of its answer would put back the session from before a press made meanwhile."""
    steam.held = True
    save(client, ONE)
    asked = client.get("/settings/steam-wishlist", headers=HTMX)
    steam.held = False
    ended(client)

    assert asked.status_code == 200 and ASKS in asked.text and "set-cookie" not in asked.headers
    assert "set-cookie" in client.get("/settings").headers


def test_a_hidden_wishlist_is_red_in_both_places_and_alone_under_the_name(client, steam):
    steam.answer = None
    save(client, ONE)
    ended(client)

    html = client.get("/settings").text

    assert error_markup(HIDDEN) in block(html) and "Проверить сейчас" in block(html)
    assert line(html) == (HIDDEN_SHORT, True)


def test_a_failure_of_steam_is_a_plain_line_and_empty_has_its_own(client, steam):
    steam.answer = SteamError("down")
    save(client, ONE)
    ended(client)
    html = client.get("/settings").text
    assert f'<p class="wishlist-line">{FAILED}</p>' in block(html) and line(html) == ("ПК, PS5 · Израиль", False)

    steam.answer = ()
    client.post("/settings/steam-wishlist/check", headers=HTMX)
    ended(client)
    html = client.get("/settings").text
    assert "Вишлист Steam пуст, проверен сегодня в 14:05" in block(html)
    assert line(html) == ("ПК, PS5 · Израиль · вишлист пуст", False)


def test_without_htmx_each_press_goes_back_to_the_section(client):
    saved = save(client, ONE, headers={})
    page = without_icons(client.get(saved.headers["location"]).text)
    ended(client)
    pressed = client.post("/settings/steam-wishlist/check")
    opened = client.get("/settings/steam-wishlist")

    assert [r.status_code for r in (saved, pressed, opened)] == [303] * 3
    assert {r.headers["location"] for r in (saved, pressed, opened)} == {"/settings?open=games"}
    assert notice_markup("Сохранено") in page


def test_the_addresses_are_closed_without_a_sign_in(client):
    client.post("/logout")

    assert save(client, ONE).status_code == 401
    assert client.post("/settings/steam-wishlist/check", headers=HTMX).status_code == 401
    assert client.get("/settings/steam-wishlist", headers=HTMX).status_code == 401


# --- the library (spec 6 of stage 6.7) ---

LIBRARY = "Библиотека Steam: 2 игры, проверена сегодня в 14:05"


def plain(text):
    return f'<p class="wishlist-line">{text}</p>'


def lines_of(html):
    """What stands in the block before the hint and the button."""
    return re.findall(r"<p class=.*?</p>", block(html).split("<form", 1)[0], re.S)


def test_the_line_of_the_library_stands_under_that_of_the_wishlist_with_htmx_and_without(client, library):
    library.enabled = True
    save(client, ONE)
    ended(client)

    for html in (client.get("/settings").text, client.get("/settings/steam-wishlist", headers=HTMX).text):
        assert lines_of(html) == [plain(READ), plain(LIBRARY)] and "hx-get" not in block(html)
        assert line(html) == ("ПК, PS5 · Израиль · вишлист: 2", False)  # the line under «Игры» does not name it


@pytest.mark.parametrize("answer, markup", [
    (SteamKeyRefused("no"), error_markup(LIBRARY_KEY)), (None, error_markup(LIBRARY_HIDDEN)),
    (SteamError("down"), plain(LIBRARY_FAILED)), (frozenset(), plain("Библиотека Steam пуста, проверена сегодня в 14:05")),
])
def test_each_state_of_the_library_has_its_line_and_leaves_that_of_the_wishlist(client, library, answer, markup):
    library.enabled = True
    library.answers[ONE] = answer
    save(client, ONE)
    ended(client)

    html = client.get("/settings").text

    assert lines_of(html) == [plain(READ), markup] and line(html) == ("ПК, PS5 · Израиль · вишлист: 2", False)


def test_both_hidden_are_two_red_lines(client, steam, library):
    library.enabled, library.answers[ONE], steam.answer = True, None, None
    save(client, ONE)
    ended(client)

    html = client.get("/settings").text

    assert lines_of(html) == [error_markup(HIDDEN), error_markup(LIBRARY_HIDDEN)] and line(html) == (HIDDEN_SHORT, True)


def test_the_page_asks_until_the_library_is_read_and_a_later_check_leaves_its_line(client, steam, library):
    library.enabled = steam.held = True
    first = save(client, ONE).text
    assert lines_of(first)[0] == plain(READING) and ASKS in block(first)
    steam.held = False
    ended(client)
    steam.held = True

    pressed = client.post("/settings/steam-wishlist/check", headers=HTMX).text
    steam.held = False
    ended(client)

    assert lines_of(pressed) == [plain(CHECKING), plain(LIBRARY)] and ASKS in block(pressed)


def test_a_key_put_in_later_reads_as_a_check_about_to_begin(client, library):
    save(client, ONE)
    ended(client)
    without = client.get("/settings").text
    assert lines_of(without) == [plain(READ)]
    library.enabled = True

    html = client.get("/settings").text

    assert lines_of(html) == [plain(CHECKING), plain(LIBRARY_READING)] and ASKS in block(html)


def test_without_a_key_the_block_has_the_same_bytes_as_before_the_library(client):
    save(client, ONE)
    ended(client)

    text = client.get("/settings").text
    start = text.index('<div id="steam-wishlist"')
    assert text[start:].startswith(
        f'<div id="steam-wishlist" class="wishlist">\n  <p class="wishlist-line">{READ}</p>\n  \n  <form class="wishlist-foot"'
    )


def test_without_a_profile_there_is_no_line_of_the_library(client, library):
    library.enabled = True

    assert lines_of(client.get("/settings").text) == [f'<p class="hint">{NO_PROFILE}</p>']
