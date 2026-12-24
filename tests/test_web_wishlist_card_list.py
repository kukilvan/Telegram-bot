"""The Steam wishlist on the pages (ticket 6.6.04, spec 4.4 and 7): «В желаемое Steam», the mark «В вишлисте Steam» and
the filter «Нет в вишлисте Steam» of the Список, by one table of cases for the one rule; the marks by the Steam number
and by the IGDB number; a hidden wishlist and a failure after a reading; both pages without a profile."""

import asyncio
import re

import pytest
from fastapi.testclient import TestClient

from app.providers.steam import SteamError
from app.runtime import Health
from app.tracker.core import SettingsChange
from app.tracker.models import TitleKind
from app.tracker.platforms import Platform
from app.web import create_web_app
from web_helpers import without_icons
from wishlist_fakes import ONE, World, game

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
PC = 6  # the IGDB number of ПК
BUTTON = "В желаемое Steam"
OPEN = "Открыть в Steam"
MARK = "В вишлисте Steam"
UNWISHED = "Нет в вишлисте Steam"
ROW = "Вишлист Steam"

# name → the game's IGDB id, the Steam number IGDB gives it (None: none), the press of the owner, the link to Steam on the
# card (its words; None: no link), the mark, the filter
CASES = {
    "Wanted": ("701", "10", None, BUTTON, False, True),
    "In by number": ("702", "20", None, OPEN, True, False),
    "In by IGDB": ("703", "31", None, OPEN, True, False),  # the wishlist holds 30, another number of the same game
    "No Steam page": ("704", None, None, None, False, False),
    "Playing": ("705", "50", "mark_started", OPEN, False, False),
    "Completed and in": ("706", "60", "mark_watched", OPEN, True, False),
    "Dropped": ("707", "70", "mark_dropped", OPEN, False, False),
}
WISHED = {"In by number": "20", "In by IGDB": "30", "Completed and in": "60"}


@pytest.fixture
def world():
    w = World()
    for name, (external, steam_id, *_) in CASES.items():
        number = WISHED.get(name) or steam_id or f"9{external}"
        w.igdb.put(number, game(external, name, steam_id=steam_id, platforms=(PC,)))
    return w


def run(coroutine):
    return asyncio.run(coroutine)


def fill(w) -> dict[str, int]:
    """The games of the table in the list, in their statuses."""
    async def add():
        ids = {}
        for name, (external, _, press, *_) in CASES.items():
            ids[name] = (await w.tracker.add_title(TitleKind.GAME, external)).title_id
            if press is not None:
                await getattr(w.tracker, press)(ids[name])
        return ids
    return run(add())


def read(w, *numbers):
    """The wishlist of the profile is `numbers`, and it is read."""
    run(w.read(*numbers))


@pytest.fixture
def pages(world, tmp_path):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=world.tracker
    )
    with TestClient(app, follow_redirects=False) as client:
        assert client.post("/login", data={"password": PASSWORD}).status_code == 303
        yield client


def platforms_block(pages, title_id) -> str:
    text = without_icons(pages.get(f"/titles/{title_id}").text)
    found = re.search(r'<section class="platforms .*?</section>', text, re.S)
    return found.group(0) if found else ""


def listed(pages, address) -> list[str]:
    """The names of the rows of the list at `address`."""
    text = pages.get(address).text
    return re.findall(r'class="list-name">([^<]+)<', text)


def card_words(pages, title_id) -> tuple[str | None, bool]:
    """The words of the link to Steam on the card (None: no link) and whether the card has the mark."""
    block = platforms_block(pages, title_id)
    link = re.search(r'href="https://store\.steampowered\.com/app/\d+/"[^>]*>(?:<span>)?([^<]+)<', block)
    return (link.group(1) if link else None, MARK in block)


def test_the_card_and_the_filter_follow_one_rule(world, pages):
    ids = fill(world)
    read(world, 20, 30, 60)

    for name, (_, _, _, words, mark, _) in CASES.items():
        assert card_words(pages, ids[name]) == (words, mark), name
    wanted = [name for name, case in CASES.items() if case[5]]
    assert sorted(listed(pages, "/list?status=all&wishlist=no")) == sorted(wanted)
    assert sorted(listed(pages, "/list?wishlist=no")) == sorted(wanted)
    buttons = [name for name, number in ids.items() if BUTTON in platforms_block(pages, number)]
    assert sorted(buttons) == sorted(wanted)


def test_the_button_is_the_same_link_in_the_same_place_with_a_bookmark(world, pages):
    ids = fill(world)
    read(world, 20)

    text = pages.get(f"/titles/{ids['Wanted']}").text
    link = re.search(r'<a class="button-link small in-browser" href="https://store\.steampowered\.com/app/10/"(.*?)</a>', text, re.S)
    assert 'target="_blank" rel="noopener" data-outside="app"' in link.group(1)
    assert "<svg" in link.group(1) and f"<span>{BUTTON}</span>" in link.group(1)
    program = re.search(r'<a class="button-link small in-program" href="steam://store/10">(.*?)</a>', text, re.S)
    assert "<svg" in program.group(1) and f"<span>{BUTTON}</span>" in program.group(1)


