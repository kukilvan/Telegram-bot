"""Every source is asked in the language of now and answers in it (spec 2 of stage 8.2): the real clients and adapters on
saved real answers in both languages; the language in the request, the texts, the language of the snapshot, the original
where the language has no text. Russian is asked exactly as before."""

import asyncio
import json
import pathlib

import httpx
import pytest

from app import language
from app.language import Language
from app.providers import shikimori as shikimori_client
from app.providers.shikimori import ENTRY_QUERY
from app.providers.igdb import IgdbError
from app.providers.steam import SteamError, SteamProvider
from app.providers.tmdb import TMDbProvider
from app.tracker.asked_texts import TextsAsk
from app.tracker.sources import igdb_genres
from app.tracker.sources.igdb_games import IgdbGameSource, parse_game
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.tmdb_find import TmdbFindSource
from app.tracker.sources.tmdb_movies import TmdbMovieSource
from app.tracker.sources.tmdb_series import TmdbSeriesSource, parse_show
from anime_fakes import FakeShikimori
from test_igdb_game_source import FakeIgdb, game

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
EN, RU = Language.EN, Language.RU


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def ask(spoken, coroutine_of):
    with language.using(spoken):
        return asyncio.run(coroutine_of())


# --- TMDb ---------------------------------------------------------------------------------------------------------------

TMDB = {
    ("/movie/693134", "ru"): "movie_693134.json", ("/movie/693134", "en-US"): "movie_693134_en.json",
    ("/movie/1875974", "en-US"): "movie_1875974_en.json",
    ("/tv/125988", "ru"): "tv_125988.json", ("/tv/125988", "en-US"): "tv_125988_en.json",
    ("/tv/125988+", "ru"): "tv_125988_with_seasons_1_4.json", ("/tv/125988+", "en-US"): "tv_125988_with_seasons_1_4_en.json",
    ("/search/movie", "ru"): "search_movie_duna.json", ("/search/movie", "en-US"): "search_movie_dune_en.json",
    ("/search/tv", "ru"): "search_tv_ukrytie.json", ("/search/tv", "en-US"): "search_tv_silo_en.json",
}


@pytest.fixture
def tmdb():
    """The real client on the saved answers, by the path and the language asked."""
    asked = []

    def answer(request):
        path, spoken = request.url.path.removeprefix("/3"), request.url.params["language"]
        asked.append((path, spoken))
        if path.startswith("/find/"):
            kind = "movie_693134.json" if spoken == "ru" else "movie_693134_en.json"
            return httpx.Response(200, json={"movie_results": [load(f"tmdb/{kind}")], "tv_results": []})
        seasons = "+" if "season/" in request.url.params.get("append_to_response", "") else ""
        return httpx.Response(200, json=load(f"tmdb/{TMDB[path + seasons, spoken]}"))

    provider = TMDbProvider()
    provider.min_call_interval = 0
    provider._client = httpx.AsyncClient(base_url=provider.BASE_URL, transport=httpx.MockTransport(answer))
    provider.asked = asked
    return provider


@pytest.mark.parametrize("spoken, code, name, genres", [
    (RU, "ru", "Дюна: Часть вторая", ["фантастика", "приключения"]),
    (EN, "en-US", "Dune: Part Two", ["Science Fiction", "Adventure"]),
])
def test_a_film_comes_in_the_language_of_now(tmdb, spoken, code, name, genres):
    source = TmdbMovieSource(tmdb)

    snapshot = ask(spoken, lambda: source.snapshot("693134"))
    found = ask(spoken, lambda: source.suggest("Dune"))
    linked = ask(spoken, lambda: source.suggest_by_id("693134"))
    by_imdb = ask(spoken, lambda: TmdbFindSource(tmdb).suggest_by_imdb("tt15239678"))

    assert (snapshot.language, snapshot.name, snapshot.original_name, snapshot.genres) == (spoken, name, "Dune: Part Two", genres)
    assert next(s.name for s in found if s.external_id == "693134") == linked.name == by_imdb.name == name
    assert {spoken for _, spoken in tmdb.asked} == {code} and len(tmdb.asked) == 4


