"""The pages of ticket 04 of stage 8.1 in English (spec 8.1): the frame, the login, the error pages, the Лента, the Список,
the Архив, the Поиск and the look, with their answers to a press, on titles that have English names — no Russian letter
is left; the manifest of each language and `<html lang>`; the `<details>` of the filter panel (KI-103)."""

import json
import re
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import language
from app.language import Language
from app.runtime import Health
from app.tracker import game_rows
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import EARLY, GameState, Release
from app.tracker.models import TitleKind
from app.tracker.platforms import WORLD, Platform
from app.tracker.preview_parts import anime_head, film_part, platforms_part, series_head
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Season
from app.tracker.sources.tmdb_movies import MovieSnapshot, Suggestion
from app.web import create_web_app
from app.web.title_rows import year_and_genres
from test_tracker_series import FakeSeriesSource, show, weekly

PASSWORD = "correct horse battery"
RUSSIAN = re.compile("[А-Яа-яЁё]")
NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
HTMX = {"HX-Request": "true"}
STATIC = Path(__file__).resolve().parent.parent / "app" / "web" / "static"
RELEASES = {"1": date(2026, 12, 22), "2": date(2026, 12, 30), "3": date(2027, 3, 5), "4": date(2028, 5, 1)}
NAMES = {"1": "Arrival", "2": "Gravity", "3": "Sicario", "4": "Prisoners"}


class FakeSender:
    async def send(self, message, actions=()):
        pass


class FakeMovies:
    source_key = "tmdb_movie"

    async def suggest(self, query):
        return [] if query == "nothing" else [
            Suggestion(TitleKind.MOVIE, key, name, f"{name} (original)", RELEASES[key].year) for key, name in NAMES.items()
        ]

    async def snapshot(self, external_id):
        return MovieSnapshot(
            external_id=external_id, name=NAMES[external_id], original_name=f"{NAMES[external_id]} (original)",
            year=RELEASES[external_id].year, genres=["Drama"], theatrical_date=RELEASES[external_id], overview="A film.",
        )


def tracker():
    silo = replace(show("125988", "Silo", Season(1, "Сезон 1", 2, weekly("2023-05-05", 2))), genres=[])
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: NOW, sender=FakeSender(),
        sources={"movie": FakeMovies(), "series": FakeSeriesSource(silo)},
    )


def web(tmp_path, password=PASSWORD, **more):
    health = Health()
    health.bot_running = health.scheduler_running = True
    app = create_web_app(health=health.report, password=password, secret_file=tmp_path / "web_secret", **more)
    return TestClient(app, follow_redirects=False)


@pytest.fixture
def english(tmp_path):
    """A browser signed in to the app in English, with titles that have English names."""
    language.choose(Language.EN)
    client = web(tmp_path, tracker=tracker(), now=lambda: NOW)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    for key in ("1", "2", "3"):
        assert client.post("/titles", data={"kind": "movie", "external_id": key}, headers=HTMX).status_code == 200
    return client


def clean(response, *statuses):
    """The answer, with no Russian letter left in it but the field of the language, which names both in their own."""
    assert response.status_code in (statuses or (200,)), f"{response.status_code}: {response.text[:200]}"
    text = response.text.replace("Language · Язык", "").replace(">Русский</option>", "</option>")
    found = [line.strip() for line in text.splitlines() if RUSSIAN.search(line)]
    assert found == [], f"{response.request.url}: {found[:5]}"
    return response.text


def test_the_login_and_the_pages_that_refuse_are_english(tmp_path):
    language.choose(Language.EN)
    client = web(tmp_path, tracker=tracker())

    page = clean(client.get("/login"))
    assert '<html lang="en">' in page and "<h1>Release tracker</h1>" in page and ">Sign in</button>" in page
    assert "You signed out on all devices" in clean(client.get("/login?out=everywhere"))
    assert "Wrong password. Attempts left" in clean(client.post("/login", data={"password": "no"}), 401)
    answers = [client.post("/login", data={"password": "no"}) for _ in range(20)]
    assert "Too many wrong attempts" in clean(answers[-1], 429)
    clean(client.get("/list"), 303)
    assert "Request refused" in clean(client.post("/logout", headers={"Origin": "http://elsewhere.example"}), 403)
    assert "This does not open like that" in clean(client.get("/logout"), 405)
    assert client.get("/", headers={"Host": "elsewhere.example"}).text == "Unknown site address."


