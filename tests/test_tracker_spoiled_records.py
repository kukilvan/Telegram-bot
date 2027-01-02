"""One spoiled record does not take a page or a check down: a film whose dates cannot be read (KI-107) and a game whose
state cannot be read (KI-116), each next to sound ones.

Through the facade: fake clock, fake sender, in-memory SQLite, the sources faked.
"""

import logging

import pytest
from sqlalchemy import select

from app.tracker.core import Tracker
from app.tracker.games import GameState
from app.tracker.models import SourceSnapshot, TitleKind
from app.tracker.sources.tmdb_movies import MovieSnapshot
from test_tracker_game_prices import FakeClock, MadeUpGames, naive, run
from test_tracker_list_releases import MOVIE, day, film, make_tracker, put_state, put_title
from test_tracker_price_known_issues import MONDAY, make_tracker as make_price_tracker, price_snapshot
from test_tracker_steam_events import HADES, FakeSender, Looks, add, game
from wishlist_fakes import ONE, FakeLibrary, World, game as steam_game

# the shapes a state can be spoiled in: each fails inside `GameState.from_state` in its own way
SPOILED_STATES = [
    {"platforms": "pc"},  # a number that is no number
    {"platforms": [6], "releases": [{}]},  # a release without its keys
    {"platforms": 5},  # not a list
    {"releases": "garbage"},  # not a list of records
]


@pytest.fixture
def session_factory():
    from app.tracker.db import create_session_factory

    return create_session_factory("sqlite://")


def state_lines(caplog, title_id):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith(f"title {title_id}:")]


def spoil_own(session_factory, title_id, state):
    with session_factory() as session:
        stored = session.scalar(
            select(SourceSnapshot).where(SourceSnapshot.title_id == title_id, SourceSnapshot.source == "igdb")
        )
        stored.state = state
        session.commit()


@pytest.mark.parametrize("state", SPOILED_STATES)
def test_a_spoiled_state_of_a_game_raises_one_kind_of_error(state):
    with pytest.raises(ValueError):
        GameState.from_state(state)


# --- KI-107: a film -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("spoiled_state", [{"theatrical_date": "garbage"}, {"digital_date": 20261001}])
def test_a_spoiled_film_is_skipped_by_the_feed_and_the_list_with_one_line(session_factory, caplog, spoiled_state):
    tracker = make_tracker(session_factory)
    spoiled = put_title(session_factory, "Сломан", MOVIE)
    put_state(session_factory, spoiled, "tmdb_movie", spoiled_state)
    fine = film(session_factory, "Цел", theatrical=day(3))

    with caplog.at_level(logging.WARNING):
        feed = run(tracker.feed())
        rows = {row.id: row for row in run(tracker.list_titles())}
        run(tracker.feed())

    assert [row.title.id for group in feed.upcoming for row in group.rows] == [fine]
    assert set(rows) == {spoiled, fine}
    assert rows[fine].when and not rows[spoiled].when and rows[spoiled].released is False
    assert len(state_lines(caplog, spoiled)) == 1


def test_the_card_of_a_spoiled_film_stays_an_error_and_the_film_can_be_deleted(session_factory):
    tracker = make_tracker(session_factory)
    spoiled = put_title(session_factory, "Сломан", MOVIE)
    put_state(session_factory, spoiled, "tmdb_movie", {"theatrical_date": "garbage"})
    fine = film(session_factory, "Цел", theatrical=day(3))

    with pytest.raises(ValueError):
        run(tracker.title_card(spoiled))
    assert run(tracker.title_card(fine)) is not None

    run(tracker.delete_title(spoiled))
    assert [row.id for row in run(tracker.list_titles())] == [fine]


# --- KI-116: a game -------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("state", SPOILED_STATES)
def test_a_spoiled_game_is_skipped_by_the_price_check_and_keeps_its_price_snapshot(session_factory, caplog, state):
    clock, sender, igdb, steam = FakeClock(MONDAY), FakeSender(), MadeUpGames(), Looks()
    tracker = make_price_tracker(session_factory, clock, sender, igdb, steam)
    run(tracker.set_delivery_rules(tz_name="UTC", workdays=[], quiet_from="00:00", quiet_until="00:00"))
    spoiled = add(tracker, igdb, game(), "1", "Hades II")
    fine = add(tracker, igdb, game(steam_id="2"), "2", "Elden Ring")
    run(tracker.poll_due())
    kept = price_snapshot(session_factory, spoiled)
    spoil_own(session_factory, spoiled, state)
    caplog.clear()

    with caplog.at_level(logging.WARNING):
        for _ in range(2):
            clock.advance(hours=6)
            run(tracker.poll_due())
        listed = [row.id for row in run(tracker.list_titles())]

    assert set(listed) == {spoiled, fine}
    assert price_snapshot(session_factory, fine).observed_at == naive(clock.now)
    assert price_snapshot(session_factory, spoiled).state == kept.state
    assert price_snapshot(session_factory, spoiled).observed_at == kept.observed_at
    assert len([line for line in state_lines(caplog, spoiled) if "prices not checked" in line]) == 1


def test_a_press_keeps_the_price_snapshot_of_a_spoiled_game(session_factory):
    clock, sender, igdb, steam = FakeClock(MONDAY), FakeSender(), MadeUpGames(), Looks()
    tracker = make_price_tracker(session_factory, clock, sender, igdb, steam)
    spoiled = add(tracker, igdb, game(), "1", "Hades II")
    fine = add(tracker, igdb, game(steam_id="2"), "2", "Elden Ring")
    run(tracker.poll_due())
    spoil_own(session_factory, spoiled, {"platforms": "pc"})

    run(tracker.set_platform_playing(fine, "pc", False))  # no «играю здесь» on PC: no prices for the fine game

    assert price_snapshot(session_factory, spoiled) is not None
    assert price_snapshot(session_factory, fine) is None


def test_a_spoiled_game_does_not_stop_the_storing_of_a_changed_library(caplog):
    world = World(library=FakeLibrary(), prices=Looks())
    world.igdb.put(10, steam_game("1", "Hades II", steam_id=HADES, platforms=(6,)))
    title_id = run(world.tracker.add_title(TitleKind.GAME, "1")).title_id
    spoil_own(world.factory, title_id, {"platforms": "pc"})

    with caplog.at_level(logging.WARNING):
        run(world.save(ONE))

    assert world.bought() == {"10", "50"}
    assert world.state().library_problem is None
    assert "the check broke" not in caplog.text


# --- KI-125: a spoiled record does not heal (pinned, open) ------------------------------------------------------------


def test_the_own_poll_of_a_spoiled_film_fails_and_leaves_the_record_as_it_is(session_factory):
    """KI-125, as it is now: the poll reads the stored dates strictly before it writes the new ones, so it never gets to
    mend them."""

    class Tmdb:
        source_key = "tmdb_movie"

        async def snapshot(self, external_id):
            return MovieSnapshot(external_id=external_id, name="Сломан", original_name="Broken", year=2020)

    tracker = Tracker(session_factory, clock=FakeClock(MONDAY), sender=FakeSender(), sources={TitleKind.MOVIE: Tmdb()})
    spoiled = put_title(session_factory, "Сломан", MOVIE)
    put_state(session_factory, spoiled, "tmdb_movie", {"theatrical_date": "garbage"})

    report = run(tracker.poll_due())

    assert report.failed == 1
    with session_factory() as session:
        stored = session.scalar(select(SourceSnapshot).where(SourceSnapshot.title_id == spoiled))
    assert stored.state == {"theatrical_date": "garbage"}
