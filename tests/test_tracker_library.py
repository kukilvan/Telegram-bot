"""The Steam library through the facade (spec 4.2, 4.4 and 6 of stage 6.7): read first by the check of the wishlist, each
failure alone and both, the moment of the next check, a key that appears and goes, another profile during the request, a
stop between the two; its line in Settings."""

import asyncio
import logging
from datetime import datetime, timedelta

import pytest

from app.providers.steam import SteamError, SteamKeyRefused
from app.tracker import wishlist_store
from app.tracker.games import STANDALONE, Parent
from app.tracker.models import TitleKind
from app.tracker.wishlist_models import LibraryProblem, WishlistOutcome, WishlistProblem
from app.tracker.wishlist_rows import (
    CHECKING, FAILED, HIDDEN, LIBRARY_FAILED, LIBRARY_HIDDEN, LIBRARY_KEY, LIBRARY_READING, READING, LibraryLine, library_line,
)
from app.tracker.wishlist_store import CHECK_EVERY, RETRY_AFTER
from test_tracker_steam_events import Looks
from wishlist_fakes import NAIVE, ONE, T0, TWO, FakeLibrary, World, game

DOWN = SteamError("Steam GetOwnedGames failed (HTTP 503)", 503)
REFUSED = SteamKeyRefused("Steam GetOwnedGames refused the key (HTTP 401)")


@pytest.fixture
def world():
    return World(library=FakeLibrary())


def run(coro):
    return asyncio.run(coro)


def library(world):
    state = world.state()
    return state.library_count, state.library_read_at, state.library_problem


NEVER = (None, None, None)


# --- the check ---


def test_a_saved_profile_reads_the_library_first_and_then_the_wishlist(world):
    order = []

    async def scenario():
        world.library.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        await asyncio.sleep(0.05)
        order.append((list(world.library.asked), list(world.steam.asked)))
        world.library.gate.set()
        await world.settle()

    run(scenario())
    assert order == [([ONE], [])] and world.steam.asked == [ONE]
    assert library(world) == (2, NAIVE, None) and world.bought() == {"10", "50"}
    assert world.state().count == 2 and world.state().next_check_at == NAIVE + CHECK_EVERY


def test_the_library_adds_no_title_and_sends_no_message(world):
    run(world.save(ONE))

    without = World()
    run(without.save(ONE))
    assert world.titles() == without.titles() and world.texts() == without.texts()


def test_a_new_and_a_gone_game_and_an_empty_library_are_believed(world, caplog):
    caplog.set_level(logging.INFO)

    async def scenario():
        await world.save(ONE)
        world.clock.now += timedelta(hours=1)
        world.library.answers[ONE] = frozenset({"50", "70", "80"})
        await world.press()
        assert world.bought() == {"50", "70", "80"} and library(world) == (3, NAIVE + timedelta(hours=1), None)
        world.library.answers[ONE] = frozenset()
        await world.press()

    run(scenario())
    assert world.bought() == set() and world.state().library_count == 0
    assert "steam library: 2 games, 2 new, 0 gone" in caplog.text and "steam library: 3 games, 2 new, 1 gone" in caplog.text
    assert ONE not in caplog.text


@pytest.mark.parametrize("answer, problem, again", [
    (None, LibraryProblem.HIDDEN, CHECK_EVERY),
    (REFUSED, LibraryProblem.KEY, RETRY_AFTER),
    (DOWN, LibraryProblem.STEAM, RETRY_AFTER),
    (RuntimeError("a bug"), LibraryProblem.STEAM, RETRY_AFTER),
])
def test_a_library_not_read_keeps_its_games_and_does_not_stop_the_wishlist(world, answer, problem, again):
    later = NAIVE + timedelta(hours=7)

    async def scenario():
        await world.save(ONE)
        world.clock.now += timedelta(hours=7)
        world.library.answers[ONE] = answer
        await world.beat()
        assert library(world) == (2, NAIVE, problem) and world.bought() == {"10", "50"}
        assert (world.state().problem, world.state().read_at, world.state().next_check_at) == (None, later, later + again)
        world.library.answers[ONE] = frozenset({"10"})
        await world.press()

    run(scenario())
    assert library(world) == (1, later, None) and world.bought() == {"10"}
    assert world.state().next_check_at == later + CHECK_EVERY


