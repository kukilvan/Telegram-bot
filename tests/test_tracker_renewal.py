"""The renewal of the texts TMDb lets nobody keep for ever (ticket 8.3.02, spec 5 of stage 8.3): what is due and what is not,
the archive, both languages, the packs, a source that is silent, a title that is gone, an empty text; texts change and
nothing else does, Settings say nothing. On the `World` of `test_tracker_translation`, whose films and series are kept for
150 days here."""

import asyncio
import logging
from datetime import timedelta

import pytest
from sqlalchemy import event, update

from app import language
from app.tracker.models import SeasonRecord, TitleStatus
from app.tracker.sources.igdb_games import IgdbGameSource
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.tmdb_movies import TmdbMovieSource
from app.tracker.sources.tmdb_series import TmdbSeriesSource
from app.tracker.text_models import TitleText
from test_tracker_translation import ANIME, EN, GAME, MOVIE, NAIVE, RU, SERIES, World

KEPT = timedelta(days=150)


@pytest.fixture
def world():
    world = World()
    for kind in (MOVIE, SERIES):
        world.sources[kind].TEXTS_RENEWED_AFTER = KEPT
    return world


def asked(world, title_id, moment, spoken=RU):
    """The texts of the title were asked at this moment."""
    with world.sessions() as session:
        session.execute(
            update(TitleText).where(TitleText.title_id == title_id, TitleText.language == spoken).values(asked_at=moment)
        )
        session.commit()


def moments(world):
    return world.table("SELECT title_id, language, substr(asked_at, 1, 16) FROM title_texts ORDER BY 1, 2")


def test_only_tmdb_has_texts_to_renew():
    assert TmdbMovieSource.TEXTS_RENEWED_AFTER == TmdbSeriesSource.TEXTS_RENEWED_AFTER == KEPT
    assert not hasattr(IgdbGameSource, "TEXTS_RENEWED_AFTER") and not hasattr(ShikimoriAnimeSource, "TEXTS_RENEWED_AFTER")


def test_films_and_series_never_asked_are_asked_once_and_then_rest(world):
    world.put(MOVIE, 1)
    world.put(SERIES, 2, status=TitleStatus.DROPPED)
    world.put(GAME, 3)
    world.put(ANIME, 4)

    world.beat()

    assert world.calls(MOVIE, SERIES, GAME, ANIME) == [[["1"]], [["2"]], [], []]
    assert world.names() == ["Новое имя 1", "Новое имя 2", "Имя 3", "Имя 4"]
    assert world.table("SELECT DISTINCT poster_path, overview FROM titles WHERE id < 3") == [("/ru.jpg", "about ru")]
    assert [row[2] for row in moments(world)] == ["2026-12-26 12:00", "2026-12-26 12:00", None, None]
    world.beat(days=149)
    assert world.calls(MOVIE, SERIES) == [[["1"]], [["2"]]]


@pytest.mark.parametrize("age, due", [(KEPT, False), (KEPT + timedelta(minutes=1), True)])
def test_a_row_is_renewed_when_it_is_older_than_150_days(world, age, due):
    asked(world, world.put(MOVIE, 1), NAIVE - age)

    world.beat()

    assert world.calls(MOVIE) == [[["1"]] if due else []]


def test_both_languages_are_renewed_each_in_its_own(world):
    film = world.put(MOVIE, 1)
    asked(world, film, NAIVE)
    world.save(EN)  # the English row is asked now
    world.sources[MOVIE].languages.clear()
    asked(world, film, NAIVE - timedelta(days=200), RU)

    world.beat()

    assert world.sources[MOVIE].languages == [RU]  # asked in Russian, though the app speaks English
    assert world.names() == ["Name 1"] and world.rows(RU) == {film: "Новое имя 1"}
    asked(world, film, None, RU)
    asked(world, film, None, EN)
    world.beat()
    assert sorted(world.sources[MOVIE].languages[1:]) == [EN, RU] and world.names() == ["Name 1"]


def test_a_language_the_title_has_no_texts_in_is_not_asked(world):
    world.put(MOVIE, 1)

    world.beat()

    assert world.sources[MOVIE].languages == [RU] and world.rows(EN) == {}


def test_the_translation_goes_first(world):
    world.put(MOVIE, 1)
    world.save(EN)

    assert world.sources[MOVIE].languages == [EN, RU]


def test_ten_go_under_one_lock(world):
    for n in range(25):
        world.put(MOVIE, n)
    seen = []

    async def whole():
        async def poller():
            while len(seen) < 2:
                async with world.tracker._translation.ctx.poll_lock:
                    seen.append(len(world.sources[MOVIE].calls))
                await asyncio.sleep(0)

        await world.tracker.translate_due()
        await asyncio.gather(poller(), world.settle())

    asyncio.run(whole())

    assert all(count in (0, 10, 20, 25) for count in seen) and len(world.sources[MOVIE].calls) == 25


