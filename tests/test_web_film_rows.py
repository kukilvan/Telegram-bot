"""«Фильмы франшизы» as links and the Поиск opened from a card (9.2e.04, spec 9.2e · 1, 7.2 and 7.3): the row of a film in
the list and of one that is not, the address of the Поиск with a name of signs and Cyrillic, the back bar of the Поиск
and the number of the card through the suggestions, a change of the kind, «+», «×» and a «Просмотр», the way there and
back as the browser goes it, `inbox` beside `card`, no bar without `card`. The real core with the saved anime and fake
film and series sources."""

import re
from html import unescape
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from anime_fakes import FakeAniList, FakeShikimori
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.tmdb_movies import MovieSnapshot, Suggestion
from app.tracker.models import TitleKind
from test_web_card import ABYSS, T0, FakeSender, FakeSource, add, block, make_client
from test_web_way_back import SITE, Walk
from web_helpers import menu_item

HTMX = {"HX-Request": "true"}
ANIME = "Созданный в Бездне"
START = "Созданный в Бездне: Начало путешествия"
SECOND = "Созданный в бездне: Тайна пробуждения. Часть 2"  # announced, not in TMDb


class FakeFilms(FakeSource):
    """Films that are also found by a part of their name."""

    async def suggest(self, query):
        return [
            Suggestion(TitleKind.MOVIE, s.external_id, s.name, s.original_name, s.year)
            for s in self.by_id.values() if query.casefold() in s.name.casefold()
        ]


@pytest.fixture
def shikimori():
    return FakeShikimori()


@pytest.fixture
def tracker(shikimori):
    film = MovieSnapshot(external_id="1", name=START, original_name="Made in Abyss Movie 1", year=2019, genres=[])
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: T0, sender=FakeSender(),
        sources={
            "movie": FakeFilms("tmdb_movie", film),
            "series": FakeSource("tmdb_tv"),
            "anime": ShikimoriAnimeSource(shikimori, FakeAniList()),
        },
    )


@pytest.fixture
def client(tracker, tmp_path):
    return make_client(tracker, tmp_path)


@pytest.fixture
def anime(tracker):
    return add(tracker, "anime", ABYSS)


def film_rows(html):
    """name → (address, the words under the name) of the rows of «Фильмы франшизы»."""
    found = re.findall(
        r'<li class="row"><a class="film-link" href="([^"]+)"><span class="row-text"><span class="row-name">([^<]+)</span>'
        r'(.*?)</span><span class="suggestion-chevron" aria-hidden="true">›</span></a></li>',
        block(html, "films-heading"), re.S,
    )
    return {
        unescape(name): (unescape(address), " ".join(unescape(re.sub(r"<[^>]+>", " ", rest)).split()))
        for address, name, rest in found
    }


def bar(html):
    """(address, words) of the back bar of the Поиск; None: the page has none."""
    found = re.search(
        r'<nav class="back-bar" aria-label="Поиск">\s*<a class="back-link" href="([^"]+)"><svg\b.*?</svg><span>([^<]*)</span>',
        html, re.S,
    )
    return None if found is None else (found.group(1), unescape(found.group(2)))


def hidden(html, name):
    return re.findall(rf'<input type="hidden" name="{name}" value="([^"]*)">', html)


def query_of(address):
    return {key: values[0] for key, values in parse_qs(urlsplit(address).query).items()}


def look_address(html):
    return unescape(re.search(r'<a class="suggestion-link" href="([^"]+)">', html).group(1))


# --- the rows (7.2) ---------------------------------------------------------------------------------------------------


def test_a_film_not_in_the_list_leads_to_the_search_of_films_with_its_name(client, anime):
    rows = film_rows(client.get(f"/titles/{anime}").text)

    assert len(rows) == 5
    address, words = rows[START]
    assert words == "2019" and urlsplit(address).path == "/search"
    assert query_of(address) == {"kind": "movie", "q": START, "card": str(anime)}
    assert rows[SECOND][1] == "анонсирован"


def test_a_film_of_the_list_says_so_and_leads_to_its_card(client, tracker, anime):
    film = add(tracker, "movie", "1")

    rows = film_rows(client.get(f"/titles/{anime}").text)

    assert rows[START] == (f"/titles/{film}?card={anime}", "2019 ✓ В списке · Хочу посмотреть")
    assert sum("В списке" in words for _, words in rows.values()) == 1


def test_the_address_keeps_signs_and_cyrillic_of_a_name_and_is_cut(tracker, shikimori, client):
    awkward = 'Фильм «А & Б» "1" #2? +3%'
    shikimori.by_id["37514"]["russian"] = awkward
    shikimori.by_id["37515"]["russian"] = "Ы" * 130
    anime = add(tracker, "anime", ABYSS)

    html = client.get(f"/titles/{anime}").text
    rows = film_rows(html)

    assert query_of(rows[awkward][0]) == {"kind": "movie", "q": awkward, "card": str(anime)}
    assert query_of(rows["Ы" * 130][0])["q"] == "Ы" * 100
    page = client.get(rows[awkward][0]).text
    assert unescape(re.search(r'<input id="query" name="q" type="search" value="([^"]*)"', page).group(1)) == awkward


