"""The blocks of a game on the new card (spec 9.2c · 3, 2.6 and 3.3, ticket 9.2c.07): the platforms in two lines with the
short hint and the outside row, the chips of Russian and the moment of the latest check at the heading's right, the form
«Страница на ZoG» folded once a page is set, «Steam» with its moment, and «Открыть в IGDB» in the menu «⋯» by the address
IGDB gave.

The real core on in-memory SQLite with a stand-in clock, a made-up game source, fakes of Steam's prices and languages and
of ZoG; the web is the real app on a `TestClient`.
"""

import re

import pytest

from app.tracker import russian
from app.tracker.cards import format_card
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import FULL, GameState, Release
from app.tracker.models import TitleKind
from app.tracker.platforms import Platform
from app.tracker.release_dates import ReleaseDate
from app.tracker.russian import Support
from app.tracker.sources.igdb_games import GAME_QUERY, GameSnapshot, parse_state
from test_tracker_game_prices import FakeClock, FakePrices, MadeUpGames, run
from test_tracker_russian_check import FakeLanguages
from test_tracker_steam_events import T0
from test_tracker_zog_check import BALDURS, FakeZog, Sender, add
from test_tracker_zog_page import BG3
from test_web_card import HTMX, make_client, menu_link
from test_zog_pages import saved
from web_helpers import menu_buttons

ELDEN = "https://www.igdb.com/games/elden-ring"


@pytest.fixture
def igdb():
    return MadeUpGames()


@pytest.fixture
def steam():
    return FakeLanguages()


@pytest.fixture
def zog(monkeypatch):
    from app.tracker.pollers import game_zog

    async def no_pause(seconds):
        return None

    monkeypatch.setattr(game_zog, "sleep", no_pause)
    return FakeZog()


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def tracker(igdb, steam, zog, clock):
    return Tracker(
        create_session_factory("sqlite://"), clock=clock, sender=Sender(), sources={TitleKind.GAME: igdb},
        price_source=FakePrices(), language_source=steam, zog_source=zog,
    )


@pytest.fixture
def client(tracker, tmp_path):
    return make_client(tracker, tmp_path)


def block(html, name):
    found = re.search(rf'<section class="{name}[ "].*?</section>', html, re.S)
    return found.group(0) if found else ""


def moment(html):
    found = re.search(r'<span class="block-aside block-moment">([^<]+)</span></h2>', html)
    return found.group(1) if found else None


def add_dated(tracker, igdb, state, external_id="1", name="Elden Ring"):
    igdb.by_id[external_id] = GameSnapshot(external_id, name, name, 2022, game=state)
    return run(tracker.add_title(TitleKind.GAME, external_id)).title_id


def dated(**changes):
    """A game out on ПК and PS5 on one day."""
    releases = tuple(Release(number, 8, FULL, ReleaseDate.parse("2022-02-25")) for number in (6, 167))
    return GameState(platforms=(6, 167), releases=releases, **changes)


# --- the platforms ---------------------------------------------------------------------------------------------------


def test_a_platform_is_a_row_of_two_lines_and_the_bot_joins_them_as_before(tracker, igdb, client):
    title_id = add_dated(tracker, igdb, dated())

    card = run(tracker.title_card(title_id))
    html = block(client.get(f"/titles/{title_id}").text, "platforms")

    assert [(row.label, row.detail) for row in card.platforms] == [("ПК", "25 февраля 2022"), ("PS5", "25 февраля 2022")]
    assert "ПК — 25 февраля 2022" in format_card(card).splitlines()
    assert '<p class="hint">Галочка — играю здесь</p>' in html
    assert '<span class="row-name">ПК</span><span class="row-detail">25 февраля 2022</span>' in html
    assert html.count('<input class="box" type="checkbox" name="playing" value="1" checked>') == 2


# --- the chips of Russian ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "official, pc, fan, elsewhere, segments",
    [
        (Support(True, True), False, None, False, ("Текст и озвучка — официально",)),
        (Support(True, False), False, None, False, ("Текст — официально",)),
        (None, False, Support(True, True), False, ("Текст и озвучка — народные",)),
        (Support(True, False), False, Support(True, True), False, ("Текст — официально", "Озвучка — народная")),
        (Support(False, False), False, Support(False, False), False, ("Нет",)),
        (Support(False, False), False, None, False, ("Официально нет",)),
        (None, False, None, False, ("Нет данных",)),
        (Support(True, False), True, None, True, ("Текст — официально",)),  # «(ПК)» is no segment
    ],
)
def test_each_part_of_the_line_is_a_segment_with_a_capital(official, pc, fan, elsewhere, segments):
    line = russian.line(official, pc, fan, elsewhere)

    assert line.segments == segments
    assert line.text.endswith("(ПК)") == (pc and elsewhere)