def test_a_renewal_changes_texts_and_nothing_else(world):
    world.put(MOVIE, 1, status=TitleStatus.WATCHED)
    world.put(SERIES, 2)
    queries = (
        "SELECT id, kind, original_name, year, status, tracking_enabled, added_at, status_changed_at, restored_at, score FROM titles",
        "SELECT * FROM source_snapshots", "SELECT id, number, episode_count, watched, score FROM seasons", "SELECT * FROM events",
        "SELECT * FROM delivery_queue", "SELECT * FROM season_parts", "SELECT * FROM settings",
    )
    before = [world.table(query) for query in queries]

    world.beat()

    assert world.names() == ["Новое имя 1", "Новое имя 2"]
    assert [world.table(query) for query in queries] == before and world.sender.sent == []


def test_an_empty_text_keeps_the_old_one(world):
    world.put(MOVIE, 1)
    world.sources[MOVIE].nameless.add("1")

    world.beat()
    world.beat(minutes=5)

    assert world.table("SELECT name, overview FROM titles") == [("Имя 1", "about ru")] and world.rows(RU) == {1: "Имя 1"}
    assert len(world.sources[MOVIE].calls) == 1


def test_a_title_tmdb_no_longer_has_keeps_its_texts_and_is_asked_again_in_150_days(world):
    world.put(SERIES, 1)
    world.sources[SERIES].gone.add("1")
    before = world.table("SELECT * FROM titles"), world.names(SeasonRecord)

    world.beat()

    assert (world.table("SELECT * FROM titles"), world.names(SeasonRecord)) == before and world.rows(RU) == {1: "Имя 1"}
    world.beat(days=150)
    assert len(world.sources[SERIES].calls) == 1
    world.beat(minutes=1)
    assert len(world.sources[SERIES].calls) == 2


def test_a_silent_tmdb_waits_half_an_hour_and_settings_say_nothing(world, caplog):
    for n in (1, 2):
        world.put(MOVIE, n)
    world.sources[MOVIE].fails["1"] = ConnectionError("down")
    quiet = world.block()

    with caplog.at_level(logging.WARNING):
        world.beat()

    assert "translation: TMDb failed" in caplog.text and world.names() == ["Имя 1", "Имя 2"]
    assert world.block() == quiet and world.sender.sent == []
    world.beat(minutes=29)
    assert world.calls(MOVIE) == [[["1"]]]
    world.beat(minutes=1)  # the one that failed goes last, so it holds nobody
    assert world.names() == ["Имя 1", "Новое имя 2"] and world.calls(MOVIE) == [[["1"], ["2"], ["1"]]]


def test_an_answer_that_cannot_be_read_makes_that_title_alone_wait(world):
    for n in (1, 2):
        world.put(MOVIE, n)
    world.sources[MOVIE].broken.add("1")

    world.beat()
    world.beat(minutes=29)

    assert world.names() == ["Имя 1", "Новое имя 2"] and world.calls(MOVIE) == [[["1"], ["2"]]]


def test_a_language_chosen_while_texts_are_renewed_is_followed_after_the_pack(world):
    for n in range(12):
        world.put(MOVIE, n)

    async def choose():
        world.sources[MOVIE].during = None
        await world.choose(EN)

    world.sources[MOVIE].during = choose
    world.beat()

    assert world.sources[MOVIE].languages == [RU] * 10 + [EN] * 12 + [RU] * 2
    assert world.names() == [f"Name {n}" for n in range(12)] and language.current() is EN
    assert world.rows(RU) == {n + 1: f"Новое имя {n}" for n in range(12)}


def test_an_added_title_knows_when_it_was_asked(world):
    """Else every new film would be asked a second time a minute after the add."""
    from test_tracker_title_texts import World as Adding  # its sources have the snapshots of an add

    adding = Adding()
    adding.add("movie")

    with adding.sessions() as session:
        [row] = session.query(TitleText).all()
        assert row.asked_at is not None


def test_nothing_to_renew_is_two_reads_a_minute(world):
    for n in range(20):
        asked(world, world.put(MOVIE, n), NAIVE)
    reads = []
    event.listen(
        world.sessions.kw["bind"], "before_cursor_execute",
        lambda *args: reads.append(args[2]) if args[2].startswith("SELECT") else None,
    )

    world.beat()

    assert len(reads) == 2 and world.tracker._translation._task is None