# --- the Поиск opened from a card (7.3) -------------------------------------------------------------------------------


def opened(anime, query=START):
    return f"/search?kind=movie&q={query}&card={anime}"


def test_the_search_has_the_back_bar_the_suggestions_and_the_card_in_its_forms(client, anime):
    html = client.get(opened(anime)).text

    assert bar(html) == (f"/titles/{anime}", ANIME)
    assert html.index('class="back-bar"') < html.index('class="page-heading"')
    assert menu_item(html, "/search") == ("Поиск", True)
    assert hidden(html, "card") == [str(anime), str(anime)]  # the search form and «+»
    assert query_of(look_address(html)) == {"kind": "movie", "id": "1", "q": START, "card": str(anime)}


def test_typing_and_a_change_of_the_kind_keep_the_card_in_the_address(client, anime):
    for kind, query in (("movie", "Создан"), ("series", "Создан"), ("anime", "")):
        answer = client.get("/search/suggestions", params={"kind": kind, "q": query, "card": anime}, headers=HTMX)

        kept = query_of(answer.headers["HX-Replace-Url"])
        assert kept["card"] == str(anime) and kept["kind"] == kind
        assert "back-bar" not in answer.text  # the bar of the page stays where it is


def test_add_and_take_back_keep_the_card(client, anime):
    sent = {"kind": "movie", "external_id": "1", "q": START, "card": str(anime)}

    added = client.post("/titles", data=sent, headers=HTMX).text

    assert hidden(added, "card") == [str(anime)]  # the form of «×»
    title_id = hidden(added, "title_id")[0]
    assert f'<a class="suggestion-link" href="/titles/{title_id}">' in added  # a card opened from a row says «‹ Поиск»
    removed = client.post("/search/remove", data={**sent, "title_id": title_id}, headers=HTMX).text
    assert hidden(removed, "card") == [str(anime)]  # the form of «+»
    assert query_of(look_address(removed))["card"] == str(anime)


@pytest.mark.parametrize("address", ["/titles", "/search/remove"])
def test_without_htmx_the_press_comes_back_to_the_search_with_the_card(client, anime, address):
    data = {"kind": "movie", "external_id": "1", "q": START, "card": str(anime), "title_id": "999"}

    answer = client.post(address, data=data)

    assert answer.status_code == 303
    assert query_of(answer.headers["location"]) == {"kind": "movie", "q": START, "card": str(anime)}


def test_the_look_from_such_a_search_says_the_search_and_goes_and_adds_back_to_it(client, anime):
    search = client.get(opened(anime)).text

    look = client.get(look_address(search)).text

    back = unescape(re.search(r'<a class="back-link" href="([^"]+)">', look).group(1))
    assert "<span>Поиск</span></a>" in look and query_of(back) == {"kind": "movie", "q": START, "card": str(anime)}
    assert bar(client.get(back).text) == (f"/titles/{anime}", ANIME)
    sent = {name: hidden(look, name)[0] for name in ("kind", "external_id", "q", "card", "from")}
    added = client.post("/titles", data=sent)
    assert added.status_code == 303 and added.headers["location"] == back


def test_the_way_from_the_anime_to_a_film_and_back_ends_in_the_list(client, anime):
    walk = Walk(client, "/list").go(f"/titles/{anime}")
    walk.go(film_rows(walk.html)[START][0])
    assert bar(walk.html) == (f"/titles/{anime}", ANIME)
    client.post(
        "/titles", data={"kind": "movie", "external_id": "1", "q": START, "card": str(anime)},
        headers={**HTMX, "Referer": SITE + walk.address},
    )

    walk.go(bar(walk.html)[0])

    address, words = film_rows(walk.html)[START]
    assert words == "2019 ✓ В списке · Хочу посмотреть" and walk.link == ("/list", "Список")
    walk.go(address)
    assert walk.link == (f"/titles/{anime}", ANIME)
    walk.back()
    assert walk.link == ("/list", "Список")


def test_a_card_opened_from_a_row_of_such_a_search_says_the_search(client, tracker, anime):
    film = add(tracker, "movie", "1")
    walk = Walk(client, f"/titles/{anime}").go(opened(anime, quote("Бездне")))

    walk.go(f"/titles/{film}")

    assert walk.link[1] == "Поиск" and query_of(walk.link[0])["card"] == str(anime)


@pytest.mark.parametrize("card", ["", "77", "x", "9" * 40])
def test_the_search_without_a_card_of_the_list_has_no_bar(client, anime, card):
    html = client.get(f"/search?kind=movie&q={START}&card={card}").text

    assert bar(html) is None and hidden(html, "card") == []
    assert bar(client.get("/search").text) is None


def test_an_item_of_the_inbox_beside_the_card_wins_and_the_card_is_dropped(client, anime):
    html = client.get(f"{opened(anime)}&inbox=4").text

    assert bar(html) is None and hidden(html, "card") == []
    answer = client.get(
        "/search/suggestions", params={"kind": "movie", "q": START, "card": anime, "inbox": "4"}, headers=HTMX
    )
    assert "card" not in query_of(answer.headers["HX-Replace-Url"])