def test_the_app_without_a_password_says_so_in_english(tmp_path):
    language.choose(Language.EN)
    assert "Sign-in is not set up" in clean(web(tmp_path, password="").get("/"), 503)


def test_the_feed_is_english_with_its_rows_and_answers(english):
    page = clean(english.get("/"))
    assert all(word in page for word in (">Feed<", "Recent", "Soon", "Later", "this week", "in 14 days", "came out before the title was added"))
    clean(english.post("/feed/titles/1/watched", headers=HTMX))
    assert "no longer in the list" in clean(english.post("/feed/titles/999/watched", headers=HTMX))
    clean(english.post("/feed/follow", data={"kind": "nope", "external_id": "1"}, headers=HTMX))


def test_the_list_is_english_with_its_filters_choosing_and_deleting(english):
    page = clean(english.get("/list"))
    assert "Whole list" not in page or "Filters" in page
    assert all(word in page for word in ("Newest first", "Want to watch", "Released", "Select and delete several"))
    assert "Nothing found for “zzz”." in clean(english.get("/list?q=zzz"))
    assert "Nothing fits this filter" in clean(english.get("/list?status=dropped"))
    clean(english.get("/list/results?kind=movie&order=name&out=no&status=all", headers=HTMX))
    assert "Tick the titles to delete" in clean(english.get("/list?select=1"))
    clean(english.get("/list/selection?id=1", headers=HTMX))
    assert "Delete 2 titles with all seasons and events? “Arrival”" in clean(english.get("/list/confirm?id=1&id=2", headers=HTMX))
    clean(english.get("/list/confirm?id=1"))
    assert english.post("/list/delete", data={"id": ["1"]}).status_code == 303
    assert "Deleted: “Arrival”" in clean(english.get("/list"))


def test_the_archive_is_english_with_its_groupings_and_scores(english):
    assert "The archive is empty so far" in clean(english.get("/archive"))
    assert english.post("/feed/titles/1/watched", headers=HTMX).status_code == 200
    for group in ("date", "score", "genre", "kind", "status", "year", "name"):
        page = clean(english.get(f"/archive?group={group}"))
        assert "By date" in page and "Rate" in page
    assert "Score 9: “Arrival”" in clean(english.post("/archive/score/1", data={"score": "27"}, headers=HTMX))
    assert "Score removed: “Arrival”" in clean(english.post("/archive/score/1", data={"score": ""}, headers=HTMX))
    assert "There is no such score" in clean(english.post("/archive/score/1", data={"score": "99"}, headers=HTMX))
    assert "Nothing found for “zzz”." in clean(english.get("/archive/results?q=zzz", headers=HTMX))
    english.post("/archive/fold", data={"open": []}, headers=HTMX)


def test_the_search_and_the_look_are_english(english):
    assert "Type a name in Russian or in English" in clean(english.get("/search"))
    assert "Type at least two letters" in clean(english.get("/search/suggestions?kind=movie&q=a", headers=HTMX))
    assert "Nothing found for “nothing”" in clean(english.get("/search/suggestions?kind=movie&q=nothing", headers=HTMX))
    clean(english.get("/search/suggestions?kind=nope&q=ab", headers=HTMX))
    page = clean(english.get("/search?kind=movie&q=ar"))
    assert "Prisoners" in page and 'aria-label="Add"' in page and "In the list · Want to watch" in page
    added = clean(english.post("/titles", data={"kind": "movie", "external_id": "4", "q": "ar"}, headers=HTMX))
    assert "Added to the list: “Prisoners”" in added
    again = english.post("/titles", data={"kind": "movie", "external_id": "4", "q": "ar"}, headers=HTMX)
    assert "already in the list" in clean(again)
    taken = english.post("/search/remove", data={"title_id": "4", "kind": "movie", "external_id": "4"}, headers=HTMX)
    assert "Removed from the list: “Prisoners”" in clean(taken)
    look = clean(english.get("/search/preview?kind=movie&id=4&q=ar"))
    assert "In cinemas — 1 May 2028" in look and "Add to the list" in look and "Open on TMDb" in look
    assert "Seasons: 1" in clean(english.get("/search/preview?kind=series&id=125988&q=silo"))
    clean(english.get("/search/preview?kind=nope&id=4"), 404)
    clean(english.get("/search/preview?kind=movie&id=0x"), 404)


