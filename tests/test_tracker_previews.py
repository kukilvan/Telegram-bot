"""Tracker core: the look («Просмотр») of a suggestion before adding (spec 9.2c · 5, 4.2) — `Tracker.preview` of each
kind on fake sources, the part of each row of the table of 4.2 (the pure `preview_parts` and the pollers), `None`, the
failures, nothing stored, and `Tracker.known_title`.

Driven through the facade, with in-memory SQLite and a fixed clock; the anime is the real Shikimori adapter over the
saved answers. No network.
"""

import asyncio
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import func, select

from anime_fakes import FakeAniList, FakeShikimori
from app.tracker import preview_parts
from app.tracker.cards import PlatformRow, SourceRef
from app.tracker.core import (
    BadExternalId, PreviewPart, SourceFailed, SourceNotConfigured, TitlePreview, Tracker,
)
from app.tracker.db import create_session_factory
from app.tracker.games import GameState, Release
from app.tracker.models import EpisodeTiming, TitleKind, TrackerBase
from app.tracker.platforms import WORLD
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Episode, Season
from app.tracker.sources.igdb_games import GameSnapshot
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.tracker.sources.tmdb_series import SeriesSnapshot

T0 = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
NOW = T0.replace(tzinfo=None)
JJK = "40748"
IGDB_URL = "https://www.igdb.com/games/hollow-cocoon"

DUNE = MovieSnapshot(
    "438631", "Дюна", "Dune", 2021, ["Фантастика", "Приключения"], "/dune.jpg", "Пол Атрейдес…",
    date(2021, 9, 16), date(2021, 10, 22),
)


def season(number, *days, rough=None):
    episodes = tuple(Episode(n, datetime(*day)) for n, day in enumerate(days, 1))
    if rough is not None:
        episodes = (Episode(1, None, EpisodeTiming.YEAR if rough.month is None else EpisodeTiming.MONTH, rough),)
    return Season(number, f"Сезон {number}", None, episodes)


PROPHECY = SeriesSnapshot(
    "90228", "Дюна: Пророчество", "Dune: Prophecy", 2024, ["Драма"], None, "Сёстры Харконнен…",
    [season(1, (2024, 11, 17), (2024, 11, 24)), season(2, (2026, 11, 17))], "Returning Series",
)


def game(*releases, url=IGDB_URL):
    """Releases of the world region as (IGDB platform, date text)."""
    records = tuple(
        Release(platform=p, region=WORLD, type="full", date=ReleaseDate.parse(d) if d else ReleaseDate())
        for p, d in releases
    )
    return GameState(platforms=tuple(sorted({r.platform for r in records})), releases=records, igdb_url=url)


COCOON = GameSnapshot(
    "7001", "Hollow Cocoon", "Hollow Cocoon", 2027, ["Платформер"], "https://images.igdb.com/cocoon.jpg",
    "Маленький жук…", game((6, "2025-09-04"), (508, "")),
)


class FakeSender:
    async def send(self, message, actions=()):
        pass


class Source:
    """A source of one kind whose snapshots the test writes; it counts what it is asked."""

    def __init__(self, key, *snapshots):
        self.source_key = key
        self.by_id = {s.external_id: s for s in snapshots}
        self.asked = []
        self.failing: Exception | None = None

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        self.asked.append(external_id)
        if self.failing is not None:
            raise self.failing
        return self.by_id.get(external_id)

    async def snapshot_to_add(self, external_id):
        return await self.snapshot(external_id)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def sources():
    return {
        TitleKind.MOVIE: Source("tmdb_movie", DUNE),
        TitleKind.SERIES: Source("tmdb_tv", PROPHECY),
        TitleKind.ANIME: ShikimoriAnimeSource(FakeShikimori(), FakeAniList()),
        TitleKind.GAME: Source("igdb", COCOON),
    }


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory, sources):
    return Tracker(session_factory, clock=lambda: T0, sender=FakeSender(), sources=sources)


def counts(session_factory):
    with session_factory() as session:
        return {t.name: session.scalar(select(func.count()).select_from(t)) for t in TrackerBase.metadata.sorted_tables}


# --- the look through the facade ------------------------------------------------------------------------------------