def test_the_latest_of_the_two_checks_stands_at_the_right_of_the_heading(tracker, igdb, steam, zog, clock, client):
    steam.support[BALDURS] = Support(True, False)
    zog.pages["baldurs_gate_3"] = saved("baldurs_gate_3")
    title_id = add(tracker, igdb, "Baldur's Gate 3")
    run(tracker.poll_due())  # both read at 12:00

    clock.advance(hours=1)  # no check is due: the owner saves the page, which reads ZoG alone
    client.post(f"/titles/{title_id}/zog", data={"link": BG3}, headers=HTMX)
    later_zog = block(client.get(f"/titles/{title_id}").text, "russian")
    clock.advance(hours=6)
    run(tracker.poll_due())  # Steam again, ZoG not for a week
    later_steam = block(client.get(f"/titles/{title_id}").text, "russian")

    assert moment(later_zog) == "сегодня в 13:00"
    assert moment(later_steam) == "сегодня в 19:00"
    assert "проверено" not in later_zog + later_steam


# --- «Страница на ZoG» ------------------------------------------------------------------------------------------------


def test_the_form_stands_open_without_a_page(tracker, igdb, client):
    title_id = add(tracker, igdb, "Stray", year=2022)

    html = block(client.get(f"/titles/{title_id}").text, "russian")

    assert 'class="zog-form"' in html and "<details" not in html and "Изменить страницу ZoG" not in html


def test_a_found_page_folds_the_form_and_a_refused_save_opens_it(tracker, igdb, steam, zog, client):
    steam.support[BALDURS] = Support(True, False)
    zog.pages["baldurs_gate_3"] = saved("baldurs_gate_3")
    title_id = add(tracker, igdb, "Baldur's Gate 3")
    run(tracker.poll_due())

    folded = block(client.get(f"/titles/{title_id}").text, "russian")
    refused = block(client.post(f"/titles/{title_id}/zog", data={"link": "abc"}, headers=HTMX).text, "russian")

    inside = re.search(r'<details class="zog">(.*?)</details>', folded, re.S)
    assert inside and "<summary><span>Изменить страницу ZoG</span>" in inside.group(1)
    assert 'class="zog-form"' in inside.group(1) and 'class="zog-reject"' in inside.group(1)
    assert folded.index("Страница перевода") < folded.index('<details class="zog">')
    assert '<details class="zog" open>' in refused and 'id="zog-error"' in refused


# --- «Открыть в IGDB» ------------------------------------------------------------------------------------------------


def test_the_query_of_a_game_asks_its_page():
    assert "url" in GAME_QUERY.removeprefix("fields ").split(";")[0].split(",")


def test_the_own_snapshot_keeps_the_page_only_when_igdb_gives_it():
    given = parse_state({"url": ELDEN})
    for none in ({}, {"url": None}, {"url": ""}, {"url": 5}):
        assert parse_state(none).igdb_url is None and "igdb_url" not in parse_state(none).state()

    assert given.state()["igdb_url"] == ELDEN
    assert GameState.from_state(given.state()) == given
    old = {key: value for key, value in given.state().items() if key != "igdb_url"}
    assert GameState.from_state(old).igdb_url is None


def test_the_menu_opens_the_page_igdb_gave(tracker, igdb, client):
    title_id = add_dated(tracker, igdb, dated(igdb_url=ELDEN))

    html = client.get(f"/titles/{title_id}").text

    assert menu_link(html) == ("Открыть в IGDB", ELDEN)
    assert menu_buttons(html) == ["Удалить"]


@pytest.mark.parametrize(
    "url",
    [None, "http://www.igdb.com/games/elden-ring", "https://www.igdb.com.evil.example/games/x", "javascript:alert(1)"],
)
def test_no_row_without_a_page_on_igdb(url, tracker, igdb, client):
    title_id = add_dated(tracker, igdb, dated(igdb_url=url))

    html = client.get(f"/titles/{title_id}").text

    assert menu_link(html) is None and "card-menu-line" not in html and menu_buttons(html) == ["Удалить"]


def test_the_page_comes_with_the_next_check_of_a_game(tracker, igdb, clock, client):
    title_id = add_dated(tracker, igdb, dated(), external_id="119133")
    assert menu_link(client.get(f"/titles/{title_id}").text) is None

    igdb.by_id["119133"] = GameSnapshot("119133", "Elden Ring", "Elden Ring", 2022, game=dated(igdb_url=ELDEN))
    clock.advance(days=31)
    run(tracker.poll_due())

    assert menu_link(client.get(f"/titles/{title_id}").text) == ("Открыть в IGDB", ELDEN)
    assert run(tracker.title_card(title_id)).source.url == ELDEN
    assert run(tracker.title_card(title_id)).platforms[0].platform == Platform.PC.value
