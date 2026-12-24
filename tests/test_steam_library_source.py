"""Reading the Steam library (spec 4.1 of stage 6.7): each row of the table of answers, and the client — the address, the key
in the header alone, a refused key, a key no header can carry, the failures, nothing secret in the log. On the answers of
the stage and an `httpx` transport: no network."""

import asyncio
import json
import logging
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.providers.steam import SteamError, SteamKeyRefused, SteamProvider
from app.tracker.sources.steam_library import SteamLibrarySource, read_library

ANSWERS = Path(__file__).resolve().parent / "fixtures" / "steam"
NUMBER = "76561190000000001"
KEY = "0123456789ABCDEF0123456789ABCDEF"


def saved(name):
    return json.loads((ANSWERS / name).read_text(encoding="utf-8"))


def run(coroutine):
    return asyncio.run(coroutine)


# --- the answer ---


@pytest.mark.parametrize("answer, games", [
    (saved("library_shown.json"), {"220", "620", "476600"}),
    ({"response": {"game_count": 3, "games": [{"appid": 5}, {"appid": 5}, {"appid": 6}]}}, {"5", "6"}),
    ({"response": {"games": [{"appid": 5}]}}, {"5"}),  # the records count, not the count
    ({"response": {"game_count": 9, "games": [{"appid": 5}]}}, {"5"}),
    ({"response": {"game_count": 0}}, set()),
    ({"response": {"game_count": 0, "games": []}}, set()),
    (saved("library_hidden.json"), None),
    ({"response": {"other": 1}}, None),
])
def test_the_games_an_empty_and_a_hidden_library(answer, games):
    assert read_library(answer) == games


@pytest.mark.parametrize("answer", [
    None, [], "x", {}, {"response": None}, {"response": []}, {"response": {"games": None}}, {"response": {"games": {}}},
    {"response": {"game_count": 0, "games": None}}, {"response": {"game_count": 3}}, {"response": {"game_count": 3, "games": []}},
    {"response": {"games": []}}, {"response": {"game_count": None}}, {"response": {"game_count": "0"}},
    {"response": {"game_count": False}}, {"response": {"game_count": -1}}, {"response": {"games": [1]}},
    {"response": {"games": [{}]}}, {"response": {"games": [{"appid": "5"}]}}, {"response": {"games": [{"appid": 0}]}},
    {"response": {"games": [{"appid": -1}]}}, {"response": {"games": [{"appid": True}]}},
    {"response": {"games": [{"appid": 5}, {"appid": 1.5}]}},
])
def test_an_answer_that_cannot_be_read_is_a_failure_as_a_whole(answer):
    with pytest.raises(SteamError) as caught:
        read_library(answer)
    assert not isinstance(caught.value, SteamKeyRefused)


# --- the client ---


def client_with(answer, key=KEY):
    seen = []

    def handle(request):
        seen.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = SteamProvider(key)
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    return client, seen


def test_the_key_goes_in_the_header_and_not_in_the_address_or_the_log(caplog):
    caplog.set_level(logging.DEBUG)
    client, seen = client_with(httpx.Response(200, json=saved("library_shown.json")))

    assert run(SteamLibrarySource(client).library(NUMBER)) == {"220", "620", "476600"}

    [request] = seen
    assert str(request.url) == f"https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?steamid={NUMBER}"
    assert request.headers["x-webapi-key"] == KEY and KEY not in caplog.text


def test_no_other_request_carries_the_key():
    client, seen = client_with(httpx.Response(200, json={"response": {"store_items": []}}))

    async def scenario():
        await client.wishlist(NUMBER)
        await client.wishlist_count(NUMBER)
        await client.profile_page("id/primer")
        await client.store_items(["10"], "il")
        await client.app_details("10")

    run(scenario())
    assert len(seen) == 5 and not any("x-webapi-key" in request.headers for request in seen)


@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_key_is_told_apart_and_only_for_the_library(status):
    client, _ = client_with(httpx.Response(status, text="<html>Unauthorized</html>"))

    with pytest.raises(SteamKeyRefused) as caught:
        run(client.owned_games(NUMBER))
    assert KEY not in repr(caught.value) and NUMBER not in repr(caught.value)
    with pytest.raises(SteamError) as other:
        run(client.wishlist(NUMBER))
    assert not isinstance(other.value, SteamKeyRefused)


@pytest.mark.parametrize("key", [KEY + "ф", KEY + "\n", KEY[:5] + " " + KEY[5:], ""])
def test_a_key_no_header_can_carry_is_refused_without_a_request(key, caplog):
    client, seen = client_with(httpx.Response(200, json={}), key)

    with pytest.raises(SteamKeyRefused) as caught:
        run(client.owned_games(NUMBER))
    assert seen == [] and KEY[5:] not in repr(caught.value) + caplog.text


@pytest.mark.parametrize("answer", [
    httpx.Response(200, text="<html>"), httpx.Response(302, headers={"location": "https://evil.example/"}),
    httpx.Response(400), httpx.Response(429), httpx.Response(503), httpx.ReadTimeout("slow"),
])
def test_anything_else_is_a_failure_that_names_neither_the_profile_nor_the_key(answer):
    client, seen = client_with(answer)

    with pytest.raises(SteamError) as caught:
        run(client.owned_games(NUMBER))
    assert not isinstance(caught.value, SteamKeyRefused) and len(seen) == 1
    assert NUMBER not in repr(caught.value) and KEY not in repr(caught.value)


def test_without_a_key_the_source_is_off():
    assert SteamLibrarySource(SteamProvider(KEY)).enabled and not SteamLibrarySource(SteamProvider()).enabled


def test_the_key_of_the_settings_is_not_required_and_loses_its_outer_spaces(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456789:AAH-secretTokenValue_abcdefghijklmnopqrstuv")
    monkeypatch.setenv("TMDB_API_KEY", "tmdb-test-key")
    monkeypatch.delenv("STEAM_API_KEY", raising=False)
    assert Settings().steam_api_key == ""

    monkeypatch.setenv("STEAM_API_KEY", f"  {KEY}\t")
    assert Settings().steam_api_key == KEY
