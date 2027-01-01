"""«Трейлер» and «Обзоры» in the core (ticket 9.2e.06; spec 5 of part 2 of 9.2e): the season to watch next, what a source
is asked, the day in memory, a source that fails, is slow or has no trailers, the packs, and what the card gets.

The real core on in-memory SQLite; the sources are fakes that answer by the ids they are asked."""

import asyncio
import logging
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from anime_fakes import FakeAniList, FakeShikimori
from app.providers.tmdb import TmdbHttpError
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.errors import SourceNotConfigured
from app.tracker.games import EARLY, FULL, GameState, Release
from app.tracker.models import PartRecord, TitleKind
from app.tracker.platforms import WORLD
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import SeasonMark
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.trailers import KEPT_FOR, next_season
from app.tracker.videos import TrailerAsk, TrailerSubject
from season_helpers import season_id
from test_tracker_game_prices import FakeClock, FakeSender, MadeUpGames, T0
from test_web_card import ABYSS, EMPTY, FILM, SHOW, FakeSource, add, run

VIDEO, OTHER = "uJqaGLmZpGo", "NdvqHc56lE0"
WATCH = f"https://www.youtube.com/watch?v={VIDEO}"
PC = 6


class Asked:
    """The part of a fake source that is asked for trailers. `says`: an id of the source, or (id, season) → the video;
    `error` is raised instead; `wait` seconds pass before the answer."""

    TRAILERS_PER_REQUEST = 1

    def __init__(self, *args):
        super().__init__(*args)
        self.says, self.error, self.wait, self.packs = {}, None, 0, []

    async def trailers(self, asks):
        self.packs.append(list(asks))
        if self.wait:
            await asyncio.sleep(self.wait)
        if self.error:
            raise self.error
        return {ask: self.says.get((ask.external_ids[0], ask.season), self.says.get(ask.external_ids[0])) for ask in asks}


class AskedSource(Asked, FakeSource):
    pass


class AskedAnime(Asked, ShikimoriAnimeSource):
    pass


class AskedGames(Asked, MadeUpGames):
    TRAILERS_PER_REQUEST = 50


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def films():
    return AskedSource("tmdb_movie", FILM)


@pytest.fixture
def shows():
    return AskedSource("tmdb_tv", SHOW, EMPTY)


@pytest.fixture
def anime():
    return AskedAnime(FakeShikimori(), FakeAniList())


@pytest.fixture
def games():
    return AskedGames()


@pytest.fixture
def factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(factory, clock, films, shows, anime, games):
    sources = {"movie": films, "series": shows, "anime": anime, "game": games}
    return Tracker(factory, clock=clock, sender=FakeSender(), sources=sources)


def link(tracker, title):
    return run(tracker.trailer_link(title))


def row(tracker, title):
    return run(tracker.title_card(title)).videos


def words(address):
    assert address.startswith("https://www.youtube.com/results?")
    return parse_qs(urlsplit(address).query)["search_query"][0]


def game_out(*releases):
    """A game with these releases on the PC: (type, date text)."""
    return GameState(
        platforms=(PC,), releases=tuple(Release(PC, WORLD, kind, ReleaseDate.parse(day)) for kind, day in releases))


# ---- the season to watch next ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("watched, expected", [
    ({}, None), ({1: False, 2: False}, 1), ({1: True, 2: False, 3: False}, 2), ({1: True, 2: False, 3: True}, 2),
    ({3: True, 1: True, 2: True}, 3),
])
def test_the_season_to_watch_next_is_the_lowest_without_a_mark_else_the_last(watched, expected):
    assert next_season({number: SeasonMark(number, mark) for number, mark in watched.items()}) == expected


def test_a_mark_moves_the_trailer_to_the_next_season_an_announced_one_included(tracker, shows):
    title = add(tracker, "series", "10")
    shows.says = {("10", 1): VIDEO}
    assert link(tracker, title) == WATCH

    for number, text in ((1, "Идущий сезон 2 трейлер"), (2, "Идущий сезон 3 трейлер")):
        run(tracker.set_season_watched(title, season_id(tracker, title, number), True))
        videos = row(tracker, title)
        assert words(videos.trailer) == text and not videos.known  # another season: asked anew

    link(tracker, title)
    assert [ask.season for [ask] in shows.packs] == [1, 3]
    run(tracker.set_season_watched(title, season_id(tracker, title, 1), False))
    assert row(tracker, title).trailer == WATCH  # the mark taken off: season 1 is still in the memory


