"""The translation of the titles after a change of the language (ticket 8.2.02, spec 4 and 9 of stage 8.2), through the
facade on fake sources and a fake clock: the save, the packs and their order, a stop, the failures, a deletion and a
change while a source answers, a language changed without a save; texts change and nothing else does."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event, select, text

from app import language
from app.language import Language
from app.tracker.asked_texts import Texts, TextsAnswer
from app.tracker.core import SettingsChange, Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import (
    ExternalId, MovieRecord, PartRecord, SeasonRecord, SettingRecord, SourceSnapshot, Title, TitleKind, TitleStatus,
)
from app.tracker.text_models import TitleText
from app.tracker.translation_rows import SilentSource, TranslationBlock, translation_block

RU, EN = Language.RU, Language.EN
T0 = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
NAIVE = T0.replace(tzinfo=None)
GAME, ANIME, MOVIE, SERIES = TitleKind.GAME, TitleKind.ANIME, TitleKind.MOVIE, TitleKind.SERIES
KEYS = {GAME: "igdb", ANIME: "shikimori", MOVIE: "tmdb_movie", SERIES: "tmdb_tv"}
PACKS = {GAME: (100, 100), ANIME: (50, 50), MOVIE: (10, 1), SERIES: (10, 1)}


class Source:
    """Answers «<word> <id>» in the language of now. `fails`: a call for one of these ids raises the exception; `gone`,
    `broken`: ids the answer says so about; `steam`: what Steam failed with; `during` runs while it answers."""

    def __init__(self, kind):
        self.kind, self.source_key = kind, KEYS[kind]
        self.TEXTS_PER_PACK, self.TEXTS_PER_CALL = PACKS[kind]
        self.connected = True
        self.calls, self.languages = [], []
        self.fails, self.gone, self.broken, self.nameless = {}, set(), set(), set()
        self.steam, self.during = None, None

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        raise AssertionError("the pass asks for texts alone")

    async def texts(self, asks):
        spoken = language.current()
        self.calls.append([ask.external_id for ask in asks])
        self.languages.append(spoken)
        await asyncio.sleep(0)
        if self.during is not None:
            await self.during()
        for ask in asks:
            if ask.external_id in self.fails:
                raise self.fails[ask.external_id]
        named = {a.title_id: a for a in asks if a.external_id not in self.gone | self.broken and not (self.steam and a.steam_id)}
        return TextsAnswer(
            {
                number: Texts(
                    spoken, None if a.external_id in self.nameless else word(spoken, a.external_id),
                    f"about {spoken}", [f"genre {spoken}"], f"/{spoken}.jpg",
                    seasons={1: f"Season {a.external_id}"}, entries={entry: f"Entry {entry}" for entry in a.entries},
                )
                for number, a in named.items()
            },
            frozenset(a.title_id for a in asks if a.external_id in self.gone),
            {a.title_id: ValueError("garbage") for a in asks if a.external_id in self.broken},
            self.steam if any(a.steam_id for a in asks) else None,
        )


def word(spoken, external_id):
    return f"{'Name' if spoken is EN else 'Новое имя'} {external_id}"


class Sender:
    def __init__(self):
        self.sent = []

    async def send(self, message, actions=()):
        self.sent.append(message)


class World:
    def __init__(self, url="sqlite://", kinds=tuple(TitleKind)):
        self.now, self.sender = T0, Sender()
        self.sources = {kind: Source(kind) for kind in kinds}
        self.sessions = create_session_factory(url)
        self.tracker = self.another()

    def another(self):
        """The core of a new process on the same base."""
        return Tracker(self.sessions, clock=lambda: self.now, sender=self.sender, sources=self.sources)

    def put(self, kind, external_id, status=TitleStatus.WANT, steam_id=None, entries=(), films=()):
        """A Russian title, with its row, as the migration leaves it."""
        with self.sessions() as session:
            title = Title(
                kind=kind, name=f"Имя {external_id}", original_name="Original", genres=["жанр"], overview="о чём", score=27,
                poster_path="/old.jpg", status=status, tracking_enabled=True, added_at=NAIVE, status_changed_at=NAIVE, year=2026,
            )
            session.add(title)
            session.flush()
            session.add(ExternalId(title_id=title.id, source=KEYS[kind], external_id=str(external_id), role="primary"))
            session.add(TitleText(
                title_id=title.id, language=RU, name=title.name, overview="о чём", genres=["жанр"], poster_path="/old.jpg",
            ))
            state = {"steam_id": steam_id} if steam_id else {}
            session.add(SourceSnapshot(
                title_id=title.id, source=KEYS[kind], state=state, observed_at=NAIVE, next_check_at=NAIVE + timedelta(days=9),
            ))
            if kind in (ANIME, SERIES):
                season = SeasonRecord(title_id=title.id, number=1, name="Сезон", names={"ru": "Сезон"}, watched=True, score=24)
                session.add(season)
                session.flush()
                for number, entry in enumerate(entries, 1):
                    session.add(PartRecord(
                        title_id=title.id, season_id=season.id, number=number, first_episode=number, shikimori_id=entry,
                    ))
            for film in films:
                session.add(MovieRecord(title_id=title.id, name="Фильм", names={"ru": "Фильм"}, released=True, shikimori_id=film))
            session.commit()
            return title.id

    async def settle(self):
        """The pass that runs ends."""
        while self.tracker._translation.running:
            await self.tracker._translation._task

    async def choose(self, spoken):
        await self.tracker.save_settings(SettingsChange(language=spoken.value))

    def save(self, spoken):
        async def whole():
            await self.choose(spoken)
            await self.settle()

        asyncio.run(whole())

    def beat(self, **later):
        self.now += timedelta(**later)

        async def whole():
            await self.tracker.translate_due()
            await self.settle()

        asyncio.run(whole())

    def block(self):
        return asyncio.run(self.tracker.translation())

    def names(self, model=Title):
        with self.sessions() as session:
            return list(session.scalars(select(model.name).order_by(model.id)))

    def rows(self, spoken):
        with self.sessions() as session:
            return {r.title_id: r.name for r in session.scalars(select(TitleText).where(TitleText.language == spoken))}

    def table(self, query):
        with self.sessions() as session:
            return [tuple(row) for row in session.execute(text(query))]

    def texts(self):
        return [
            self.table(f"SELECT * FROM {name} ORDER BY 1, 2") for name in ("titles", "title_texts", "seasons", "franchise_movies")
        ]

    def calls(self, *kinds):
        return [self.sources[kind].calls for kind in kinds]


@pytest.fixture
def world():
    return World()


@pytest.fixture
def full(world):
    """One title of each kind: a game with a Steam number, an anime of two parts and a film."""
    world.put(GAME, 1, steam_id="730")
    world.put(ANIME, 10, entries=("10", "11"), films=("12",))
    world.put(MOVIE, 20)
    world.put(SERIES, 30)
    return world


# --- the save and the way back -----------------------------------------------------------------------------------------


def test_a_change_translates_every_kind_with_its_seasons_and_films(full):
    full.save(EN)

    assert full.names() == ["Name 1", "Name 10", "Name 20", "Name 30"]
    assert full.names(SeasonRecord) == ["Entry 10", "Season 30"] and full.names(MovieRecord) == ["Entry 12"]
    assert full.table("SELECT DISTINCT overview, poster_path, genres, language FROM titles") == [
        ("about en", "/en.jpg", '["genre en"]', "en")
    ]
    assert full.calls(GAME, ANIME, MOVIE, SERIES) == [[["1"]], [["10"]], [["20"]], [["30"]]]


def test_back_to_russian_is_at_once_exact_and_asks_nobody(full):
    russian = full.texts()
    full.save(EN)
    asked = full.calls(*TitleKind)
    english, count = full.texts(), sum(map(len, asked))

    asyncio.run(full.choose(RU))  # the pass is not waited for: the save alone does it

    assert full.names() == ["Имя 1", "Имя 10", "Имя 20", "Имя 30"]
    assert full.texts()[0] == russian[0] and full.names(SeasonRecord) == ["Сезон", "Сезон"]
    full.beat()
    full.save(EN)
    assert full.texts() == english and sum(map(len, full.calls(*TitleKind))) == count


def test_the_pass_changes_texts_and_nothing_else(full):
    queries = (
        "SELECT id, kind, original_name, year, status, tracking_enabled, added_at, status_changed_at, restored_at, score FROM titles",
        "SELECT * FROM source_snapshots", "SELECT id, number, episode_count, watched, score FROM seasons", "SELECT * FROM events",
        "SELECT * FROM delivery_queue", "SELECT * FROM season_parts",
    )
    before = [full.table(query) for query in queries]

    full.save(EN)
    full.save(RU)

    assert [full.table(query) for query in queries] == before and full.sender.sent == []


def test_a_save_of_the_same_language_or_of_another_field_starts_nothing(full):
    for change in (SettingsChange(language="ru"), SettingsChange(part_gap_weeks="7")):
        asyncio.run(full.tracker.save_settings(change))

    assert not full.tracker._translation.running and full.tracker._translation._task is None


def test_a_refused_save_turns_nothing(full):
    full.save(EN)
    with pytest.raises(Exception, match="."):
        asyncio.run(full.tracker.save_settings(SettingsChange(language="ru", part_gap_weeks="999")))

    assert language.current() is EN and full.names()[0] == "Name 1"


# --- the packs ----------------------------------------------------------------------------------------------------------


def test_the_packs_and_their_order(world):
    """Games, then anime, then films with series; in each the archive last, then by number."""
    order = []
    for source in world.sources.values():
        original = source.texts

        async def noting(asks, source=source, original=original):
            order.append((source.kind, len(asks)))
            return await original(asks)

        source.texts = noting
    world.put(SERIES, 500)
    for n in range(12):
        world.put(MOVIE, n, status=TitleStatus.WATCHED if n == 0 else TitleStatus.WANT)
    for n in range(3):
        world.put(ANIME, n, entries=tuple(f"{n}{k:02}" for k in range(20)))
    world.put(ANIME, 9, entries=tuple(f"9{k:02}" for k in range(70)))
    for n in range(130):
        world.put(GAME, n, status=TitleStatus.DROPPED if n < 2 else TitleStatus.WANT)

    world.save(EN)

    assert [step for step in order if step[0] in (GAME, ANIME)] == order[:5] == [
        (GAME, 100), (GAME, 30), (ANIME, 2), (ANIME, 1), (ANIME, 1)
    ]
    assert world.sources[GAME].calls[0][0] == "2" and world.sources[GAME].calls[1][-2:] == ["0", "1"]
    assert world.calls(ANIME) == [[["0", "1"], ["2"], ["9"]]]
    assert world.calls(MOVIE) == [[[str(n)] for n in (*range(1, 12), 0)]] and world.calls(SERIES) == [[["500"]]]
    assert all(name.startswith("Name") for name in world.names())


def test_the_poll_lock_is_held_for_a_pack_and_let_go_between(world):
    for n in range(25):
        world.put(MOVIE, n)
    seen = []

    async def whole():
        async def poller():
            while len(seen) < 2:
                async with world.tracker._translation.ctx.poll_lock:
                    seen.append(len(world.sources[MOVIE].calls))
                await asyncio.sleep(0)

        await world.choose(EN)
        await asyncio.gather(poller(), world.settle())

    asyncio.run(whole())

    assert all(count in (0, 10, 20, 25) for count in seen) and len(world.sources[MOVIE].calls) == 25


def test_two_passes_never_run_together(full):
    async def whole():
        await full.choose(EN)
        task = full.tracker._translation._task
        for _ in range(3):
            await full.tracker.translate_due()
        assert full.tracker._translation._task is task
        await full.settle()

    asyncio.run(whole())

    assert full.calls(*KEYS) == [[["1"]], [["10"]], [["20"]], [["30"]]]


@pytest.mark.parametrize("count", [1, 40])
def test_nothing_left_is_one_read_of_the_database(world, count):
    for n in range(count):
        world.put(MOVIE, n)
    reads = []
    engine = world.sessions.kw["bind"]
    event.listen(engine, "before_cursor_execute", lambda *args: reads.append(args[2]) if args[2].startswith("SELECT") else None)

    world.beat()

    assert len(reads) == 1 and world.tracker._translation._task is None


# --- a stop and a start ---------------------------------------------------------------------------------------------------


def test_a_stop_in_the_middle_loses_the_call_that_was_going_alone(tmp_path):
    world = World(f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}")
    for n in range(5):
        world.put(MOVIE, n)

    async def stopped():
        reached = asyncio.Event()

        async def hang():
            if len(world.sources[MOVIE].calls) == 3:
                reached.set()
                await asyncio.Event().wait()

        world.sources[MOVIE].during = hang
        await world.choose(EN)
        await reached.wait()
        world.tracker._translation._task.cancel()

    asyncio.run(stopped())
    assert world.names() == ["Name 0", "Name 1", "Имя 2", "Имя 3", "Имя 4"]

    world.sources[MOVIE].during = None
    world.tracker = world.another()
    world.beat()

    assert world.names() == [f"Name {n}" for n in range(5)]
    assert world.sources[MOVIE].calls[3:] == [["2"], ["3"], ["4"]]


def test_a_language_changed_by_env_or_a_restored_base_turns_what_is_stored_and_asks_for_the_rest(full):
    full.save(EN)
    full.save(RU)
    new = full.put(MOVIE, 21)
    for source in full.sources.values():
        source.calls.clear()
    full.tracker = full.another()
    language.choose(EN)  # as the start of the app reads it, with no save

    full.beat()

    assert full.names() == ["Name 1", "Name 10", "Name 20", "Name 30", "Name 21"] and new in full.rows(EN)
    assert full.calls(*KEYS) == [[], [], [["21"]], []]


def test_stored_texts_come_back_without_the_source_too(full):
    """Games without the keys of IGDB, or a source that is silent: what is stored needs nobody."""
    full.save(EN)
    full.tracker = full.another()
    full.sources[GAME].connected = False
    language.choose(RU)

    full.beat()

    assert full.names()[0] == "Имя 1"


# --- the failures ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("kind, number, name", [(GAME, 0, "IGDB"), (ANIME, 1, "Shikimori"), (MOVIE, 2, "TMDb")])
def test_a_silent_source_waits_half_an_hour_and_the_others_go_on(full, caplog, kind, number, name):
    source = full.sources[kind]
    external_id = str({GAME: 1, ANIME: 10, MOVIE: 20}[kind])
    source.fails[external_id] = ConnectionError("down")

    with caplog.at_level(logging.WARNING):
        full.save(EN)

    silent = {number, 3} if kind is MOVIE else {number}  # TMDb is asked for the series no more either
    assert [i for i, found in enumerate(full.names()) if found.startswith("Имя")] == sorted(silent)
    assert f"translation: {name} failed" in caplog.text and full.sender.sent == []
    block = full.block()
    waits = "2 titles wait" if kind is MOVIE else "1 title waits"
    assert block.troubles == (f"{name} does not answer: {waits}, I will try again at 12:30",)
    assert block.line == "" and not block.working
    source.fails.clear()
    full.beat(minutes=29)
    assert len(source.calls) == 1
    full.beat(minutes=1)
    assert all(found.startswith("Name") for found in full.names()) and full.block().ended.endswith("are in English")


def test_one_title_its_source_always_fails_on_does_not_hold_the_others(world):
    for n in range(4):
        world.put(MOVIE, n)
    world.sources[MOVIE].fails["1"] = ConnectionError("HTTP 500")

    world.save(EN)
    assert world.names() == ["Name 0", "Имя 1", "Имя 2", "Имя 3"]
    world.beat(minutes=30)

    assert world.names() == ["Name 0", "Имя 1", "Name 2", "Name 3"]


def test_without_steam_the_games_that_have_a_number_there_wait(world):
    world.put(GAME, 1, steam_id="730")
    world.put(GAME, 2)
    world.sources[GAME].steam = ConnectionError("down")

    world.save(EN)

    assert world.names() == ["Имя 1", "Name 2"]
    assert world.block().troubles == ("Steam does not answer: 1 title waits, I will try again at 12:30",)
    third = world.put(GAME, 3)  # IGDB is not left alone
    world.beat(minutes=5)
    assert world.sources[GAME].calls == [["1", "2"], ["3"]] and third in world.rows(EN)
    world.sources[GAME].steam = None
    world.beat(minutes=25)
    assert world.names() == ["Name 1", "Name 2", "Name 3"]


def test_games_without_the_keys_of_igdb_are_not_asked_and_are_no_failure(full):
    full.sources[GAME].connected = False

    full.save(EN)

    assert full.sources[GAME].calls == [] and full.names()[0] == "Имя 1"
    block = full.block()
    assert (block.line, block.troubles, block.working) == ("", (), False) and block.ended


def test_an_unreadable_answer_makes_that_title_wait(world, caplog):
    for n in (1, 2, 3):
        world.put(GAME, n)
    world.sources[GAME].broken.add("2")

    with caplog.at_level(logging.WARNING):
        world.save(EN)

    assert world.names() == ["Name 1", "Имя 2", "Name 3"] and "title 2 are not stored: ValueError('garbage')" in caplog.text
    block = world.block()
    assert (block.line, block.working, block.troubles) == ("Names and descriptions: 2 of 3 done", False, ())
    world.beat(minutes=29)
    assert len(world.sources[GAME].calls) == 1
    world.sources[GAME].broken.clear()
    world.beat(minutes=1)
    assert world.names() == ["Name 1", "Name 2", "Name 3"] and world.sources[GAME].calls[1] == ["2"]


def test_a_title_that_cannot_be_stored_waits_too_and_the_pass_ends(world, monkeypatch):
    for n in (1, 2):
        world.put(GAME, n)
    translation = world.tracker._translation
    stored = translation._store_one
    monkeypatch.setattr(translation, "_store_one", lambda number, texts: 1 / 0 if number == 1 else stored(number, texts))

    world.save(EN)

    assert world.names() == ["Имя 1", "Name 2"] and len(world.sources[GAME].calls) == 1


def test_a_title_the_source_no_longer_knows_gets_an_empty_row_and_is_not_asked_again(world):
    for n in (1, 2):
        world.put(GAME, n)
    world.sources[GAME].gone.add("2")

    world.save(EN)
    world.beat(hours=5)

    assert world.names() == ["Name 1", "Имя 2"] and world.rows(EN) == {1: "Name 1", 2: None}
    assert len(world.sources[GAME].calls) == 1
    assert world.block().ended == "Names and descriptions of titles are in English, except 1: their source has no translation"


def test_an_answer_that_knows_none_of_several_titles_is_a_failure(world):
    """Else one broken answer would mark the whole list as having no translation for ever."""
    for n in (1, 2):
        world.put(GAME, n)
    world.sources[GAME].gone |= {"1", "2"}

    world.save(EN)

    assert world.rows(EN) == {} and world.block().troubles[0].startswith("IGDB does not answer: 2 titles wait")


# --- what happens while a source answers -------------------------------------------------------------------------------------


def test_a_title_deleted_while_its_source_answers_is_not_written(world):
    for n in (1, 2):
        world.put(GAME, n)

    async def delete():
        await world.tracker.delete_title(1)

    world.sources[GAME].during = delete
    world.save(EN)

    assert world.names() == ["Name 2"] and world.rows(EN) == {2: "Name 2"} and world.rows(RU) == {2: "Имя 2"}


def test_changed_back_while_the_pass_runs_the_texts_get_their_rows_and_the_columns_stay_russian(full):
    async def back():
        if language.current() is EN:  # as the source sees it, in the block of the pass
            full.sources[GAME].during = None
            await full.choose(RU)

    full.sources[GAME].during = back

    full.save(EN)

    assert full.names() == ["Имя 1", "Имя 10", "Имя 20", "Имя 30"] and language.current() is RU
    assert full.rows(EN) == {1: "Name 1"} and full.calls(ANIME, MOVIE, SERIES) == [[], [], []]
    full.save(EN)
    assert full.names() == ["Name 1", "Name 10", "Name 20", "Name 30"] and len(full.sources[GAME].calls) == 1


def test_a_pack_of_films_is_asked_in_one_language_though_it_changes_in_the_middle(world):
    for n in range(3):
        world.put(MOVIE, n)

    async def back():
        if len(world.sources[MOVIE].calls) == 2:
            await world.choose(RU)

    world.sources[MOVIE].during = back
    world.save(EN)

    assert world.sources[MOVIE].languages == [EN] * 3 and world.names() == ["Имя 0", "Имя 1", "Имя 2"]
    assert sorted(world.rows(EN).values()) == ["Name 0", "Name 1", "Name 2"]


def test_a_title_added_in_the_old_language_is_translated_by_the_pass(full):
    full.save(EN)
    late = full.put(MOVIE, 99)  # its snapshot was asked before the change

    full.beat(minutes=1)

    assert full.rows(EN)[late] == "Name 99" and full.names()[-1] == "Name 99"


def test_a_title_without_the_row_of_its_language_keeps_what_it_had(world):
    """Written by hand: the names of a season and the texts go into the Russian row before the English ones come."""
    title = world.put(SERIES, 30)
    with world.sessions() as session:
        session.delete(session.get(TitleText, (title, RU)))
        session.scalar(select(SeasonRecord)).names = {}
        session.commit()

    world.save(EN)
    assert world.names() == ["Name 30"] and world.names(SeasonRecord) == ["Season 30"]
    world.save(RU)

    assert world.names() == ["Имя 30"] and world.names(SeasonRecord) == ["Сезон"]


def test_a_title_with_no_text_in_the_language_keeps_the_field(world):
    world.put(MOVIE, 1)
    world.sources[MOVIE].nameless.add("1")

    world.save(EN)

    assert world.table("SELECT name, overview FROM titles") == [("Имя 1", "about en")]


# --- what Settings say -------------------------------------------------------------------------------------------------------


def test_the_block_counts_what_is_done(full):
    assert full.block() == TranslationBlock(ended="Названия и описания тайтлов — на русском")  # nothing is left
    with full.sessions() as session:
        session.merge(SettingRecord(key="language", value="en"))
        session.commit()
    language.choose(EN)

    block = full.block()

    assert (block.line, block.working, block.troubles, block.ended) == ("Names and descriptions: 0 of 4 done", True, (), "")


def test_a_list_without_titles_says_nothing(world):
    block = world.block()

    assert (block.line, block.troubles, block.working, block.ended) == ("", (), False, "")


AT = datetime(2026, 12, 26, 14, 35)


@pytest.mark.parametrize("arguments, russian, english", [
    ((222, 102, 0, [], 0), (["Названия и описания: готово 120 из 222"], ""), (["Names and descriptions: 120 of 222 done"], "")),
    ((222, 10, 0, [SilentSource("TMDb", 28, AT)], 0),
     (["Названия и описания: готово 184 из 222", "TMDb не отвечает: ждут 28 тайтлов, повторю в 14:35"], ""),
     (["Names and descriptions: 184 of 222 done", "TMDb does not answer: 28 titles wait, I will try again at 14:35"], "")),
    ((222, 0, 0, [SilentSource("IGDB", 21, AT), SilentSource("Steam", 2, AT)], 0),
     (["", "IGDB не отвечает: ждёт 21 тайтл, повторю в 14:35", "Steam не отвечает: ждут 2 тайтла, повторю в 14:35"], ""),
     (["", "IGDB does not answer: 21 titles wait, I will try again at 14:35",
       "Steam does not answer: 2 titles wait, I will try again at 14:35"], "")),
    ((222, 0, 0, [], 0), ([""], "Названия и описания тайтлов — на русском"), ([""], "Names and descriptions of titles are in English")),
    ((222, 0, 0, [], 3), ([""], "Названия и описания тайтлов — на русском, кроме 3: у источника нет перевода"),
     ([""], "Names and descriptions of titles are in English, except 3: their source has no translation")),
])
def test_every_line_of_the_table_in_both_languages(arguments, russian, english):
    for spoken, (lines, ended) in ((RU, russian), (EN, english)):
        with language.using(spoken):
            block = translation_block(*arguments)
        assert ([block.line, *block.troubles], block.ended, block.working) == (lines, ended, arguments[1] > 0)


# --- KI-121: a change of the language during a polling pass (pinned, open) --------------------------------------------


def test_the_translation_does_not_begin_while_a_polling_pass_holds_the_lock(world):
    """KI-121, as it is now: a polling pass holds `poll_lock` for all its titles, so the translation waits for its end."""
    world.put(MOVIE, 1)

    async def whole():
        async with world.tracker._translation.ctx.poll_lock:  # a polling pass runs
            await world.choose(EN)
            for _ in range(50):
                await asyncio.sleep(0.01)
            assert world.sources[MOVIE].calls == []
        await world.settle()

    asyncio.run(whole())

    assert world.sources[MOVIE].calls == [["1"]]