def test_the_error_pages_are_english(english, tmp_path):
    assert "Page not found" in clean(english.get("/no-such-page"), 404)
    page = clean(english.get("/error-check"), 500)
    assert "That did not work" in page and "Release tracker — error details" in page and "Where:" in page
    assert "Show the error text" in clean(english.get("/error-check", headers=HTMX))


def test_the_warning_of_telegram_is_english(tmp_path):
    language.choose(Language.EN)
    client = web(tmp_path, tracker=tracker(), telegram_down=lambda: True)
    client.post("/login", data={"password": PASSWORD})
    assert "The bot is not connected to Telegram" in clean(client.get("/telegram-note"))


def test_the_words_of_the_look_are_english():
    with language.using(Language.EN):
        assert film_part(None, None).lines == ("No release date yet",)
        assert series_head([Season(1, "s", 1, ())], "Canceled") == "Seasons: 1 · canceled"
        assert anime_head([], 2) == "Films: 2"


@pytest.mark.parametrize("chosen, lang, manifest, name", [
    (Language.RU, "ru", "/static/manifest.webmanifest", "Трекер релизов"),
    (Language.EN, "en", "/static/manifest.en.webmanifest", "Release tracker"),
])
def test_the_page_names_its_language_and_links_the_manifest_of_it(tmp_path, chosen, lang, manifest, name):
    language.choose(chosen)
    client = web(tmp_path)
    page = client.get("/login").text

    assert f'<html lang="{lang}">' in page and f'<link rel="manifest" href="{manifest}">' in page
    answer = client.get(manifest)
    assert answer.headers["content-type"].startswith("application/manifest+json")
    assert json.loads(answer.content)["name"] == name and json.loads(answer.content)["lang"] == lang


def test_the_two_manifests_differ_only_in_the_words():
    russian, english = (json.loads((STATIC / name).read_text(encoding="utf-8"))
                        for name in ("manifest.webmanifest", "manifest.en.webmanifest"))
    assert english["short_name"] == "Tracker"
    worded = {"name", "short_name", "lang"}
    assert {k: v for k, v in russian.items() if k not in worded} == {k: v for k, v in english.items() if k not in worded}


def test_the_script_that_copies_picks_its_words_by_the_language_of_the_page():
    script = (STATIC / "copy.js").read_text(encoding="utf-8")
    assert 'document.documentElement.lang === "en"' in script and script.count("say(\"") == 4


def test_the_filter_panel_is_opened_by_a_details_so_enter_and_space_open_it(english):
    page = english.get("/list").text
    assert '<details class="filter-toggle" id="list-filters-open">' in page and '<summary aria-controls="list-panel">' in page
    style = (STATIC / "style.css").read_text(encoding="utf-8")
    assert ".search-card:has(#list-filters-open[open]) .filter-panel { display: block; }" in style
    assert ".filter-toggle:checked" not in style


def test_the_platforms_of_a_game_in_the_look_are_english():
    game = GameState(platforms=(6,), releases=(Release(6, WORLD, EARLY, ReleaseDate.parse("2026-05-06")),))
    with language.using(Language.EN):
        (row,) = game_rows.platform_rows(game, {Platform.PC}, {}, "il", date(2026, 12, 25))
        assert (row.label, row.detail) == ("PC", "date not announced, early access from 6 May 2026")
        assert platforms_part([row]).heading == "Platforms"


def test_the_genres_of_a_row_of_the_archive_have_small_letters_in_english_too():
    assert year_and_genres(2023, ["Science Fiction", "Sci-Fi & Fantasy", "MOBA"]) == "2023 · science fiction, sci-fi & fantasy, MOBA"
    assert year_and_genres(2023, ["Фантастика", "НФ и Фэнтези", "Боевик и Приключения"]) == "2023 · фантастика, НФ и Фэнтези, боевик и Приключения"