def test_a_series_without_seasons_is_asked_without_one(tracker, shows):
    title = add(tracker, "series", "12")

    assert words(link(tracker, title)) == "Пустой трейлер"
    assert shows.packs == [[TrailerAsk(TitleKind.SERIES, ("12",), None)]]


def test_an_anime_is_asked_by_the_entries_of_the_parts_of_the_season_in_their_order(tracker, anime, factory):
    title = add(tracker, "anime", ABYSS)
    first = season_id(tracker, title, 1)
    with factory() as session:  # a second part, stored before the first one by its record
        [part] = session.scalars(select(PartRecord).where(PartRecord.season_id == first))
        entry = part.shikimori_id
        part.number = 2
        session.flush()
        session.add(PartRecord(title_id=title, season_id=first, number=1, first_episode=1, shikimori_id="777"))
        session.commit()

    link(tracker, title)

    assert anime.packs == [[TrailerAsk(TitleKind.ANIME, ("777", entry), 1)]]


# ---- the card and the memory -----------------------------------------------------------------------------------------


def test_the_card_has_the_search_until_the_source_was_asked_and_then_the_video(tracker, films):
    title = add(tracker, "movie", "1")
    films.says = {"1": VIDEO}

    before = row(tracker, title)
    assert words(before.trailer) == "Дюна 2021 трейлер" and (before.known, before.reviews) == (False, "")
    assert films.packs == []  # the card itself asks nothing

    assert link(tracker, title) == WATCH
    after = row(tracker, title)
    assert (after.trailer, after.known) == (WATCH, True)


def test_an_answer_none_included_is_kept_for_a_day(tracker, films, clock):
    title = add(tracker, "movie", "1")

    assert words(link(tracker, title)) == "Дюна 2021 трейлер"
    assert row(tracker, title).known  # «none» is an answer: nothing more to ask
    films.says = {"1": VIDEO}
    clock.advance(seconds=KEPT_FOR.total_seconds() - 1)
    link(tracker, title)
    assert len(films.packs) == 1
    clock.advance(seconds=1)
    assert not row(tracker, title).known
    assert link(tracker, title) == WATCH and len(films.packs) == 2


def test_what_is_out_of_date_goes_when_a_new_answer_is_written(tracker, clock):
    film, show = add(tracker, "movie", "1"), add(tracker, "series", "10")
    link(tracker, film)
    clock.advance(days=2)

    link(tracker, show)

    assert [ask.kind for _, ask in tracker._trailers._kept] == [TitleKind.SERIES]  # kept by language too


@pytest.mark.parametrize("error", [TmdbHttpError("TMDb /movie/1?api_key=SECRET failed", 500), RuntimeError("SECRET"), KeyError("x")])
def test_a_failure_is_not_kept_and_is_one_line_without_the_text_of_the_error(tracker, films, error, caplog):
    title = add(tracker, "movie", "1")
    films.error = error

    with caplog.at_level(logging.INFO):
        assert link(tracker, title) is None

    [line] = [r for r in caplog.records if r.getMessage().startswith("trailers")]
    assert "TMDb" in line.getMessage() and "SECRET" not in line.getMessage() and line.exc_info is None
    assert not row(tracker, title).known
    films.error, films.says = None, {"1": VIDEO}
    assert link(tracker, title) == WATCH


@pytest.mark.parametrize("answer", ["https://evil.example/", "javascript:alert(1)", "short", 5])
def test_only_an_id_of_youtube_is_taken_from_a_source(tracker, films, answer):
    title = add(tracker, "movie", "1")
    films.says = {"1": answer}

    assert words(link(tracker, title)) == "Дюна 2021 трейлер"