def test_the_english_poster_and_description_of_a_film_are_its_own(tmdb):
    russian, english = (ask(spoken, lambda: TmdbMovieSource(tmdb).snapshot("693134")) for spoken in (RU, EN))

    assert english.poster_path and english.poster_path != russian.poster_path
    assert english.overview.startswith("Follow the mythic journey")
    assert (english.theatrical_date is None, english.digital_date is None) == (False, False)


def test_a_film_with_no_english_text_comes_with_its_original_name(tmdb):
    snapshot = ask(EN, lambda: TmdbMovieSource(tmdb).snapshot("1875974"))

    assert snapshot.name == snapshot.original_name == "ריסטארט"
    assert snapshot.overview is None and snapshot.poster_path is None and snapshot.language is EN


@pytest.mark.parametrize("spoken, code, name, genres, season", [
    (RU, "ru", "Укрытие", ["НФ и Фэнтези", "драма"], "Сезон 1"), (EN, "en-US", "Silo", ["Sci-Fi & Fantasy", "Drama"], "Season 1"),
])
def test_a_series_and_its_seasons_come_in_the_language_of_now(tmdb, spoken, code, name, genres, season):
    source = TmdbSeriesSource(tmdb)

    snapshot = ask(spoken, lambda: source.snapshot("125988"))
    found = ask(spoken, lambda: source.suggest("Silo"))
    linked = ask(spoken, lambda: source.suggest_by_id("125988"))

    assert (snapshot.language, snapshot.name, snapshot.original_name, snapshot.genres) == (spoken, name, "Silo", genres)
    assert snapshot.seasons[0].name == season and len(snapshot.seasons[0].episodes) == 10
    assert found[0].name == linked.name == name
    assert {spoken for _, spoken in tmdb.asked} == {code} and len(tmdb.asked) == 4


@pytest.mark.parametrize("spoken, name", [(RU, "Сезон 2"), (EN, "Season 2")])
def test_a_season_without_a_name_is_named_in_the_language(spoken, name):
    show = parse_show({"id": 1, "name": "X", "seasons": [{"season_number": 2, "name": ""}]}, {}, spoken)

    assert [season.name for season in show.seasons] == [name]


def test_a_language_changed_while_tmdb_answers_does_not_split_a_snapshot(tmdb):
    """The language is read once, at the start of the call: both requests of a series are in it."""
    source, first = TmdbSeriesSource(tmdb), tmdb.get_tv_show

    async def changing(*args, **kwargs):
        answer = await first(*args, **kwargs)
        language.choose(EN)
        return answer

    tmdb.get_tv_show = changing
    language.choose(RU)
    snapshot = asyncio.run(source.snapshot("125988"))

    assert snapshot.language is RU and {spoken for _, spoken in tmdb.asked} == {"ru"}


def test_a_search_is_in_the_language_of_its_block_whatever_the_app_speaks(tmdb):
    """What an English post and a typo ask for (8.4 of 8.2)."""
    def asked(search):
        async def in_english():
            with language.using(EN):
                return await search()
        return in_english

    for spoken in (RU, EN):
        ask(spoken, asked(lambda: TmdbMovieSource(tmdb).suggest("Dune")))
        ask(spoken, asked(lambda: TmdbSeriesSource(tmdb).suggest("Silo")))

    assert {spoken for _, spoken in tmdb.asked} == {"en-US"}


# --- Shikimori ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("spoken, name, genres, seasons", [
    (RU, "Монолог фармацевта", ["Драма", "Тайна"], ["Монолог фармацевта", "Монолог фармацевта 2", "Монолог фармацевта 3"]),
    (EN, "The Apothecary Diaries", ["Drama", "Mystery"],
     ["The Apothecary Diaries", "The Apothecary Diaries Season 2", "The Apothecary Diaries Season 3"]),
])
def test_an_anime_its_seasons_and_genres_come_in_the_language_of_now(spoken, name, genres, seasons):
    source = ShikimoriAnimeSource(FakeShikimori("kusuriya_genre_names.json"))

    snapshot = ask(spoken, lambda: source.snapshot("58514"))
    linked = ask(spoken, lambda: source.suggest_by_id("54492"))

    assert (snapshot.language, snapshot.name, snapshot.original_name) == (spoken, name, "Kusuriya no Hitorigoto")
    assert (snapshot.genres, [season.name for season in snapshot.seasons]) == (genres, seasons)
    assert snapshot.overview is None and linked.name == name


