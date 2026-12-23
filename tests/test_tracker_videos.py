"""The addresses of YouTube and which video of TMDb is the trailer, pure (ticket 9.2e.06; spec 3, 4.1, 4.2 of part 2 of
9.2e): on the answers of TMDb saved on 2026-12-22 (`fixtures/tmdb/trailers_*.json`) and on made-up ones for the rare cases."""

import asyncio
import json
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.providers.tmdb import VIDEO_LANGUAGES, TMDbProvider
from app.tracker.models import TitleKind
from app.tracker.sources.tmdb_movies import TmdbMovieSource
from app.tracker.sources.tmdb_series import TmdbSeriesSource
from app.tracker.sources.tmdb_videos import film_trailer, series_trailer
from app.tracker.videos import NAME_LIMIT, TrailerAsk, is_video_id, reviews_search, trailer_search, watch_url

FIXTURES = Path(__file__).parent / "fixtures" / "tmdb"
MOVIES = {key.rsplit(" ", 1)[1]: raw for key, raw in json.loads((FIXTURES / "trailers_movies.json").read_text("utf-8")).items()}
SERIES = json.loads((FIXTURES / "trailers_series.json").read_text("utf-8"))
TODAY = date(2026, 12, 22)
# the first days of the seasons, which the saved answers were cut of
PREMIERES = {
    "Укрытие": {1: "2023-05-04", 2: "2024-11-14", 3: "2026-07-03"},
    "Во все тяжкие": {1: "2008-01-20", 5: "2012-07-15"},
    "Гангстерленд": {1: "2025-03-30", 2: "2026-09-18"},
    "Фонари": {1: "2026-08-16"},
    "Задача трех тел": {1: "2024-03-21", 2: None},
    "Гарри Поттер": {1: "2026-12-25"},
}


def words(address):
    parts = urlsplit(address)
    assert (parts.scheme, parts.netloc, parts.path) == ("https", "www.youtube.com", "/results")
    return parse_qs(parts.query)["search_query"][0]


def video(key, *, kind="Trailer", language="en", name="Official Trailer", day="2021-01-01"):
    return {
        "key": (key + "-" * 11)[:11], "site": "YouTube", "official": True, "type": kind, "iso_639_1": language, "name": name,
        "published_at": f"{day}T12:00:00.000Z" if day else None,
    }


def film(*videos, premiere="2021-06-01", language="en"):
    return {"original_language": language, "release_date": premiere, "videos": {"results": list(videos)}}


def chosen(raw, today=TODAY):
    found = film_trailer(raw, today)
    return found.rstrip("-") if found else None


def show(name, season, premieres=None):
    """The answer of `/tv/{id}` for the season as TMDb gives it, put together from the saved blocks."""
    saved = SERIES[name]
    days = PREMIERES[name] if premieres is None else premieres
    raw = {
        "original_language": saved["original_language"], "first_air_date": days[1], "videos": saved["show"],
        "seasons": [{"season_number": number, "air_date": day} for number, day in days.items()],
    }
    if f"season {season}" in saved:
        raw[f"season/{season}/videos"] = saved[f"season {season}"]
    return raw


# ---- the addresses ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("value, good", [
    ("uJqaGLmZpGo", True), ("-_345678901", True), ("uJqaGLmZpG", False), ("uJqaGLmZpGo1", False), ("uJqaGLmZpG/", False),
    ("uJqaGLmZpGж", False), ("uJqaGLmZpGo\n", False), ("", False), (None, False), (12345678901, False),
])
def test_an_id_of_a_video_is_exactly_eleven_signs_of_its_alphabet(value, good):
    assert is_video_id(value) is good
    assert watch_url(value) == (f"https://www.youtube.com/watch?v={value}" if good else None)


def test_the_texts_of_the_search():
    assert words(trailer_search("Дюна", year=2021)) == "Дюна 2021 трейлер"
    assert words(trailer_search("Дюна")) == "Дюна трейлер"
    assert words(trailer_search("Укрытие", season=3)) == "Укрытие сезон 3 трейлер"
    assert words(reviews_search("Hades II")) == "Hades II обзор"


def test_the_name_is_encoded_and_a_long_one_is_cut():
    name = 'Tom & "Jerry" #1 + <b>?=%'

    assert words(trailer_search(name)) == f"{name} трейлер"
    assert not set('&"# <>') & set(trailer_search(name).split("search_query=")[1])
    assert words(reviews_search("я" * 150)) == "я" * NAME_LIMIT + " обзор"


