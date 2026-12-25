"""The Steam number of a game whose IGDB record has several (spec 3 of stage 6.7, KI-111): the choice on a real answer of
`GetItems` (`fixtures/steam/getitems_types.json`: a demo, an additional app, an open beta, a number Steam does not
show), the requests to Steam, a silent Steam at a poll and at adding, the pack of the wishlist, and what a number that
changes does to the prices and the languages."""

import json
import logging
import pathlib
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.providers.steam import SteamError
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import GameState
from app.tracker.models import Event, SourceSnapshot, TitleKind
from app.tracker.russian import Support
from app.tracker.sources import steam_numbers
from app.tracker.sources.igdb_games import IgdbGameSource
from test_tracker_game_prices import (
    FakeClock, FakePrices, FakeSender, MadeUpGames, add, history, igdb_says, price_snapshot, run,
)
from test_tracker_russian_check import FakeLanguages

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
ITEMS = json.loads((FIXTURES / "steam" / "getitems_types.json").read_text(encoding="utf-8"))["response"]["store_items"]
MULTIPLAYER, COD = "476620", "476600"
DEMO, HEROES = "3241970", "3105440"
BETA, TRIBES = "1106880", "858820"
HIDDEN = "885160"
T0 = datetime(2026, 11, 9, 12, 0, tzinfo=timezone.utc)


def record(number, *uids, name="Heroes of Might and Magic: Olden Era", **more):
    external = [{"uid": uid, "external_game_source": 1} for uid in uids]
    return {"id": number, "name": name, "game_type": 0, "platforms": [6], "external_games": external, **more}


class Igdb:
    enabled = True

    def __init__(self, *records):
        self.records = list(records)

    async def games(self, body, *, at_once=False):
        return self.records


class Steam:
    """`GetItems` on the saved items; `failing` — it does not answer; `asked` — every request, `details` — `appdetails`."""

    def __init__(self, items=ITEMS):
        self.items = items
        self.failing = False
        self.asked = []
        self.details = []

    async def store_items(self, app_ids, country, *, language="russian", languages=False, basic=False):
        assert len(app_ids) <= 100
        self.asked.append((list(app_ids), country, language, basic))
        if self.failing:
            raise SteamError("Steam GetItems failed: ConnectTimeout")
        return [item for item in self.items if str(item.get("appid") or item.get("id")) in app_ids]

    async def app_details(self, appid):
        self.details.append(appid)
        return None

    @property
    def choices(self):
        return [numbers for numbers, _, language, _ in self.asked if language == "english"]


@pytest.mark.parametrize(
    "name, numbers, number",
    [
        ("Heroes of Might and Magic: Olden Era", (DEMO, HEROES), HEROES),  # a demo first
        ("Call of Duty: WWII", (MULTIPLAYER, COD), COD),  # an additional app first
        ("Tribes of Midgard", (BETA, TRIBES), TRIBES),  # two games, one named as the record
        ("Another Name", (BETA, TRIBES), BETA),  # two games, neither: the first of them
        ("Another Name", (DEMO, TRIBES), TRIBES),  # the only game, whatever its name
        ("Heroes of Might and Magic: Olden Era", (HIDDEN, DEMO), HIDDEN),  # no game at all: the first of IGDB
    ],
)
def test_the_game_among_the_numbers_of_a_record(name, numbers, number):
    records = steam_numbers.several([record(1, *numbers, name=name)])
    assert steam_numbers.choose(records, ITEMS) == {1: number}


def test_a_record_of_steam_is_found_by_its_id_when_its_appid_is_zero():
    items = [{"appid": 0, "id": 5, "success": 1, "type": 0, "name": "Game"}]
    assert steam_numbers.choose({1: ("Game", ("4", "5"))}, items) == {1: "5"}