def test_a_slow_source_is_not_waited_for_longer_than_the_time_given(tracker, films):
    title = add(tracker, "movie", "1")
    films.wait, films.says = 30, {"1": VIDEO}

    async def go():
        return await tracker._trailers.link(title, seconds=0.05)

    assert run(asyncio.wait_for(go(), 5)) is None
    assert not row(tracker, title).known


def test_a_title_that_is_gone_has_no_link(tracker):
    assert link(tracker, 999) is None


def test_a_source_without_trailers_without_keys_or_none_at_all_is_the_search_and_is_not_asked(factory, clock, games):
    films = FakeSource("tmdb_movie", FILM)
    tracker = Tracker(factory, clock=clock, sender=FakeSender(), sources={"movie": films, "game": games})
    games.put("1", game_out((FULL, "2025-01-01")), "Hades II")
    games.error = SourceNotConfigured(TitleKind.GAME)
    film, game = add(tracker, "movie", "1"), add(tracker, "game", "1")

    assert row(tracker, film).known and words(link(tracker, film)) == "Дюна 2021 трейлер"
    assert words(link(tracker, game)) == words(link(tracker, game)) == "Hades II трейлер"
    assert row(tracker, game).known and len(games.packs) == 1
    bare = Tracker(factory, clock=clock, sender=FakeSender())
    assert row(bare, film).known and words(link(bare, film)) == "Дюна 2021 трейлер"


# ---- several together ------------------------------------------------------------------------------------------------


def subjects(kind, *numbers):
    return [TrailerSubject(f"search-{n}", TrailerAsk(kind, (str(n),))) for n in numbers]


def test_the_asks_go_in_the_packs_of_the_source_and_side_by_side(tracker, films, games):
    films.wait = games.wait = 0.2
    films.says, games.says = {"1": VIDEO}, {"60": OTHER}
    asked = subjects(TitleKind.MOVIE, 1, 2, 1) + subjects(TitleKind.GAME, *range(1, 61)) + [TrailerSubject("alone")]

    async def go():
        begun = asyncio.get_running_loop().time()
        return await tracker._trailers.links(asked, 5), asyncio.get_running_loop().time() - begun

    found, took = run(go())

    assert found[:3] == [WATCH, "search-2", WATCH] and found[-1] == "alone"
    assert found[-2] == f"https://www.youtube.com/watch?v={OTHER}" and found[3:-2] == [f"search-{n}" for n in range(1, 60)]
    assert sorted(len(pack) for pack in films.packs) == [1, 1]  # the same ask once
    assert sorted(len(pack) for pack in games.packs) == [10, 50]
    assert took < 0.75  # four requests of 0.2 s one after another would take 0.8


def test_who_failed_or_is_late_gets_the_search_and_the_others_their_video(tracker, films, shows, games):
    films.says, shows.error, games.wait = {"1": VIDEO}, RuntimeError("no"), 30
    asked = subjects(TitleKind.MOVIE, 1) + subjects(TitleKind.SERIES, 2) + subjects(TitleKind.GAME, 3)

    assert run(asyncio.wait_for(tracker._trailers.links(asked, 0.2), 5)) == [WATCH, "search-2", "search-3"]
    assert run(tracker._trailers.links([], 1)) == []


# ---- «Обзоры» --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("releases, shown", [
    ([(FULL, "2025-01-01")], True), ([(EARLY, "2025-01-01"), (FULL, "2028-01-01")], True), ([(FULL, "2028-01-01")], False),
])
def test_reviews_are_offered_for_a_game_that_is_out_early_access_included(tracker, games, releases, shown):
    games.put("1", game_out(*releases), "Hades II")

    videos = row(tracker, add(tracker, "game", "1"))

    assert words(videos.trailer) == "Hades II трейлер"
    assert (words(videos.reviews) if videos.reviews else "") == ("Hades II обзор" if shown else "")


def test_no_other_kind_has_reviews(tracker):
    assert FILM.theatrical_date > date(2026, 12, 1)
    for kind, number in (("series", "10"), ("anime", ABYSS)):  # both are out
        card = run(tracker.title_card(add(tracker, kind, number)))
        assert card.released and card.videos.reviews == ""