# ---- a film ------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number, expected", [
    ("1170608", "uJqaGLmZpGo"),  # Дюна 3: the Russian one is not official → «Final Trailer», not the teasers after it
    ("271683", None),  # only an unofficial one
    ("1381071", "pWJjYoqVSjQ"),  # a Japanese film: the English one, not «Minus Color» a month after the premiere
    ("438631", "Q6nepw3fskg"),  # an official Russian one: the newest from before the premiere
    ("791523", "bJQGtSeLPII"),
    ("1400940", "KCR-rz0YfD4"),  # «The Plane» is of the type Trailer too, its name does not say so
    ("1255833", "Dw-5ZGapGTQ"),  # not «Buy It on Digital December 1»
    ("216527", None),  # no videos
    ("810693", "Yl_f0sYMaGk"),  # the English ones came after the Japanese premiere: the earliest of them
])
def test_the_trailers_of_the_saved_films(number, expected):
    assert film_trailer(MOVIES[number], TODAY) == expected


def test_without_an_english_one_the_original_language_is_taken_and_no_other():
    raw = MOVIES["810693"]
    japanese = {**raw, "videos": {"results": [v for v in raw["videos"]["results"] if v["iso_639_1"] != "en"]}}

    assert film_trailer(japanese, TODAY) == "e8nij7jRB6M"  # by its type alone: «公開直前PV», the newest before the premiere
    assert film_trailer({**japanese, "original_language": "fr"}, TODAY) is None  # Japanese and Korean are nobody's


def test_the_languages_go_russian_english_original():
    of = [video("it", language="it", name="Trailer"), video("en"), video("ru", language="ru", name="Русский трейлер")]

    assert chosen(film(*of, language="it")) == "ru"
    assert chosen(film(*of[:2], language="it")) == "en"
    assert chosen(film(*of[:1], language="it")) == "it"


def test_a_russian_name_without_the_word_gives_way_to_the_english_trailer():
    assert chosen(film(video("ru", language="ru", name="Уже в кино"), video("en"))) == "en"


@pytest.mark.parametrize("changes", [
    {"official": False}, {"official": None}, {"official": "true"}, {"site": "Vimeo"}, {"key": "short"}, {"key": None}, {"type": "Clip"},
])
def test_what_is_no_official_trailer_of_youtube_is_no_trailer(changes):
    assert film_trailer(film(video("a") | changes), TODAY) is None


def test_a_teaser_only_for_a_film_ahead_without_a_trailer():
    teaser = video("teaser", kind="Teaser", name="Official Teaser")
    russian = video("tizer", kind="Teaser", language="ru", name="Тизер")
    ahead = {"premiere": "2027-01-01"}

    assert chosen(film(teaser, **ahead)) == "teaser" and chosen(film(teaser, russian, **ahead)) == "tizer"
    assert chosen(film(teaser, premiere=None)) == "teaser"  # no date yet: ahead
    assert chosen(film(teaser, video("trailer"), **ahead)) == "trailer"
    assert chosen(film(video("ad", kind="Teaser", name="Now Playing"), **ahead)) is None
    assert chosen(film(teaser)) is None  # out: the search
    assert chosen(film(teaser, premiere=TODAY.isoformat())) is None  # out on the day itself


def test_the_day_of_the_premiere_still_counts_and_an_unknown_day_goes_last():
    of = [video("early", day="2021-05-01"), video("day", day="2021-06-01"), video("late", day="2021-06-02"), video("none", day=None)]

    assert chosen(film(*of)) == "day"
    assert chosen(film(*of[2:])) == "late" and chosen(film(of[3])) == "none"
    assert chosen(film(*of, premiere=None)) == "late"  # no premiere: the newest


@pytest.mark.parametrize("videos", [
    None, [], {}, "x", {"results": None}, {"results": {}}, {"results": [None, 5, "x", {}, {"site": "YouTube", "official": True}]},
])
def test_a_malformed_answer_is_no_video(videos):
    assert film_trailer({"videos": videos}, TODAY) is None
    assert series_trailer({"videos": videos, "season/1/videos": videos, "seasons": videos}, 1, TODAY) is None


