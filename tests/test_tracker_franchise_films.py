"""Which film of the list a film of an anime franchise is (9.2e.04, spec 9.2e · 1, 7.2): every row of the table of years,
the name by `name_key`, several titles of one name, and the card of an anime on the real core — a title of another kind,
the archive, the one read of the films of the list and none for an anime without films."""

import pytest
from sqlalchemy import event

from anime_fakes import FakeAniList, FakeShikimori
from app.tracker import franchise_films
from app.tracker.cards import format_card
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.franchise_films import ListedFilm
from app.tracker.models import TitleStatus
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.tracker.sources.tmdb_series import SeriesSnapshot
from test_web_card import ABYSS, T0, FakeSender, FakeSource, add, run

THIS_YEAR = 2026


def listed(number, name, year, original="", status=TitleStatus.WANT):
    return ListedFilm(number, name, original or name, year, status)


def found(name, year, *films):
    match = franchise_films.match(name, year, films, THIS_YEAR)
    return None if match is None else match.title_id


# --- the years (the table of 7.2) ------------------------------------------------------------------------------------


@pytest.mark.parametrize("film, title, fits", [
    (2021, 2021, True), (2021, 2022, True), (2022, 2021, True), (2021, 2023, False), (2023, 2021, False),
    # not known on one side or on both: only if no known year is before this one
    (2026, None, True), (2027, None, True), (2025, None, False),
    (None, 2026, True), (None, 2027, True), (None, 2025, False),
    (None, None, True),
])
def test_the_years_agree_by_the_table(film, title, fits):
    assert found("Фильм", film, listed(1, "Фильм", title)) == (1 if fits else None)


# --- the name --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", [
    "Магическая битва 0. Фильм", "магическая битва 0 фильм", "Магическая битва 0: Фильм!", "«Магическая битва 0» — фильм",
])
def test_case_and_punctuation_do_not_matter(name):
    assert found(name, 2021, listed(1, "Магическая битва 0. Фильм", 2021)) == 1


def test_the_original_name_counts_too_and_ye_is_yo():
    assert found("Jujutsu Kaisen 0", 2021, listed(1, "Магия", 2021, original="Jujutsu Kaisen 0")) == 1
    assert found("Всё сначала", 2021, listed(1, "Все сначала", 2021)) == 1


def test_another_name_and_a_name_of_signs_only_are_no_film():
    assert found("Магическая битва 0. Фильм", 2021, listed(1, "Магическая битва", 2021)) is None
    assert found("!!!", 2021, listed(1, "???", 2021)) is None
    assert found("Фильм", 2021) is None


# --- several titles --------------------------------------------------------------------------------------------------


def test_of_several_titles_that_fit_the_one_of_exactly_the_year_is_the_film():
    assert found("Фильм", 2021, listed(1, "Фильм", 2020), listed(2, "Фильм", 2021), listed(3, "Фильм", 2022)) == 2


@pytest.mark.parametrize("film, years", [
    (2021, (2020, 2022)), (2021, (2021, 2021)), (None, (2026, 2027)), (None, (None, None)), (2027, (None, None)),
])
def test_several_titles_with_no_single_one_of_the_year_are_none(film, years):
    assert found("Фильм", film, *(listed(n, "Фильм", year) for n, year in enumerate(years, 1))) is None


# --- the card of an anime --------------------------------------------------------------------------------------------

START = "Созданный в Бездне: Начало путешествия"  # 2019
DAWN = "Созданный в Бездне: Рассвет глубокой души"  # 2020
AWAKENING = "Созданный в Бездне: Тайна пробуждения"  # 2026


def film(number, name, year):
    return MovieSnapshot(external_id=number, name=name, original_name=name, year=year, genres=[])


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory):
    series = SeriesSnapshot(external_id="90", name=AWAKENING, original_name=AWAKENING, year=2026, genres=[], seasons=[])
    return Tracker(
        session_factory, clock=lambda: T0, sender=FakeSender(),
        sources={
            "movie": FakeSource("tmdb_movie", film("1", START, 2019), film("2", DAWN, 2020), film("3", "Дюна", 2021)),
            "series": FakeSource("tmdb_tv", series),
            "anime": ShikimoriAnimeSource(FakeShikimori(), FakeAniList()),
        },
    )


def films_of(tracker, anime):
    return {line.name: (line.title_id, line.status) for line in run(tracker.title_card(anime)).franchise_movies}


def test_a_film_of_the_list_is_known_with_its_status_in_the_archive_too(tracker):
    anime = add(tracker, "anime", ABYSS)
    start, dawn = add(tracker, "movie", "1"), add(tracker, "movie", "2")
    run(tracker.mark_watched(dawn))

    films = films_of(tracker, anime)

    assert films[START] == (start, TitleStatus.WANT) and films[DAWN] == (dawn, TitleStatus.WATCHED)
    assert films[AWAKENING] == (None, None)
    assert "Фильмы франшизы: " in format_card(run(tracker.title_card(anime)))  # the bot's card as before


def test_a_title_of_another_kind_is_not_the_film(tracker):
    anime = add(tracker, "anime", ABYSS)
    add(tracker, "series", "90")  # a series named as the film

    assert films_of(tracker, anime)[AWAKENING] == (None, None)


def reads_of_the_films(session_factory, tracker, title_id):
    """How many statements of one card read the titles by their kind."""
    engine = session_factory.kw["bind"]
    seen = []

    def note(conn, cursor, statement, parameters, context, executemany):
        if "titles.original_name" in statement and "titles.kind = ?" in statement:
            seen.append(statement)

    event.listen(engine, "before_cursor_execute", note)
    try:
        run(tracker.title_card(title_id))
    finally:
        event.remove(engine, "before_cursor_execute", note)
    return len(seen)


def test_the_films_of_the_list_are_read_once_and_only_for_an_anime_with_films(session_factory, tracker):
    anime, dune = add(tracker, "anime", ABYSS), add(tracker, "movie", "3")

    assert reads_of_the_films(session_factory, tracker, anime) == 1
    assert reads_of_the_films(session_factory, tracker, dune) == 0
