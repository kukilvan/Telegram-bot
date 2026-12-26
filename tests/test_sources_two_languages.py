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
from app.providers.shikimori import ENTRY_QUERY
from app.providers.steam import SteamProvider
from app.providers.tmdb import TMDbProvider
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


def test_the_english_search_of_a_typo_is_english_in_any_language(tmdb):
    for spoken in (RU, EN):
        ask(spoken, lambda: TmdbMovieSource(tmdb).suggest("Dune", english=True))
        ask(spoken, lambda: TmdbSeriesSource(tmdb).suggest("Silo", english=True))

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