def test_the_look_of_a_film_holds_what_its_source_knows_and_its_two_dates(tracker, sources):
    look = run(tracker.preview(TitleKind.MOVIE, "438631"))

    assert look == TitlePreview(
        kind=TitleKind.MOVIE, name="Дюна", original_name="Dune", year=2021, genres=("Фантастика", "Приключения"),
        poster_path="/dune.jpg", overview="Пол Атрейдес…", source=SourceRef("tmdb_movie", "438631"),
        part=PreviewPart("Выход", ("В кино — 16 сентября 2021", "Дома — 22 октября 2021")),
    )
    assert sources[TitleKind.MOVIE].asked == ["438631"]  # asked once


def test_the_look_of_a_series_counts_its_seasons_and_says_when_the_last_one_starts(tracker):
    look = run(tracker.preview(TitleKind.SERIES, "90228"))

    assert look.part == PreviewPart("Выход", ("Сезонов: 2 · продолжается", "Сезон 2 — с 17 ноября 2026"))
    assert look.source == SourceRef("tmdb_tv", "90228") and look.overview == "Сёстры Харконнен…"


def test_the_look_of_an_anime_counts_the_seasons_and_films_of_its_whole_chain(tracker):
    look = run(tracker.preview(TitleKind.ANIME, JJK))

    assert look.kind is TitleKind.ANIME and look.source.key == "shikimori" and look.name
    assert look.part.heading == "Выход" and look.part.lines[0].startswith("Сезонов: ")
    assert "фильмов: " in look.part.lines[0]  # the chain of Jujutsu Kaisen has its film


def test_the_look_of_a_game_lists_every_platform_of_the_tracker_with_the_cards_words_and_its_igdb_page(tracker):
    look = run(tracker.preview(TitleKind.GAME, "7001"))

    assert look.part == PreviewPart(
        "Платформы", platforms=(("ПК", "4 сентября 2025"), ("Switch 2", "дата не объявлена")), source_url=IGDB_URL,
    )
    assert look.source == SourceRef("igdb", "7001", IGDB_URL)


def test_a_look_stores_nothing_and_records_no_event(tracker, session_factory):
    before = counts(session_factory)

    for kind, number in ((TitleKind.MOVIE, "438631"), (TitleKind.SERIES, "90228"), (TitleKind.GAME, "7001")):
        assert run(tracker.preview(kind, number)) is not None

    assert counts(session_factory) == before


def test_a_source_with_nothing_at_the_id_gives_none(tracker):
    assert run(tracker.preview(TitleKind.MOVIE, "1")) is None


def test_the_failures_are_those_of_an_add(tracker, sources):
    with pytest.raises(BadExternalId):
        run(tracker.preview(TitleKind.MOVIE, "007"))
    assert sources[TitleKind.MOVIE].asked == []  # no source is asked for a number of none

    sources[TitleKind.MOVIE].failing = ConnectionError("TMDb is down")
    with pytest.raises(SourceFailed):
        run(tracker.preview(TitleKind.MOVIE, "438631"))

    sources[TitleKind.GAME].failing = SourceNotConfigured("igdb")
    with pytest.raises(SourceNotConfigured):
        run(tracker.preview(TitleKind.GAME, "7001"))


def test_a_kind_without_a_source_is_a_key_error(session_factory):
    tracker = Tracker(session_factory, clock=lambda: T0, sender=FakeSender(), sources={})

    with pytest.raises(KeyError):
        run(tracker.preview(TitleKind.MOVIE, "438631"))
    with pytest.raises(KeyError):
        run(tracker.known_title(TitleKind.MOVIE, "438631"))


def test_known_title_finds_a_title_of_the_list_by_its_id_without_asking_the_source(tracker, sources):
    assert run(tracker.known_title(TitleKind.MOVIE, "438631")) is None
    added = run(tracker.add_title(TitleKind.MOVIE, "438631"))
    sources[TitleKind.MOVIE].asked.clear()

    assert run(tracker.known_title(TitleKind.MOVIE, "438631")) == added.title_id
    assert sources[TitleKind.MOVIE].asked == []
    with pytest.raises(BadExternalId):
        run(tracker.known_title(TitleKind.MOVIE, "abc"))


