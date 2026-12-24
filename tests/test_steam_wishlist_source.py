"""Reading the Steam wishlist (spec 3 of stage 6.6): the forms of a profile link, the page of a profile, the answers about a
wishlist (items, empty, hidden, a contradiction, every broken shape), and the client: the addresses it asks, the redirects,
the failures. On the saved answers of the stage and an `httpx` transport: no network."""

import asyncio
import json
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from app.providers.steam import MAX_REDIRECTS, SteamError, SteamProvider
from app.tracker.sources.steam_wishlist import (
    SteamWishlistSource, Wish, profile_number, profile_path, read_count, read_items,
)

ANSWERS = Path(__file__).resolve().parent / "fixtures" / "steam"
NUMBER = "76561190000000001"


def saved(name):
    text = (ANSWERS / name).read_text(encoding="utf-8")
    return json.loads(text) if name.endswith(".json") else text


# --- the link ---


@pytest.mark.parametrize("text, path", [
    (f"https://steamcommunity.com/profiles/{NUMBER}", f"profiles/{NUMBER}"),
    (f"https://steamcommunity.com/profiles/{NUMBER}/", f"profiles/{NUMBER}"),
    (f"http://www.steamcommunity.com/profiles/{NUMBER}/wishlist/?l=russian#top", f"profiles/{NUMBER}"),
    ("https://steamcommunity.com/id/primer/", "id/primer"),
    ("steamcommunity.com/id/Primer_1-x", "id/Primer_1-x"),
    ("  www.steamcommunity.com/id/primer?xml=1  ", "id/primer"),
    ("HTTPS://SteamCommunity.com/ID/primer", "id/primer"),
    (f"https://store.steampowered.com/wishlist/profiles/{NUMBER}/", f"profiles/{NUMBER}"),
    ("store.steampowered.com/wishlist/id/primer/#sort=order", "id/primer"),
    (NUMBER, f"profiles/{NUMBER}"),
    (f"\n {NUMBER} ", f"profiles/{NUMBER}"),
    ("steamcommunity.com/id/" + "a" * 32, "id/" + "a" * 32),
])
def test_every_form_of_a_profile_link_is_read(text, path):
    assert profile_path(text) == path


@pytest.mark.parametrize("text", [
    "", "primer", "https://example.com", "https://steamcommunity.com/", "https://steamcommunity.com/id/",
    "https://steamcommunity.com/id/a", "steamcommunity.com/id/" + "a" * 33, "https://steamcommunity.com/id/имя",
    "https://steamcommunity.com/id/a%20b", "https://steamcommunity.com/id/..", "https://steamcommunity.com/groups/valve",
    f"https://steamcommunity.com/profiles/{NUMBER[:-1]}", f"https://steamcommunity.com/profiles/{NUMBER}1",
    "https://steamcommunity.com/profiles/primer", NUMBER[:-1], NUMBER + "1", "٧" * 17,
    f"https://steamcommunity.com.evil.example/profiles/{NUMBER}", f"https://evil.example/steamcommunity.com/profiles/{NUMBER}",
    f"https://evil@steamcommunity.com/profiles/{NUMBER}", f"ftp://steamcommunity.com/profiles/{NUMBER}",
    f"https://store.steampowered.com/profiles/{NUMBER}", "https://store.steampowered.com/app/1145350/",
    "steamcommunity.com/id/primer\nx",
])
def test_anything_else_is_no_profile(text):
    assert profile_path(text) is None


# --- the page of a profile ---


def test_the_number_is_read_from_the_page_and_no_such_profile_is_none():
    assert profile_number(saved("profile.xml")) == NUMBER
    assert profile_number(saved("profile_not_found.xml")) is None


@pytest.mark.parametrize("page", ["", "<html>Sorry!</html>", "<profile><steamID64>123</steamID64></profile>"])
def test_a_page_with_neither_a_number_nor_an_error_is_a_failure(page):
    with pytest.raises(SteamError):
        profile_number(page)


# --- the answers ---


def test_the_items_are_games_with_their_moments_each_number_once():
    answer = {"response": {"items": [
        {"appid": 1145350, "priority": 0, "date_added": 1739719914}, {"appid": 1145350, "date_added": 1},
        {"appid": 5}, {"appid": 6, "date_added": "soon"}, {"appid": 7, "date_added": 0}, {"appid": 8, "date_added": 10**20},
    ]}}

    assert read_items(answer) == (
        Wish("1145350", datetime(2025, 2, 16, 15, 31, 54)), Wish("5", None), Wish("6", None), Wish("7", None), Wish("8", None),
    )
    assert [wish.appid for wish in read_items(saved("wishlist.json"))] == ["1145350", "1332010", "999999999"]