@pytest.mark.parametrize("name, silent_about, chosen", [
    ("Heroes of Might and Magic: Olden Era", {HEROES}, {}),  # the game itself is missing: not «the demo is all there is»
    ("Heroes of Might and Magic: Olden Era", {DEMO, HEROES}, {}),
    ("Heroes of Might and Magic: Olden Era", {DEMO}, {1: HEROES}),  # the game named as the record is enough
    ("Another Name", {DEMO}, {}),
])
def test_a_number_steam_left_out_of_its_answer_is_not_taken_for_no_game(name, silent_about, chosen):
    items = [item for item in ITEMS if str(item.get("appid") or item.get("id")) not in silent_about]
    assert steam_numbers.choose({1: (name, (DEMO, HEROES))}, items) == chosen


def test_only_the_digit_numbers_of_steam_count_each_once():
    external = [
        None, 7, {"uid": "x1", "external_game_source": 1}, {"uid": "10", "external_game_source": 26},
        {"uid": " 20 ", "external_game_source": 1}, {"uid": "20", "external_game_source": 1},
        {"external_game_source": 1}, {"uid": "30", "external_game_source": 1},
    ]
    assert steam_numbers.numbers_of({"external_games": external}) == ("20", "30")
    assert steam_numbers.numbers_of({"external_games": "garbage"}) == steam_numbers.numbers_of({}) == ()
    assert steam_numbers.several([record(1, "20"), record(2), None, {"external_games": external}]) == {}


@pytest.mark.parametrize("uids", [(), (DEMO,)])
def test_a_record_with_one_number_or_none_asks_steam_nothing(uids):
    steam = Steam()
    source = IgdbGameSource(Igdb(record(1, *uids)), steam)

    snapshot = run(source.snapshot("1"))

    assert steam.asked == [] and not snapshot.steam_unsure
    assert snapshot.game.steam_id == (uids[0] if uids else None)


def test_a_poll_asks_once_in_english_and_takes_the_game():
    steam = Steam()

    snapshot = run(IgdbGameSource(Igdb(record(1, DEMO, HEROES)), steam).snapshot("1"))

    assert snapshot.game.steam_id == HEROES and not snapshot.steam_unsure
    assert steam.asked == [([DEMO, HEROES], "US", "english", True)]


def test_the_texts_at_adding_are_asked_of_the_game_not_of_the_demo():
    steam = Steam()

    snapshot = run(IgdbGameSource(Igdb(record(1, DEMO, HEROES)), steam).snapshot_to_add("1"))

    assert snapshot.game.steam_id == HEROES and steam.details == [HEROES]


def test_a_silent_steam_leaves_the_first_number_of_igdb_with_a_line_in_the_log(caplog):
    caplog.set_level(logging.INFO)
    steam = Steam()
    steam.failing = True
    source = IgdbGameSource(Igdb(record(1, DEMO, HEROES)), steam)

    polled = run(source.snapshot("1"))
    added = run(source.snapshot_to_add("1"))

    assert polled.game.steam_id == added.game.steam_id == DEMO and polled.steam_unsure and steam.details == [DEMO]
    assert "Steam did not say which number is the game, IGDB games [1]" in caplog.text


def test_the_numbers_of_a_pack_of_the_wishlist_are_asked_together():
    steam = Steam()
    records = [record(1, DEMO, HEROES), record(2, BETA, TRIBES, name="Tribes of Midgard"), record(3, "10")]

    found = run(IgdbGameSource(Igdb(*records), steam).snapshots_by_steam([HEROES, TRIBES, "10"]))

    assert [found[number].snapshots[0].game.steam_id for number in (HEROES, TRIBES, "10")] == [HEROES, TRIBES, "10"]
    assert steam.choices == [[DEMO, HEROES, BETA, TRIBES]]


def test_many_numbers_are_asked_a_hundred_a_request_and_none_with_one_each():
    steam = Steam([])
    records = [record(n, str(2 * n), str(2 * n + 1)) for n in range(1, 76)]

    run(IgdbGameSource(Igdb(*records), steam).snapshots_by_steam(["2"]))
    assert [len(numbers) for numbers in steam.choices] == [100, 50]

    steam.asked.clear()
    run(IgdbGameSource(Igdb(record(1, "10")), steam).snapshots_by_steam(["10"]))
    assert steam.choices == []