# ---- a series ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name, season, expected", [
    ("Гангстерленд", 1, "qKGgw7Ob5f4"),  # only among the videos of the series
    ("Гангстерленд", 2, "VvYl1a1Px5Y"),  # not «Season 2 Midseason Trailer»
    ("Гангстерленд", 3, None),
    ("Фонари", 1, "7UIBOsuUwc4"),  # the season itself has only what came after its first episode
    ("Задача трех тел", 1, "SdvzhCL7vIA"),
    ("Задача трех тел", 2, "KInfw7kCPkc"),  # ahead without a trailer: the teaser, not the recap
    ("Укрытие", 3, "BLBvbMtjyAQ"),
    ("Во все тяжкие", 5, None),  # a teaser of a season long out
    ("Гарри Поттер", 1, "5wUzpKCAD6k"),  # not out for three days more
])
def test_the_trailers_of_the_saved_seasons(name, season, expected):
    assert series_trailer(show(name, season), season, TODAY) == expected


def test_no_season_known_takes_the_videos_of_the_series_by_its_first_day():
    assert series_trailer(show("Гангстерленд", None), None, TODAY) == "qKGgw7Ob5f4"


def test_the_videos_of_the_series_count_for_the_first_season_alone_and_only_from_before_it():
    late = {"results": [video("late", day="2021-07-01")]}
    raw = {"original_language": "en", "videos": late, "seasons": [
        {"season_number": 1, "air_date": "2021-06-01"}, {"season_number": 2, "air_date": "2022-06-01"},
    ]}

    assert series_trailer(raw, 1, TODAY) is None and series_trailer(raw, 2, TODAY) is None
    raw["seasons"][0]["air_date"] = None
    assert series_trailer(raw, 1, TODAY) == "late-------"  # no first day: all of them


# ---- the requests ------------------------------------------------------------------------------------------------------


def asked_of(source_class, asks, answer):
    """What `source_class` answers to `asks` over TMDb's `answer(request)`, and the requests it made."""
    requests = []

    def handle(request):
        requests.append(request)
        return answer(request)

    async def go():
        provider = TMDbProvider()
        provider._client = httpx.AsyncClient(base_url=TMDbProvider.BASE_URL, transport=httpx.MockTransport(handle))
        provider._window_calls.extend([provider._clock()] * provider.max_calls_per_minute)  # full: a paced one would wait
        source = source_class(provider, lambda: datetime(2026, 12, 22, 12, tzinfo=timezone.utc))
        assert source.TRAILERS_PER_REQUEST == 1
        try:
            return await source.trailers(asks)
        finally:
            await provider.aclose()

    return asyncio.run(asyncio.wait_for(go(), 5)), requests


def test_a_film_is_one_request_at_once_with_the_languages():
    ask = TrailerAsk(TitleKind.MOVIE, ("1170608",))

    found, [request] = asked_of(TmdbMovieSource, [ask], lambda _: httpx.Response(200, json=MOVIES["1170608"]))

    assert found == {ask: "uJqaGLmZpGo"} and request.url.path == "/3/movie/1170608"
    assert request.url.params["append_to_response"] == "videos"
    assert request.url.params["include_video_language"] == VIDEO_LANGUAGES and VIDEO_LANGUAGES.startswith("ru,en,ja")


def test_a_season_is_one_request_too_and_a_series_without_one_asks_for_its_own_videos():
    second, none = TrailerAsk(TitleKind.SERIES, ("7",), 2), TrailerAsk(TitleKind.SERIES, ("7",))

    found, requests = asked_of(
        TmdbSeriesSource, [second, none], lambda _: httpx.Response(200, json=show("Гангстерленд", 2)))

    assert found == {second: "VvYl1a1Px5Y", none: "qKGgw7Ob5f4"}
    assert [r.url.path for r in requests] == ["/3/tv/7"] * 2
    assert [r.url.params["append_to_response"] for r in requests] == ["videos,season/2/videos", "videos"]


@pytest.mark.parametrize("source, kind", [(TmdbMovieSource, TitleKind.MOVIE), (TmdbSeriesSource, TitleKind.SERIES)])
def test_a_title_tmdb_does_not_know_has_no_trailer_and_a_failure_is_raised(source, kind):
    ask = TrailerAsk(kind, ("5",))

    assert asked_of(source, [ask], lambda _: httpx.Response(404))[0] == {ask: None}
    for status in (429, 500):
        with pytest.raises(RuntimeError):
            asked_of(source, [ask], lambda _: httpx.Response(status))