@pytest.mark.parametrize("answer, problem", [
    (SteamError("down"), WishlistProblem.STEAM), (RuntimeError("a bug"), WishlistProblem.STEAM), (None, WishlistProblem.HIDDEN),
])
def test_a_wishlist_not_read_does_not_stop_the_library(world, answer, problem):
    world.steam.answers[ONE] = answer

    run(world.save(ONE))

    assert library(world) == (2, NAIVE, None) and world.bought() == {"10", "50"} and world.state().problem is problem
    hidden = problem is WishlistProblem.HIDDEN
    assert world.state().next_check_at == NAIVE + (CHECK_EVERY if hidden else RETRY_AFTER)


@pytest.mark.parametrize("wishlist, answer, again", [
    (SteamError("down"), DOWN, RETRY_AFTER), (None, REFUSED, RETRY_AFTER), (None, None, CHECK_EVERY),
])
def test_both_not_read(world, wishlist, answer, again):
    world.steam.answers[ONE], world.library.answers[ONE] = wishlist, answer

    run(world.save(ONE))

    assert world.state().next_check_at == NAIVE + again and world.state().read_at is None
    assert world.state().library_read_at is None and world.state().library_problem is not None


def test_a_failure_that_cannot_be_stored_does_not_stop_the_wishlist(world, monkeypatch):
    def broken(*args):
        raise RuntimeError("a bug")

    monkeypatch.setattr(world.tracker._wishlist.library, "_store_problem", broken)
    world.library.answers[ONE] = DOWN

    run(world.save(ONE))

    assert world.state().count == 2 and library(world) == NEVER


# --- the key ---


def test_a_key_that_has_just_appeared_makes_the_check_due_once(world):
    async def scenario():
        world.library.enabled = False
        await world.save(ONE)
        await world.beat()
        assert world.library.asked == [] and library(world) == NEVER and len(world.steam.asked) == 1
        world.library.enabled = True  # the start of the app with the key in `.env`
        world.clock.now += timedelta(minutes=5)
        await world.beat()
        assert world.library.asked == [ONE] and len(world.steam.asked) == 2
        await world.beat()

    run(scenario())
    assert world.library.asked == [ONE] and library(world)[0] == 2


@pytest.mark.parametrize("answer", [None, REFUSED, DOWN])
def test_a_library_that_was_asked_for_in_vain_does_not_make_every_beat_due(world, answer):
    world.library.answers[ONE] = answer

    async def scenario():
        await world.save(ONE)
        await world.beat()

    run(scenario())
    assert world.library.asked == [ONE]


@pytest.mark.parametrize("answer", [frozenset({"10"}), REFUSED])
def test_without_the_key_the_library_is_forgotten_at_the_first_beat_and_the_wishlist_stays(world, answer):
    world.library.answers[ONE] = answer

    async def scenario():
        await world.save(ONE)
        world.library.enabled = False
        assert (await world.tracker.steam_wishlist()).library == LibraryLine()
        next_check_at = world.state().next_check_at
        for _ in range(2):
            await world.beat()
            assert library(world) == NEVER and world.bought() == set()
        assert world.state().next_check_at == next_check_at and world.state().count == 2

    run(scenario())
    assert world.library.asked == [ONE] and world.steam.asked == [ONE]


def test_a_press_without_the_key_forgets_too_and_the_next_check_is_in_six_hours(world):
    world.library.answers[ONE] = REFUSED

    async def scenario():
        await world.save(ONE)
        world.library.enabled = False
        await world.press()

    run(scenario())
    assert library(world) == NEVER and world.state().next_check_at == NAIVE + CHECK_EVERY


# --- the profile ---