def test_shikimori_is_asked_for_the_genres_in_both_languages():
    assert "genres { name russian kind }" in ENTRY_QUERY


def test_an_anime_without_an_english_name_has_its_original_one():
    class Shikimori(FakeShikimori):
        async def search_anime(self, query, strict=False):
            return [a for a in load("shikimori/search_apothecary.json")["data"]["animes"] if a["id"] in ("65119", "41488")]

    found = ask(EN, lambda: ShikimoriAnimeSource(Shikimori()).suggest("apothecary"))

    assert [s.name for s in found] == ["Maomao no Hitorigoto 3rd Season", "The Slime Diaries"]


# --- IGDB and Steam -----------------------------------------------------------------------------------------------------


@pytest.fixture
def steam():
    """The real client of Steam on the saved answers of `appdetails` and `GetItems`."""
    asked = []

    def answer(request):
        if "GetItems" in str(request.url):
            spoken = json.loads(request.url.params["input_json"])["context"]["language"]
            asked.append(spoken)
            return httpx.Response(200, json=load("steam/getitems_basic.json" if spoken == "russian" else "steam/getitems_basic_en.json"))
        spoken, app = request.url.params["l"], request.url.params["appids"]
        asked.append(spoken)
        return httpx.Response(200, json=load(f"steam/appdetails_{app}{'' if spoken == 'russian' else '_en'}.json"))

    provider = SteamProvider()
    provider._client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
    provider.asked = asked
    return provider


def test_a_game_is_added_in_english_with_the_name_of_igdb_and_the_description_of_steam(steam):
    snapshot = ask(EN, lambda: IgdbGameSource(FakeIgdb(), steam).snapshot_to_add("1942"))

    assert (snapshot.language, snapshot.name, snapshot.original_name) == (EN, "The Witcher 3: Wild Hunt", "The Witcher 3: Wild Hunt")
    assert "Geralt of Rivia" in snapshot.overview and set(steam.asked) == {"english"}
    assert "Role-playing" in snapshot.genres and not any("Р" in genre for genre in snapshot.genres)


def test_a_game_is_added_in_russian_as_before(steam):
    snapshot = ask(RU, lambda: IgdbGameSource(FakeIgdb(), steam).snapshot_to_add("1942"))

    assert (snapshot.language, snapshot.name) == (RU, "Ведьмак 3: Дикая охота") and "Ролевая" in snapshot.genres
    assert steam.asked[-1] == "russian"


def test_the_search_the_links_and_the_poll_of_games_are_in_english():
    source = IgdbGameSource(FakeIgdb(search="search-the-witcher-3-filtered.json"))

    [found] = ask(EN, lambda: source.suggest("witcher"))
    polled = ask(EN, lambda: source.snapshot("1942"))
    linked = ask(EN, lambda: source.suggest_by_id("1942"))

    assert found.name == linked.name == polled.name == "The Witcher 3: Wild Hunt" and polled.language is EN


def test_the_games_of_the_wishlist_come_with_the_english_texts_of_steam(steam):
    class Igdb(FakeIgdb):
        async def games(self, body, *, at_once=False):
            return [game("hades-2")]

    match = ask(EN, lambda: IgdbGameSource(Igdb(), steam).snapshots_by_steam(["1145350"]))["1145350"]

    assert match.name == "Hades II" and match.snapshots[0].language is EN and set(steam.asked) == {"english"}
    assert match.snapshots[0].overview.startswith("Battle beyond the Underworld")


