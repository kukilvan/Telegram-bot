"""The games of the wishlist asked of IGDB by their Steam numbers (spec 4.2 of stage 6.6) on real answers
(`fixtures/igdb/by-steam-numbers.json`, `fixtures/steam/getitems_basic.json`): the query, which record a number means, the
Russian texts of Steam and Steam failing, the number of requests for a big wishlist."""

import asyncio
import json
import pathlib

import httpx
import pytest

from app.providers.igdb import IgdbError
from app.providers.steam import SteamError, SteamProvider
from app.tracker.core import SourceNotConfigured
from app.tracker.sources.igdb_games import IgdbGameSource
from app.tracker.sources.igdb_wishlist import SteamMatch, by_steam_query, steam_numbers, steam_texts
from wishlist_fakes import World

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
STRAY, HADES, NOBODY = "1332010", "1145350", "999999999"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeIgdb:
    def __init__(self, records=None, enabled=True):
        self.records = load("igdb/by-steam-numbers.json") if records is None else records
        self.enabled = enabled
        self.asked = []

    async def games(self, body, *, at_once=False):
        self.asked.append((body, at_once))
        if isinstance(self.records, Exception):
            raise self.records
        return self.records


class FakeSteam:
    def __init__(self, items=None):
        self.items = load("steam/getitems_basic.json")["response"]["store_items"] if items is None else items
        self.asked = []

    async def store_items(self, app_ids, country, *, language="russian", languages=False, basic=False):
        self.asked.append((list(app_ids), country, languages, basic))
        if isinstance(self.items, Exception):
            raise self.items
        return self.items


def ask(*app_ids, igdb=None, steam=None):
    return asyncio.run(IgdbGameSource(igdb or FakeIgdb(), steam or FakeSteam([])).snapshots_by_steam(app_ids))


def record(number, *entries, game_type=0, **more):
    external = [{"uid": uid, "external_game_source": source} for uid, source in entries]
    return {"id": number, "name": f"Game {number}", "game_type": game_type, "external_games": external, **more}


def ids(match):
    return [snapshot.external_id for snapshot in match.snapshots]


def test_real_answers_become_the_games_with_the_russian_texts_of_steam():
    igdb, steam = FakeIgdb(), FakeSteam()

    found = ask(STRAY, HADES, NOBODY, igdb=igdb, steam=steam)

    assert list(found) == [STRAY, HADES, NOBODY]
    assert ids(found[STRAY]) == ["110248"] and ids(found[HADES]) == ["228525"]
    hades = found[HADES].snapshots[0]
    assert (found[HADES].name, hades.name, hades.game.steam_id) == ("Hades II", "Hades II", HADES)
    assert hades.overview.startswith("Обуздайте тёмную магию") and hades.poster_path and hades.game.releases
    assert found[NOBODY] == SteamMatch()
    assert steam.asked == [([STRAY, HADES, NOBODY], "US", False, True)]


def test_the_query_is_one_paced_request_for_all_the_numbers():
    igdb = FakeIgdb()

    ask(STRAY, HADES, igdb=igdb)

    ((body, at_once),) = igdb.asked
    assert body.endswith(
        'where external_games.uid = ("1332010","1145350") & external_games.external_game_source = 1; limit 500;'
    )
    assert not at_once and body.count("fields ") == 1 and "hypes,total_rating_count," in body
    assert "release_dates.date" in body and "language_supports.language" in body  # the snapshot is that of the Поиск
    with pytest.raises(ValueError):  # only numbers go into the query
        by_steam_query("", ['1") | (id = 1'])


def test_a_record_counts_only_by_an_entry_of_steam_with_exactly_that_number():
    records = [
        record(1, ("10", 26), ("99", 1)),  # the number belongs to another store
        record(2, ("100", 1)),
        record(3, ("10", 1)),
        {"id": 4, "external_games": "garbage"}, {"id": 5, "external_games": [None, 7]}, {"name": "no id"}, None,
    ]

    assert ids(ask("10", igdb=FakeIgdb(records))["10"]) == ["3"]
    assert steam_numbers(record(1, ("10", 1), ("11", 1), ("12", 5))) == {"10", "11"}