def test_an_anime_is_known_by_any_entry_of_its_chain(tracker):
    added = run(tracker.add_title(TitleKind.ANIME, JJK))
    look = run(tracker.preview(TitleKind.ANIME, JJK))

    assert run(tracker.known_title(TitleKind.ANIME, "51009")) == added.title_id  # the second season of the chain
    assert look is not None


# --- the parts of the table of 4.2 (pure) ---------------------------------------------------------------------------


@pytest.mark.parametrize(("theatrical", "digital", "lines"), [
    (date(2021, 9, 16), date(2021, 10, 22), ("В кино — 16 сентября 2021", "Дома — 22 октября 2021")),
    (date(2021, 9, 16), None, ("В кино — 16 сентября 2021",)),
    (None, date(2021, 10, 22), ("Дома — 22 октября 2021",)),
    (None, None, ("Даты выхода пока нет",)),
])
def test_a_film_shows_the_dates_it_has(theatrical, digital, lines):
    assert preview_parts.film_part(theatrical, digital) == PreviewPart("Выход", lines)


@pytest.mark.parametrize(("status", "head"), [
    ("Returning Series", "Сезонов: 2 · продолжается"),
    ("Ended", "Сезонов: 2 · закончен"),
    ("Canceled", "Сезонов: 2 · закрыт"),
    ("In Production", "Сезонов: 2 · готовится"),
    ("Planned", "Сезонов: 2 · готовится"),
    ("Pilot", "Сезонов: 2"),
    (None, "Сезонов: 2"),
])
def test_a_series_says_its_state_in_a_word(status, head):
    assert preview_parts.series_head(PROPHECY.seasons, status) == head


@pytest.mark.parametrize(("last", "line"), [
    (season(2, (2026, 11, 17)), "Сезон 2 — с 17 ноября 2026"),
    (season(2, rough=ReleaseDate(year=2027)), "Сезон 2 — с 2027"),
    (season(2, rough=ReleaseDate(year=2027, month=3)), "Сезон 2 — с марта 2027"),
    (season(2), None),
])
def test_the_last_season_starts_on_its_first_day_or_its_month_or_year_or_is_not_named(last, line):
    part = preview_parts.seasonal_part("Сезонов: 2", [season(1, (2024, 1, 1)), last], NOW, None, False)

    assert part == PreviewPart("Выход", ("Сезонов: 2",) + ((line,) if line else ()))


def test_an_anime_names_the_next_episode_of_its_schedule_before_the_start_of_its_last_season():
    running = Season(1, "Сезон 1", 12, (Episode(4, datetime(2026, 12, 4, 15)), Episode(5, datetime(2026, 12, 18, 15))))
    finished = [season(1, (2020, 10, 3)), season(2, (2023, 7, 6))]
    head = preview_parts.anime_head(finished, 1)

    assert preview_parts.seasonal_part("h", [running], NOW, timezone.utc, True).lines == ("h", "Серия 5 — 18 декабря 2026")
    assert preview_parts.seasonal_part(head, finished, NOW, None, True).lines == (
        "Сезонов: 2 · фильмов: 1", "Сезон 2 — с 6 июля 2023",
    )


def test_a_count_of_nothing_is_left_out_and_nothing_at_all_is_no_card():
    assert preview_parts.anime_head([season(1)], 0) == "Сезонов: 1"
    assert preview_parts.anime_head([], 2) == "Фильмов: 2"
    assert preview_parts.seasonal_part(preview_parts.anime_head([], 0), [], NOW, None, True) == PreviewPart()


def test_a_game_on_no_platform_of_the_tracker_has_no_card_of_platforms():
    assert preview_parts.platforms_part(()) == PreviewPart()
    rows = (PlatformRow("pc", "ПК", "2027", True),)
    assert preview_parts.platforms_part(rows) == PreviewPart("Платформы", platforms=(("ПК", "2027"),))


def test_the_look_of_a_game_with_no_platform_of_the_tracker_has_no_part(session_factory):
    quest_less = GameSnapshot("7002", "Old", "Old", 1999, game=game((3, "1999-01-01")))  # Linux only
    tracker = Tracker(
        session_factory, clock=lambda: T0, sender=FakeSender(), sources={TitleKind.GAME: Source("igdb", quest_less)},
    )

    assert run(tracker.preview(TitleKind.GAME, "7002")).part == PreviewPart(source_url=IGDB_URL)