# --- in the tracker --------------------------------------------------------------------------------------------------


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


def stored_number(session_factory):
    with session_factory() as session:
        return session.scalar(select(SourceSnapshot.state).where(SourceSnapshot.source == "igdb"))["steam_id"]


def test_a_poll_with_a_silent_steam_keeps_the_stored_number(clock, session_factory):
    steam, sender = Steam(), FakeSender()
    source = IgdbGameSource(Igdb(record(1, DEMO, HEROES)), steam)
    tracker = Tracker(session_factory, clock=clock, sender=sender, sources={TitleKind.GAME: source})
    run(tracker.add_title(TitleKind.GAME, "1"))
    assert stored_number(session_factory) == HEROES

    steam.failing = True
    clock.advance(days=8)
    report = run(tracker.poll_due())

    assert report.polled == 1 and report.failed == 0 and len(steam.choices) == 2
    assert stored_number(session_factory) == HEROES and sender.texts == []


def test_a_poll_whose_answer_lacks_the_game_keeps_the_stored_number(clock, session_factory):
    steam = Steam()
    source = IgdbGameSource(Igdb(record(1, DEMO, HEROES)), steam)
    tracker = Tracker(session_factory, clock=clock, sender=FakeSender(), sources={TitleKind.GAME: source})
    run(tracker.add_title(TitleKind.GAME, "1"))

    steam.items = [item for item in ITEMS if str(item["appid"]) != HEROES]
    clock.advance(days=8)
    report = run(tracker.poll_due())

    assert report.polled == 1 and report.failed == 0 and len(steam.choices) == 2
    assert stored_number(session_factory) == HEROES


def test_the_first_number_of_a_silent_adding_is_put_right_by_the_next_poll(clock, session_factory):
    steam = Steam()
    steam.failing = True
    source = IgdbGameSource(Igdb(record(1, DEMO, HEROES)), steam)
    tracker = Tracker(session_factory, clock=clock, sender=FakeSender(), sources={TitleKind.GAME: source})
    run(tracker.add_title(TitleKind.GAME, "1"))
    assert stored_number(session_factory) == DEMO

    steam.failing = False
    clock.advance(days=8)
    run(tracker.poll_due())

    assert stored_number(session_factory) == HEROES


def test_a_changed_number_starts_the_prices_and_the_languages_anew_without_a_message(clock, session_factory):
    igdb, prices, languages, sender = MadeUpGames(), FakePrices(), FakeLanguages(), FakeSender()
    tracker = Tracker(
        session_factory, clock=clock, sender=sender, sources={TitleKind.GAME: igdb}, price_source=prices,
        language_source=languages,
    )
    prices.final["1"] = 500  # ₪5: lower than anything the other number has
    languages.support["1"] = Support(text=False, voice=False)
    languages.support["2"] = Support(text=True, voice=True)
    prices.final["2"], prices.discount["2"] = 13950, (27900, 50)
    title_id = add(tracker, igdb, GameState(steam_id="1", platforms=(6,)))
    run(tracker.poll_due())

    clock.advance(hours=7)  # the price and the Russian checks of the games are due again
    igdb_says(session_factory, igdb, GameState(steam_id="2", platforms=(6,)))
    run(tracker.poll_due())

    with session_factory() as session:
        assert session.scalars(select(Event.type)).all() == []
    assert sender.texts == [] and languages.calls[-1] == ["2"]
    assert price_snapshot(session_factory, title_id).state["appid"] == "2"
    assert [record[0] for record in history(session_factory, title_id)] == ["1", "2"]
    view = run(tracker.title_card(title_id)).steam
    assert "139,50" in view.line and "₪5" not in view.lowest  # the lowest counts the records of the new number only