def test_the_row_of_the_filter_counts_its_games_and_is_kept_by_the_search_and_the_choosing(world, pages):
    fill(world)
    read(world, 20, 30, 60)

    text = without_icons(pages.get("/list").text)
    assert f'<p class="filters-heading">{ROW}</p>' in text
    assert re.search(rf'href="/list\?wishlist=no"[^>]*>{UNWISHED} <span class="count">1</span>', text)

    text = pages.get("/list?wishlist=no&select=1").text
    assert '<input type="hidden" name="wishlist" value="no">' in text
    assert listed(pages, "/list?wishlist=no&select=1") == ["Wanted"]
    found = pages.get("/list/results?wishlist=no&q=want", headers=HTMX)
    assert found.headers["HX-Push-Url"] == "/list?wishlist=no&q=want"
    assert 'name="wishlist" value="no"' in found.text and ">Wanted<" in found.text

    text = without_icons(pages.get("/list?wishlist=no").text)
    chosen = re.search(r'<div id="list-picked".*?</div>', text, re.S).group(0)
    assert UNWISHED in chosen and 'href="/list"' in chosen


def test_the_deletion_keeps_the_filter(world, pages):
    ids = fill(world)
    read(world, 20)

    question = pages.get(f"/list/confirm?wishlist=no&id={ids['Wanted']}", headers=HTMX).text
    assert 'name="wishlist" value="no"' in question
    answer = pages.post("/list/delete", data={"id": str(ids["Wanted"]), "wishlist": "no"})
    assert answer.status_code == 303 and answer.headers["location"] == "/list?wishlist=no"


def test_the_row_is_hidden_when_nothing_can_be_wished_unless_chosen(world, pages):
    fill(world)
    read(world, 10, 20, 30, 60)  # every game that could be wished is there

    assert ROW not in pages.get("/list").text
    text = pages.get("/list?wishlist=no").text
    assert f'<p class="filters-heading">{ROW}</p>' in text and listed(pages, "/list?wishlist=no") == []


def test_the_row_is_hidden_when_the_other_filters_leave_nothing_to_wish(world, pages):
    fill(world)
    read(world, 20)

    assert ROW in pages.get("/list?kind=game").text
    assert ROW not in pages.get("/list?status=in_progress").text


def test_without_pc_among_my_platforms_there_is_no_button_no_mark_and_no_row(world, pages):
    ids = fill(world)
    read(world, 20)

    run(world.tracker.save_settings(SettingsChange(my_platforms=[Platform.PS5.value])))

    assert all(card_words(pages, number) == (None, False) for number in ids.values())
    assert ROW not in pages.get("/list").text


def test_a_hidden_wishlist_and_a_failure_leave_the_marks(world, pages):
    ids = fill(world)
    read(world, 20, 30, 60)

    for answer in (None, SteamError("down")):
        world.steam.answers[ONE] = answer
        run(world.press())
        assert card_words(pages, ids["In by number"]) == (OPEN, True)
        assert card_words(pages, ids["Wanted"]) == (BUTTON, False)
        assert listed(pages, "/list?wishlist=no") == ["Wanted"]


def test_an_emptied_wishlist_is_believed(world, pages):
    ids = fill(world)
    read(world, 20)

    read(world)

    assert card_words(pages, ids["In by number"]) == (BUTTON, False)


def test_a_wishlist_never_read_shows_nothing(world, pages):
    ids = fill(world)
    world.steam.answers[ONE] = None  # hidden from the start
    run(world.save(ONE))

    assert card_words(pages, ids["Wanted"]) == (OPEN, False)
    assert ROW not in pages.get("/list").text


def test_without_a_profile_both_pages_are_as_they_were(world, pages):
    ids = fill(world)
    addresses = [f"/titles/{number}" for number in ids.values()] + ["/list", "/list?status=all"]
    before = {address: pages.get(address).text for address in addresses}
    assert not any(word in text for text in before.values() for word in (BUTTON, MARK, ROW))

    read(world, 20, 30, 60)
    assert any(pages.get(address).text != before[address] for address in addresses)
    run(world.save(""))

    assert {address: pages.get(address).text for address in addresses} == before


def test_the_bot_card_is_not_changed(world):
    ids = fill(world)
    read(world, 20)

    card = run(world.tracker.title_card(ids["Wanted"]))

    assert [(link.store, link.url) for link in card.store_links] == [("Steam", "https://store.steampowered.com/app/10/")]
