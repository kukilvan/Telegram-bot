"""A game bought in Steam (ticket 6.7.03, spec 5 of stage 6.7): one table of cases for the card, the filter «Нет в вишлисте
Steam» of the Список, the price check, the mark of the row and the line of the bot; the mark without a wishlist read."""

import asyncio
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.runtime import Health
from app.tracker import cards
from app.tracker.models import SourceSnapshot, TitleKind
from app.web import create_web_app
from test_tracker_steam_events import Looks, discounted
from web_helpers import without_icons
from wishlist_fakes import ONE, FakeLibrary, World, game, wishes

PASSWORD = "correct horse battery"
PC = 6  # the IGDB number of ПК
BUTTON = "В желаемое Steam"
OPEN = "Открыть в Steam"
BOUGHT = "Куплено в Steam"
WISHED = "В вишлисте Steam"

# name → the game's IGDB id, the Steam number (None: none), the press of the owner, in the library, in the wishlist;
# then what follows: the words of the link to Steam (None: no link), the mark under the links (None: none), in the filter
# «Нет в вишлисте Steam», the block «Steam» and the price line of the bot, the price checked (and «−30 %» in the Список)
CASES = {
    "Bought": ("801", "10", None, True, False, OPEN, BOUGHT, False, False, False),
    "Not bought": ("802", "20", None, False, False, BUTTON, None, True, True, True),
    "Bought and wished": ("803", "30", None, True, True, OPEN, BOUGHT, False, False, False),
    "Wished": ("804", "40", None, False, True, OPEN, WISHED, False, True, True),
    "Bought and played": ("805", "50", "mark_started", True, False, OPEN, BOUGHT, False, False, False),
    "Bought and completed": ("806", "60", "mark_watched", True, False, OPEN, BOUGHT, False, False, False),
    "No Steam page": ("807", None, None, False, False, None, None, False, True, False),
}


def run(coroutine):
    return asyncio.run(coroutine)


@pytest.fixture
def steam():
    return Looks()


@pytest.fixture
def world(steam):
    w = World(library=FakeLibrary(), prices=steam)
    for name, (external, number, *_) in CASES.items():
        w.igdb.put(number or f"9{external}", game(external, name, steam_id=number, platforms=(PC,)))
    w.library.answers[ONE] = frozenset(case[1] for case in CASES.values() if case[3])
    return w


def fill(w) -> dict[str, int]:
    async def add():
        ids = {}
        for name, (external, _, press, *_) in CASES.items():
            ids[name] = (await w.tracker.add_title(TitleKind.GAME, external)).title_id
            if press is not None:
                await getattr(w.tracker, press)(ids[name])
        return ids
    return run(add())


def connect(w):
    """The profile saved: the library and the wishlist are read."""
    w.steam.answers[ONE] = wishes(*[case[1] for case in CASES.values() if case[4]])
    run(w.save(ONE))


def check_prices(w, steam):
    """The reference point, then a discount of every game asked."""
    run(w.tracker.poll_due())
    for appid in ("10", "20", "30", "40", "50", "60"):
        steam.looks[appid] = discounted(ends_at=None)
    w.clock.now += timedelta(hours=7)
    run(w.tracker.poll_due())


@pytest.fixture
def pages(world, tmp_path):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=world.tracker
    )
    with TestClient(app, follow_redirects=False) as client:
        assert client.post("/login", data={"password": PASSWORD}).status_code == 303
        yield client


def card_words(pages, title_id):
    """The words of the link to Steam, the mark under the links, whether there is a block «Steam»."""
    text = without_icons(pages.get(f"/titles/{title_id}").text)
    link = re.search(r'href="https://store\.steampowered\.com/app/\d+/"[^>]*>(?:<span>)?([^<]+)<', text)
    mark = re.search(r'<p class="in-wishlist">.*?<span>([^<]+)</span></p>', text, re.S)
    return (link and link.group(1), mark and mark.group(1), 'class="steam card' in text)


def listed(pages, address):
    return re.findall(r'class="list-name">([^<]+)<', pages.get(address).text)


def priced(w, title_id) -> bool:
    with w.factory() as session:
        query = select(SourceSnapshot).where(SourceSnapshot.title_id == title_id, SourceSnapshot.source == "steam")
        return session.scalar(query) is not None


def test_the_card_the_filter_the_check_the_row_and_the_bot_follow_one_rule(world, pages, steam):
    ids = fill(world)
    connect(world)
    check_prices(world, steam)

    for name, (_, number, _, _, _, words, mark, _, block, checked) in CASES.items():
        assert card_words(pages, ids[name]) == (words, mark, block), name
        assert priced(world, ids[name]) is checked, name
        card = run(world.tracker.title_card(ids[name]))
        bot = "\n".join(cards.platform_lines(card))
        assert ("Цена в Steam" in bot) is block, name
        assert BOUGHT not in bot and WISHED not in bot, name
    wanted = [name for name, case in CASES.items() if case[7]]
    assert sorted(listed(pages, "/list?status=all&wishlist=no")) == sorted(wanted)

    marks = {row.name: row.mark for row in run(world.tracker.list_titles())}
    assert marks == {name: "−30\xa0%" if case[9] else "" for name, case in CASES.items()}


def test_the_mark_needs_no_wishlist_that_was_read(world, pages):
    ids = fill(world)
    world.steam.answers[ONE] = None  # the wishlist is hidden from the start
    run(world.save(ONE))

    assert card_words(pages, ids["Bought"])[:2] == (OPEN, BOUGHT)
    assert card_words(pages, ids["Not bought"])[:2] == (OPEN, None)


def test_a_game_added_when_it_is_bought_has_the_mark_at_once_and_no_prices(world, pages, steam):
    connect(world)
    ids = fill(world)

    assert card_words(pages, ids["Bought"]) == (OPEN, BOUGHT, False)
    run(world.tracker.poll_due())
    assert not priced(world, ids["Bought"]) and priced(world, ids["Not bought"])