def test_another_profile_and_an_empty_field_take_the_library_away(world):
    async def scenario():
        await world.save(ONE)
        world.change("10", outcome=WishlistOutcome.DECLINED)
        world.library.gate = asyncio.Event()
        await world.tracker.save_steam_profile(TWO)
        assert library(world) == NEVER and world.bought() == set()
        world.library.gate.set()
        await world.settle()
        assert world.bought() == {"60"}
        await world.save("")

    run(scenario())
    assert world.state() is None and world.bought() == set() and "10" in world.games()


@pytest.mark.parametrize("answer", [frozenset({"10"}), None, REFUSED, DOWN, RuntimeError("a bug")])
@pytest.mark.parametrize("then", [TWO, ""])
def test_a_profile_changed_during_the_request_gets_nothing_of_it(world, answer, then):
    world.library.answers[ONE] = answer
    world.library.answers[TWO] = DOWN

    async def scenario():
        world.library.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        await asyncio.sleep(0.05)
        await world.tracker.save_steam_profile(then)
        world.library.gate.set()
        await world.settle()

    run(scenario())
    assert world.bought() == set()
    if then:
        assert library(world) == (None, None, LibraryProblem.STEAM) and world.library.asked == [ONE, TWO]
    else:
        assert world.state() is None and world.library.asked == [ONE]


def test_a_stop_between_the_library_and_the_wishlist_leaves_the_check_due(tmp_path):
    url = f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}"
    before = World(url, library=FakeLibrary())

    async def cut():
        await before.save(ONE)
        before.steam.gate = asyncio.Event()
        before.clock.now += timedelta(hours=1)
        await before.tracker.check_steam_wishlist()
        await asyncio.sleep(0.05)
        assert before.state().library_read_at == NAIVE + timedelta(hours=1)

    run(cut())  # the loop ends and cancels the check
    after = World(url, library=FakeLibrary())
    after.clock.now = T0 + timedelta(hours=1, minutes=1)
    run(after.beat())
    assert after.steam.asked == [ONE] and after.state().next_check_at == NAIVE + timedelta(hours=7, minutes=1)


def test_a_large_library_is_stored_whole(world):
    world.library.answers[ONE] = frozenset(str(number) for number in range(1, 40001))  # more than one statement may bind

    async def scenario():
        await world.save(ONE)
        assert len(world.bought()) == 40000
        world.library.answers[ONE] = frozenset({"5"})
        await world.press()

    run(scenario())
    assert world.bought() == {"5"}


def test_an_unchanged_library_is_not_written_anew(world, monkeypatch):
    run(world.save(ONE))
    monkeypatch.setattr(wishlist_store, "insert", lambda *args: pytest.fail("the same games are written again"))
    world.clock.now += timedelta(minutes=1)

    run(world.press())

    assert library(world) == (2, NAIVE + timedelta(minutes=1), None)


# --- the line (table of section 6) ---

NOW = datetime(2026, 12, 24, 15, 0)
READ = datetime(2026, 12, 24, 14, 5)


@pytest.mark.parametrize("count, read_at, problem, line, red", [
    (None, None, None, LIBRARY_READING, False),
    (None, None, LibraryProblem.KEY, LIBRARY_KEY, True),
    (214, READ, LibraryProblem.KEY, LIBRARY_KEY, True),
    (None, None, LibraryProblem.HIDDEN, LIBRARY_HIDDEN, True),
    (214, READ, LibraryProblem.HIDDEN, LIBRARY_HIDDEN, True),
    (None, None, LibraryProblem.STEAM, LIBRARY_FAILED, False),
    (214, READ, LibraryProblem.STEAM, LIBRARY_FAILED, False),
    (0, READ, None, "Библиотека Steam пуста, проверена сегодня в 14:05", False),
    (214, READ, None, "Библиотека Steam: 214 игр, проверена сегодня в 14:05", False),
    (1, READ - timedelta(days=1), None, "Библиотека Steam: 1 игра, проверена вчера в 14:05", False),
    (22, READ, None, "Библиотека Steam: 22 игры, проверена сегодня в 14:05", False),
])
def test_the_lines_of_the_library(count, read_at, problem, line, red):
    assert library_line(count, read_at, problem, now=NOW) == LibraryLine(line, red)