def test_the_name_of_a_steam_link_is_asked_in_the_language(steam):
    ask(EN, lambda: IgdbGameSource(FakeIgdb(), steam).steam_name("292030"))
    ask(RU, lambda: IgdbGameSource(FakeIgdb(), steam).steam_name("292030"))

    assert steam.asked == ["english", "russian"]


@pytest.mark.parametrize("details", [None, {"name": "X", "short_description": ""}, {"name": "X"}])
def test_without_a_description_in_steam_the_summary_of_igdb_stands(details):
    raw = game("witcher-3")

    assert parse_game(raw, details, language=EN).overview == raw["summary"]


def test_the_genres_of_igdb_have_both_languages():
    clumsy = {
        "Role-playing (RPG)": "Role-playing", "Real Time Strategy (RTS)": "Real-time strategy",
        "Turn-based strategy (TBS)": "Turn-based strategy", "Hack and slash/Beat 'em up": "Hack and slash",
        "Platform": "Platformer", "Quiz/Trivia": "Quiz", "Card & Board Game": "Card and board game",
    }
    for name in igdb_genres.GENRES:
        assert igdb_genres.genre_name(name, EN) == clumsy.get(name, name)
    assert igdb_genres.genre_name("Platform", RU) == "Платформер"
    assert igdb_genres.genre_name("Roguelike", EN) == igdb_genres.genre_name("Roguelike", RU) == "Roguelike"


# --- the texts of many titles at once (the pass of ticket 8.2.02) ---------------------------------------------------------


@pytest.mark.parametrize("spoken, code, film, show, season", [
    (RU, "ru", "Дюна: Часть вторая", "Укрытие", "Сезон 1"), (EN, "en-US", "Dune: Part Two", "Silo", "Season 1"),
])
def test_the_texts_of_films_and_series_take_one_request_each(tmdb, spoken, code, film, show, season):
    films = ask(spoken, lambda: TmdbMovieSource(tmdb).texts([TextsAsk(1, "693134")]))
    shows = ask(spoken, lambda: TmdbSeriesSource(tmdb).texts([TextsAsk(2, "125988")]))

    assert (films.found[1].language, films.found[1].name, shows.found[2].name) == (spoken, film, show)
    assert films.found[1].overview and films.found[1].genres and films.found[1].poster_path and shows.found[2].poster_path
    assert shows.found[2].seasons[1] == season and films.found[1].seasons == {}
    assert tmdb.asked == [("/movie/693134", code), ("/tv/125988", code)]


def test_a_film_tmdb_no_longer_has_is_gone_a_broken_one_unreadable_and_a_failure_is_raised(tmdb):
    answers = {7: (404, {}), 8: (200, {"title": "no id"}), 9: (500, {})}
    tmdb._client = httpx.AsyncClient(base_url=tmdb.BASE_URL, transport=httpx.MockTransport(
        lambda request: httpx.Response(answers[int(request.url.path.rsplit("/", 1)[1])][0], json={"title": "no id"})
    ))
    for source in (TmdbMovieSource(tmdb), TmdbSeriesSource(tmdb)):
        answer = ask(EN, lambda: source.texts([TextsAsk(7, "7"), TextsAsk(8, "8")]))
        assert answer.gone == {7} and set(answer.unreadable) == {8} and answer.found == {}
        with pytest.raises(RuntimeError, match="500"):
            ask(EN, lambda: source.texts([TextsAsk(9, "9")]))


class Shikimori(FakeShikimori):
    async def fetch_texts(self, ids):
        return await self.fetch_entries(ids)


@pytest.mark.parametrize("spoken, name, second, genres", [
    (RU, "Монолог фармацевта", "Монолог фармацевта 2", ("Драма", "Тайна")),
    (EN, "The Apothecary Diaries", "The Apothecary Diaries Season 2", ("Drama", "Mystery")),
])
def test_the_texts_of_anime_are_those_of_their_entries_asked_together(spoken, name, second, genres):
    shikimori = Shikimori("kusuriya_genre_names.json")
    asks = [TextsAsk(1, "54492", ("54492", "58514")), TextsAsk(2, "58514", ("58514",)), TextsAsk(3, "999", ("998",))]

    answer = ask(spoken, lambda: ShikimoriAnimeSource(shikimori).texts(asks))

    assert shikimori.fetched == [["54492", "58514", "999", "998"]] and answer.gone == {3}
    assert (answer.found[1].name, answer.found[1].genres, answer.found[2].name) == (name, genres, second)
    assert answer.found[1].entries == {"54492": name, "58514": second} and answer.found[1].poster_path is None