@pytest.mark.parametrize("answer", [
    None, [], "x", {}, {"response": None}, {"response": []}, {"response": {"items": {}}}, {"response": {"items": None}},
    {"response": {"items": [1]}}, {"response": {"items": [{}]}}, {"response": {"items": [{"appid": "5"}]}},
    {"response": {"items": [{"appid": 0}]}}, {"response": {"items": [{"appid": -1}]}}, {"response": {"items": [{"appid": True}]}},
    {"response": {"items": [{"appid": 5}, {"appid": 1.5}]}},
])
def test_a_broken_list_of_games_is_a_failure_as_a_whole(answer):
    with pytest.raises(SteamError):
        read_items(answer)


@pytest.mark.parametrize("answer", [None, {}, {"response": []}, {"response": {"count": None}}, {"response": {"count": "3"}},
                                    {"response": {"count": -1}}, {"response": {"count": True}}])
def test_a_broken_count_is_a_failure(answer):
    with pytest.raises(SteamError):
        read_count(answer)


class FakeSteam:
    def __init__(self, items, count=None):
        self.items, self.count, self.asked = items, count, []

    async def wishlist(self, profile):
        self.asked.append(("items", profile))
        return self.items

    async def wishlist_count(self, profile):
        self.asked.append(("count", profile))
        return self.count


def read(items, count=None):
    fake = FakeSteam(items, count)
    return asyncio.run(SteamWishlistSource(fake).wishlist(NUMBER)), [what for what, _ in fake.asked]


def test_a_wishlist_with_games_is_one_request():
    wishes, asked = read(saved("wishlist.json"))

    assert len(wishes) == 3 and asked == ["items"]


@pytest.mark.parametrize("items", [saved("wishlist_empty_or_hidden.json"), {"response": {"items": []}}])
def test_without_games_the_count_tells_empty_from_hidden(items):
    assert read(items, saved("count_empty.json")) == ((), ["items", "count"])
    assert read(items, saved("count_hidden.json")) == (None, ["items", "count"])


def test_games_counted_but_not_given_are_a_failure():
    with pytest.raises(SteamError):
        read(saved("wishlist_empty_or_hidden.json"), saved("count_shown.json"))


# --- the client ---


def client_with(answer):
    seen = []

    def handle(request):
        seen.append(str(request.url))
        result = answer(request) if callable(answer) else answer
        if isinstance(result, Exception):
            raise result
        return result

    client = SteamProvider()
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(handle))
    return client, seen


def test_the_client_asks_the_wishlist_the_count_and_the_page_by_their_addresses():
    client, seen = client_with(httpx.Response(200, json={"response": {}}))

    async def scenario():
        assert await client.wishlist(NUMBER) == await client.wishlist_count(NUMBER) == {"response": {}}
        await client.profile_page("id/primer")

    asyncio.run(scenario())
    assert seen == [
        f"https://api.steampowered.com/IWishlistService/GetWishlist/v1/?steamid={NUMBER}",
        f"https://api.steampowered.com/IWishlistService/GetWishlistItemCount/v1/?steamid={NUMBER}",
        "https://steamcommunity.com/id/primer/?xml=1",
    ]


@pytest.mark.parametrize("answer", [
    httpx.Response(200, text="<html>"), httpx.Response(302, headers={"location": "https://steamcommunity.com/"}),
    httpx.Response(403), httpx.Response(429), httpx.Response(503), httpx.ReadTimeout("slow"),
])
def test_a_wishlist_that_is_no_json_or_no_200_is_a_failure_that_does_not_name_the_profile(answer):
    client, _ = client_with(answer)

    for ask in (client.wishlist, client.wishlist_count):
        with pytest.raises(SteamError) as caught:
            asyncio.run(ask(NUMBER))
        assert NUMBER not in str(caught.value)


def page(answer):
    client, seen = client_with(answer)
    return asyncio.run(client.profile_page("id/primer")), seen


def test_a_redirect_within_the_site_is_followed():
    def answer(request):
        if request.url.path.startswith("/id/"):
            return httpx.Response(302, headers={"location": f"/profiles/{NUMBER}/?xml=1"})
        return httpx.Response(200, text=saved("profile.xml"))

    text, seen = page(answer)
    assert profile_number(text) == NUMBER and seen[-1] == f"https://steamcommunity.com/profiles/{NUMBER}/?xml=1"


@pytest.mark.parametrize("target", [
    "https://evil.example/", "http://steamcommunity.com/id/primer/", "//evil.example/x", "https://store.steampowered.com/",
    "https://steamcommunity.com.evil.example/", "file:///etc/passwd", "https://[",
])
def test_a_redirect_elsewhere_is_a_failure_and_is_not_asked(target):
    client, seen = client_with(httpx.Response(302, headers={"location": target}))

    with pytest.raises(SteamError):
        asyncio.run(client.profile_page("id/primer"))
    assert len(seen) == 1


def test_a_circle_of_redirects_ends():
    client, seen = client_with(httpx.Response(302, headers={"location": "/id/primer/?xml=1"}))

    with pytest.raises(SteamError):
        asyncio.run(client.profile_page("id/primer"))
    assert len(seen) == MAX_REDIRECTS + 1