def test_the_words_of_the_lines():
    assert LIBRARY_READING == "Читаю библиотеку Steam…"
    assert LIBRARY_KEY == "Steam не принял ключ. Проверьте STEAM_API_KEY в файле .env"
    assert LIBRARY_HIDDEN == ("Steam не показывает библиотеку. Откройте её: Steam → «Настройки приватности» → "
                              "«Сведения об играх» → «Открытые»")
    assert LIBRARY_FAILED == "Steam не отдал библиотеку, попробую ещё раз через полчаса"


def test_each_line_has_its_own_problem(world):
    async def scenario():
        await world.save(ONE)
        world.library.answers[ONE] = REFUSED
        await world.press()
        key = await world.tracker.steam_wishlist()
        world.library.answers[ONE], world.steam.answers[ONE] = frozenset({"10"}), None
        await world.press()
        hidden = await world.tracker.steam_wishlist()
        world.steam.answers[ONE] = SteamError("down")
        await world.press()
        return key, hidden, await world.tracker.steam_wishlist()

    key, hidden, failed = run(scenario())
    read = LibraryLine("Библиотека Steam: 1 игра, проверена сегодня в 14:05")
    assert key.library.trouble and not key.trouble and key.line == "Вишлист Steam: 2 игры, проверен сегодня в 14:05"
    assert key.short == "вишлист: 2"  # the line under «Игры» does not change
    assert (hidden.line, hidden.trouble, hidden.library) == (HIDDEN, True, read)
    assert (failed.line, failed.library) == (FAILED, read)


def test_the_page_waits_for_the_first_reading_and_a_later_check_leaves_the_line(world):
    async def scenario():
        world.library.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        first = await world.tracker.steam_wishlist()
        world.library.gate.set()
        await world.settle()
        world.library.gate = asyncio.Event()
        await world.tracker.check_steam_wishlist()
        later = await world.tracker.steam_wishlist()
        world.library.gate.set()
        await world.settle()
        return first, later

    first, later = run(scenario())
    assert (first.line, first.library.text, first.running) == (READING, LIBRARY_READING, True)
    assert (later.line, later.running) == (CHECKING, True)
    assert later.library.text == "Библиотека Steam: 2 игры, проверена сегодня в 14:05"


def test_a_key_that_has_just_appeared_reads_as_a_check_about_to_begin(world):
    world.library.enabled = False
    run(world.save(ONE))
    assert run(world.tracker.steam_wishlist()).library == LibraryLine()
    world.library.enabled = True

    block = run(world.tracker.steam_wishlist())
    assert (block.line, block.library.text, block.running) == (CHECKING, LIBRARY_READING, True)


def test_without_a_profile_there_is_no_line(world):
    assert run(world.tracker.steam_wishlist()).library == LibraryLine()


# --- KI-115: a bought expansion (pinned, open) ------------------------------------------------------------------------


def test_a_bought_expansion_is_not_known_as_bought(world):
    """KI-115, as it is now: Steam lists games and no DLC, so only the base game reads as bought and the expansion keeps
    its prices."""
    world = World(library=FakeLibrary(), prices=Looks())
    world.library.answers[ONE] = frozenset({"10"})  # Steam gives the base game alone, though the DLC is bought too
    world.igdb.put(10, game("1", "Hades", steam_id="10", platforms=(6,)))
    world.igdb.put(11, game("2", "Hades: DLC", steam_id="11", platforms=(6,), expansion=STANDALONE, parent=Parent("1", "Hades")))
    base = run(world.tracker.add_title(TitleKind.GAME, "1")).title_id
    expansion = run(world.tracker.add_title(TitleKind.GAME, "2")).title_id

    run(world.save(ONE))

    assert run(world.tracker.title_card(base)).bought is True
    card = run(world.tracker.title_card(expansion))
    assert card.bought is False and card.steam is not None