def test_of_several_records_the_game_itself_then_the_popular_one_then_the_smaller_number():
    steam = ("10", 1)
    records = [
        record(1, steam, game_type=3, hypes=900),  # a bundle
        record(2, steam, version_parent=7, hypes=900),  # an edition
        record(5, steam, total_rating_count=5, hypes=1),
        record(4, steam, hypes=2),
        record(3, steam, hypes=2),
    ]

    assert ids(ask("10", igdb=FakeIgdb(records))["10"]) == ["5", "3", "4", "1", "2"]


def test_a_game_with_two_steam_numbers_is_found_by_both():
    found = ask("10", "11", igdb=FakeIgdb([record(1, ("10", 1), ("11", 1))]))

    assert ids(found["10"]) == ids(found["11"]) == ["1"]


def test_a_record_that_cannot_be_read_costs_only_itself(caplog):
    broken = record(1, ("10", 1), genres=[7])

    found = ask("10", "20", igdb=FakeIgdb([broken, record(2, ("20", 1))]))

    assert found["10"].snapshots == () and ids(found["20"]) == ["2"]
    assert "the record 1 cannot be read" in caplog.text and "Traceback" in caplog.text


def test_steam_failing_leaves_the_names_of_igdb():
    found = ask(HADES, steam=FakeSteam(SteamError("Steam GetItems failed (HTTP 503)", 503)))

    assert found[HADES].name is None and found[HADES].snapshots[0].name == "Hades II"
    assert "Обуздайте" not in found[HADES].snapshots[0].overview


def test_the_texts_of_steam_are_read_softly():
    texts = steam_texts([{"id": 10, "name": "Имя", "basic_info": 7}, {"appid": 11, "success": 15}, {}])

    assert texts["10"] == {"name": "Имя", "short_description": None} and texts["11"]["name"] is None
    odd = ask("10", "11", steam=FakeSteam([{"appid": 10, "name": 7}, {"appid": 11, "name": "  "}]), igdb=FakeIgdb([]))
    assert odd == {"10": SteamMatch(), "11": SteamMatch()}


def test_no_keys_and_a_silent_igdb_are_told_apart():
    with pytest.raises(SourceNotConfigured):
        ask("10", igdb=FakeIgdb(enabled=False))
    with pytest.raises(IgdbError):
        ask("10", igdb=FakeIgdb(IgdbError("down")))


def test_the_client_asks_steam_for_the_names_and_descriptions_alone():
    asked = []

    def answer(request):
        asked.append(json.loads(request.url.params["input_json"]))
        return httpx.Response(200, json={"response": {"store_items": []}})

    async def scenario():
        client = SteamProvider()
        client._client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
        await client.store_items(["10"], "US", basic=True)

    asyncio.run(scenario())
    assert asked[0]["data_request"] == {"include_basic_info": True} and asked[0]["context"]["language"] == "russian"


def test_two_hundred_games_take_two_requests_to_each():
    numbers = range(1, 201)
    igdb, steam = FakeIgdb([record(1000 + n, (str(n), 1)) for n in numbers]), FakeSteam([])
    world = World()
    world.igdb.snapshots_by_steam = IgdbGameSource(igdb, steam).snapshots_by_steam

    asyncio.run(world.read(*numbers))

    assert (len(igdb.asked), len(steam.asked)) == (2, 2) and [len(asked[0]) for asked in steam.asked] == [100, 100]
    assert len(world.titles()) == 200 and set(world.outcomes().values()) == {"added"}
    assert world.texts() == ["🎮 Вишлист Steam подключён: добавил 200 игр в «Хочу поиграть»"]