def test_an_anime_of_more_than_fifty_entries_takes_several_requests():
    shikimori = Shikimori("kusuriya_genre_names.json")
    entries = ("54492", *(str(n) for n in range(1, 120)))

    answer = ask(EN, lambda: ShikimoriAnimeSource(shikimori).texts([TextsAsk(1, "54492", entries)]))

    assert [len(ids) for ids in shikimori.fetched] == [50, 50, 20] and answer.found[1].name == "The Apothecary Diaries"


def test_the_client_of_shikimori_asks_for_the_names_and_the_genres_of_entries(monkeypatch):
    client, asked = shikimori_client.ShikimoriClient(), []

    async def post(query, variables, retries=3):
        asked.append((query, variables))
        return {"data": {"animes": [{"id": "1"}]}} if len(asked) == 1 else None

    monkeypatch.setattr(client, "_post", post)

    assert asyncio.run(client.fetch_texts(["1", "2"])) == [{"id": "1"}]
    assert asked[0][1] == {"ids": "1,2"} and "name russian english genres { name russian kind }" in asked[0][0]
    with pytest.raises(shikimori_client.ShikimoriError):
        asyncio.run(client.fetch_texts(["1"]))


class IgdbTexts:
    """The saved answer about Stray and Hades II, with Russian names of their own added."""

    enabled = True

    def __init__(self, *extra):
        self.records = [*load("igdb/by-steam-numbers.json"), *extra]
        self.asked = []

    async def games(self, body, *, at_once=False):
        self.asked.append((body, at_once))
        return self.records


GAMES_ASKED = [TextsAsk(1, "228525", steam_id="1145350"), TextsAsk(2, "110248", steam_id="1332010"), TextsAsk(3, "5")]


@pytest.mark.parametrize("spoken, described", [(RU, "russian"), (EN, "english")])
def test_the_texts_of_games_take_one_request_to_igdb_and_one_to_steam(steam, spoken, described):
    igdb = IgdbTexts()

    answer = ask(spoken, lambda: IgdbGameSource(igdb, steam).texts(GAMES_ASKED))

    [(body, at_once)] = igdb.asked
    assert "where id = (228525,110248,5); limit 3;" in body and not at_once and steam.asked == [described]
    assert answer.gone == {3} and answer.steam_failure is None and answer.found[1].language is spoken
    assert answer.found[1].name == "Hades II" and answer.found[1].poster_path.startswith("https://images.igdb.com/")
    russian = any("а" <= letter <= "я" for letter in answer.found[1].overview.lower())
    assert russian is (spoken is RU)


def test_steam_silent_leaves_the_games_with_a_number_without_an_answer(steam):
    async def down(*args, **kwargs):
        raise SteamError("down")

    steam.store_items = down
    igdb = IgdbTexts({"id": 5, "name": "Alone"}, {"id": 6, "genres": ["garbage"]})
    asks = [*GAMES_ASKED, TextsAsk(4, "6")]

    answer = ask(EN, lambda: IgdbGameSource(igdb, steam).texts(asks))

    assert set(answer.found) == {3} and set(answer.unreadable) == {4} and answer.gone == frozenset()
    assert isinstance(answer.steam_failure, SteamError)


def test_igdb_silent_fails_the_whole_call_and_without_keys_it_is_not_connected(steam):
    class Down(IgdbTexts):
        async def games(self, body, *, at_once=False):
            raise IgdbError("down", 500)

    with pytest.raises(IgdbError):
        ask(EN, lambda: IgdbGameSource(Down(), steam).texts(GAMES_ASKED))
    assert steam.asked == [] and IgdbGameSource(Down()).connected and not IgdbGameSource(FakeIgdb(enabled=False)).connected
