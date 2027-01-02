"""The texts of a title in both languages (ADR 0028, spec 3 and 9 of stage 8.2): what an add stores, `keep`, `turn` and
`left` field by field, the way there and back, and the polls, which renew a title only in the language it is in."""

import asyncio
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text

from app import language
from app.language import Language
from app.tracker import title_texts
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import EpisodeTiming, MovieRecord, SeasonRecord, Title, TitleKind, TitleStatus
from app.tracker.seasons import Episode, PartCut, Season
from app.tracker.sources.shikimori_chain import AnimeSnapshot, FranchiseMovie, SeasonPart, SourceIds
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.tracker.sources.tmdb_series import SeriesSnapshot
from app.tracker.text_models import TitleText
from app.tracker.title_texts import Texts, real_name

RU, EN = Language.RU, Language.EN
T0 = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
NOW = T0.replace(tzinfo=None)

DUNE = {
    RU: MovieSnapshot("1", "Дюна", "Dune", 2021, ["фантастика"], "/ru.jpg", "Пол Атрейдес", date(2027, 9, 3), language=RU),
    EN: MovieSnapshot("1", "Dune", "Dune", 2021, ["Science Fiction"], "/en.jpg", "Paul Atreides", date(2027, 9, 3), language=EN),
}


def season(number, name):
    return Season(number, name, 2, (Episode(1, datetime(2027, number, 1), EpisodeTiming.DAY),))


POTTER = {
    RU: SeriesSnapshot("2", "Гарри Поттер", "Harry Potter", 2027, ["драма"], "/ru.jpg", "Мальчик", [season(1, "Философский камень")], "Returning Series", RU),
    EN: SeriesSnapshot("2", "Harry Potter", "Harry Potter", 2027, ["Drama"], "/en.jpg", "A boy", [season(1, "Philosopher's Stone")], "Returning Series", EN),
}


def frieren(spoken, *entries):
    """The franchise with a season per entry id (the first one leads) and a film."""
    names = {RU: ("Фрирен", "Фрирен. Фильм"), EN: ("Frieren", "Frieren the Movie")}[spoken]
    seasons = [
        Season(n, f"{names[0]} {entry}", 2, (Episode(1, datetime(2027, n, 1), EpisodeTiming.DAY),), (PartCut(1, 2, entry),), entry)
        for n, entry in enumerate(entries, start=1)
    ]
    parts = [SeasonPart(n, 1, 1, 2, SourceIds(entry, entry), "anons") for n, entry in enumerate(entries, start=1)]
    films = [FranchiseMovie(names[1], date(2027, 5, 1), False, SourceIds("900", "900"))]
    return AnimeSnapshot(
        "10", names[0], "Sousou no Frieren", 2027, ["Приключения" if spoken is RU else "Adventure"], "/a.jpg",
        seasons=seasons, parts=parts, movies=films, language=spoken,
    )


class Source:
    """Answers in the language of now, as the real sources do; `during` runs while it answers."""

    def __init__(self, key, answers):
        self.source_key, self.answers, self.during = key, answers, lambda: None

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        answer = self.answers[language.current()]
        self.during()
        return answer


class Sender:
    async def send(self, message, actions=()):
        pass


class World:
    def __init__(self):
        self.now = T0
        self.sessions = create_session_factory("sqlite://")
        self.sources = {
            "movie": Source("tmdb_movie", dict(DUNE)), "series": Source("tmdb_tv", dict(POTTER)),
            "anime": Source("shikimori", {RU: frieren(RU, "10"), EN: frieren(EN, "10")}),
        }
        self.tracker = Tracker(self.sessions, clock=lambda: self.now, sender=Sender(), sources=self.sources)

    def add(self, kind, external_id="1"):
        return asyncio.run(self.tracker.add_title(kind, external_id)).title_id

    def poll(self):
        self.now += timedelta(days=30)
        asyncio.run(self.tracker.poll_due())

    def write(self, change):
        with self.sessions() as session:
            found = change(session)
            session.commit()
            return found

    def turn(self, spoken):
        """What the save of Settings does (ticket 02): the stored texts first, then the language of the process."""
        turned = self.write(lambda session: title_texts.turn(session, spoken))
        language.choose(spoken)
        return turned

    def title(self, title_id):
        with self.sessions() as session:
            t = session.get(Title, title_id)
            return t.language, t.name, t.overview, t.genres, t.poster_path

    def row(self, title_id, spoken):
        with self.sessions() as session:
            row = session.get(TitleText, (title_id, spoken))
            return row and (row.name, row.overview, row.genres, row.poster_path)

    def names(self, model=SeasonRecord):
        with self.sessions() as session:
            return [(r.name, r.names) for r in session.scalars(select(model).order_by(model.id))]

    def left(self, spoken):
        with self.sessions() as session:
            return [t.id for t in title_texts.left(session, spoken)]


@pytest.fixture
def world():
    language.choose(RU)
    return World()


# --- which name is a name ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name, spoken, real", [
    ("Dune", EN, True), ("Dune", RU, True), ("Дюна", RU, True), ("Дюна", EN, False), ("ריסטארט", EN, False),
    ("ריסטארט", RU, False), ("仮面ライダーシノビ", RU, False), ("映画 Kamen Rider", EN, True), ("Élite", EN, True),
    ("1917", EN, True), ("1917", RU, True), ("", EN, False), ("  ", RU, False), (None, EN, False),
])
def test_a_name_in_letters_of_neither_the_language_nor_latin_is_none(name, spoken, real):
    assert real_name(name, spoken) == (name if real else None)


# --- adding -------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("spoken", [RU, EN])
def test_an_added_title_is_in_the_language_of_now_with_its_row(world, spoken):
    language.choose(spoken)
    film, show = world.add("movie"), world.add("series", "2")

    assert world.title(film) == (spoken, DUNE[spoken].name, DUNE[spoken].overview, DUNE[spoken].genres, DUNE[spoken].poster_path)
    assert world.row(film, spoken) == world.title(film)[1:] and world.row(film, RU if spoken is EN else EN) is None
    name = POTTER[spoken].seasons[0].name
    assert world.names() == [(name, {spoken.value: name})] and world.row(show, spoken)[0] == POTTER[spoken].name


def test_a_title_added_while_the_language_changes_keeps_the_language_it_came_in(world):
    world.sources["movie"].during = lambda: language.choose(EN)

    film = world.add("movie")

    assert language.current() is EN and world.title(film)[:2] == (RU, "Дюна") and world.row(film, RU)[0] == "Дюна"
    assert world.left(EN) == [film]


def test_a_title_added_with_no_text_in_the_language_takes_the_original_name(world):
    language.choose(EN)
    world.sources["movie"].answers[EN] = MovieSnapshot("1", "ריסטארט", "ריסטארט", 2026, language=EN)

    film = world.add("movie")

    assert world.title(film) == (EN, "ריסטארט", None, [], None) and world.row(film, EN) == (None, None, None, None)
    assert world.left(EN) == []


def test_the_seasons_and_films_of_an_anime_have_their_names_by_language(world):
    language.choose(EN)
    world.add("anime", "10")

    assert world.names() == [("Frieren 10", {"en": "Frieren 10"})]
    assert world.names(MovieRecord) == [("Frieren the Movie", {"en": "Frieren the Movie"})]


# --- keep ---------------------------------------------------------------------------------------------------------------


def keep(world, title_id, texts):
    world.write(lambda session: title_texts.keep(session, session.get(Title, title_id), texts, NOW))


def test_keep_in_the_language_of_now_fills_the_row_and_the_columns(world):
    film = world.add("movie")
    language.choose(EN)

    keep(world, film, Texts.of(DUNE[EN]))

    assert world.title(film) == (EN, "Dune", "Paul Atreides", ["Science Fiction"], "/en.jpg")
    assert world.row(film, EN) == world.title(film)[1:] and world.row(film, RU)[0] == "Дюна" and world.left(EN) == []


@pytest.mark.parametrize("field, empty", [("name", "דיונה"), ("name", None), ("overview", ""), ("overview", None), ("genres", ()), ("poster_path", None)])
def test_a_text_the_source_does_not_have_leaves_that_field_alone(world, field, empty):
    film = world.add("movie")
    before = dict(zip(title_texts.FIELDS, world.title(film)[1:]))
    language.choose(EN)

    keep(world, film, replace(Texts.of(DUNE[EN]), **{field: empty}))

    english = dict(zip(title_texts.FIELDS, ("Dune", "Paul Atreides", ["Science Fiction"], "/en.jpg")))
    assert dict(zip(title_texts.FIELDS, world.title(film)[1:])) == {**english, field: before[field]}
    assert dict(zip(title_texts.FIELDS, world.row(film, EN))) == {**english, field: None}


def test_a_title_its_source_no_longer_knows_gets_an_empty_row_and_is_not_asked_again(world):
    film = world.add("movie")
    language.choose(EN)

    keep(world, film, Texts(EN))

    assert world.title(film) == (EN, "Дюна", "Пол Атрейдес", ["фантастика"], "/ru.jpg")
    assert world.row(film, EN) == (None, None, None, None) and world.left(EN) == []


def test_keep_in_the_language_that_is_off_fills_the_row_alone(world):
    language.choose(EN)
    film = world.add("movie")

    keep(world, film, Texts.of(DUNE[RU]))

    assert world.title(film)[:2] == (EN, "Dune") and world.row(film, RU)[0] == "Дюна"


# --- turn and left ------------------------------------------------------------------------------------------------------


def everything(world):
    """Every row of the four tables that hold texts, as the database keeps them."""
    with world.sessions() as session:
        return {
            table: [tuple(row) for row in session.execute(text(f"SELECT * FROM {table} ORDER BY 1, 2"))]
            for table in ("titles", "title_texts", "seasons", "franchise_movies")
        }


def test_russian_english_russian_gives_the_same_rows_byte_for_byte(world):
    film, show, anime = world.add("movie"), world.add("series", "2"), world.add("anime", "10")
    language.choose(EN)
    for title_id, snapshot in ((film, DUNE[EN]), (show, POTTER[EN]), (anime, frieren(EN, "10"))):
        keep(world, title_id, Texts.of(snapshot))
    english_names = {"seasons": ["Philosopher's Stone", "Frieren 10"], "films": ["Frieren the Movie"]}
    world.write(lambda session: [
        title_texts.rename(record, name, EN, EN)
        for model, names in ((SeasonRecord, english_names["seasons"]), (MovieRecord, english_names["films"]))
        for record, name in zip(session.scalars(select(model).order_by(model.id)), names)
    ])
    english = everything(world)

    assert world.turn(RU) == 3
    russian = everything(world)
    assert [world.title(t)[1] for t in (film, show, anime)] == ["Дюна", "Гарри Поттер", "Фрирен"]
    assert [name for name, _ in world.names()] == ["Философский камень", "Фрирен 10"]
    assert world.names(MovieRecord)[0][0] == "Фрирен. Фильм" and world.left(EN) == [film, show, anime]

    # the first leaving of a language stores what was empty in it as empty (an anime has no description); nothing else
    assert world.turn(EN) == 3
    back = everything(world)
    assert {**back, "title_texts": None} == {**english, "title_texts": None}
    filled = [[[value or None for value in row] for row in found["title_texts"]] for found in (back, english)]
    assert filled[0] == filled[1]
    assert world.turn(RU) == 3 and {**everything(world), "title_texts": None} == {**russian, "title_texts": None}
    russian = everything(world)
    assert world.turn(EN) == 3 and everything(world) == back
    assert world.turn(RU) == 3 and everything(world) == russian


@pytest.mark.parametrize("by_keep", [True, False])
def test_a_field_empty_in_russian_is_empty_again_after_english(world, by_keep):
    """Found on the real list (8.2.02): three titles came back to Russian with an English description they never had."""
    world.sources["movie"].answers[RU] = replace(DUNE[RU], overview=None, genres=[], poster_path=None)
    film = world.add("movie")
    russian = world.title(film)
    assert russian == (RU, "Дюна", None, [], None)
    if not by_keep:  # the English came before: it is turned to, not asked
        world.write(lambda session: session.add(TitleText(
            title_id=film, language=EN, name="Dune", overview="Paul Atreides", genres=["Science Fiction"], poster_path="/en.jpg",
        )))
        world.turn(EN)
    else:
        language.choose(EN)
        keep(world, film, Texts.of(DUNE[EN]))
    assert world.title(film) == (EN, "Dune", "Paul Atreides", ["Science Fiction"], "/en.jpg")

    world.turn(RU)
    assert world.title(film) == russian
    world.turn(EN)
    assert world.title(film)[2:] == ("Paul Atreides", ["Science Fiction"], "/en.jpg")


def test_a_russian_text_shown_in_english_is_not_taken_for_an_english_one(world):
    film = world.add("movie")
    language.choose(EN)
    keep(world, film, replace(Texts.of(DUNE[EN]), overview=None))

    world.turn(RU)
    world.turn(EN)

    assert world.title(film)[1:3] == ("Dune", "Пол Атрейдес") and world.row(film, EN)[1] is None


def test_a_title_without_the_texts_of_the_language_stays_and_is_left(world):
    film, show = world.add("movie"), world.add("series", "2")
    language.choose(EN)
    keep(world, film, Texts.of(DUNE[EN]))
    world.turn(RU)

    assert world.turn(EN) == 1
    assert world.title(film)[1] == "Dune" and world.title(show)[1] == "Гарри Поттер" and world.left(EN) == [show]
    assert world.turn(EN) == 0  # a second time changes nothing


def test_turning_changes_no_status_score_or_check(world):
    film = world.add("movie")
    keep_columns = text("SELECT status, tracking_enabled, added_at, status_changed_at, score, original_name, year FROM titles")
    checks = text("SELECT state, observed_at, next_check_at FROM source_snapshots")
    read = lambda session: [tuple(session.execute(query).one()) for query in (keep_columns, checks)]  # noqa: E731
    before = world.write(read)
    language.choose(EN)
    keep(world, film, Texts.of(DUNE[EN]))
    world.turn(RU)

    assert world.write(read) == before


def test_a_title_written_by_hand_has_no_rows_and_loses_nothing(world):
    def by_hand(session):
        title = Title(
            kind=TitleKind.SERIES, name="Дюна", original_name="Dune", genres=["драма"], overview="Пол", status=TitleStatus.WANT,
            tracking_enabled=True, added_at=T0.replace(tzinfo=None), status_changed_at=T0.replace(tzinfo=None),
        )
        session.add(title)
        session.flush()
        session.add(SeasonRecord(title_id=title.id, number=1, name="Арракис", watched=False))
        session.add(TitleText(title_id=title.id, language=EN, name="Dune"))
        return title.id

    title = world.write(by_hand)

    assert world.turn(EN) == 1 and world.title(title)[:3] == (EN, "Dune", "Пол")
    assert world.turn(RU) == 1 and world.title(title) == (RU, "Дюна", "Пол", ["драма"], None)
    assert world.names() == [("Арракис", {"ru": "Арракис"})]


def test_the_texts_go_with_the_title(world):
    film = world.add("movie")
    asyncio.run(world.tracker.delete_title(film))

    assert everything(world)["title_texts"] == []


# --- the polls ----------------------------------------------------------------------------------------------------------


def test_a_poll_renews_the_poster_and_not_the_name_or_the_description(world):
    film = world.add("movie")
    world.sources["movie"].answers[RU] = replace(DUNE[RU], name="Другое", overview="Другое", poster_path="/new.jpg")

    world.poll()

    assert world.title(film) == (RU, "Дюна", "Пол Атрейдес", ["фантастика"], "/new.jpg") and world.row(film, RU)[3] == "/new.jpg"


def test_a_picture_both_languages_share_moves_in_both(world):
    """The poster of an anime is the same in either language: an address the source left does not come back with Russian."""
    anime = world.add("anime", "10")
    language.choose(EN)
    world.write(lambda session: title_texts.keep(session, session.get(Title, anime), Texts(EN, "Frieren", genres=("Adventure",)), NOW))
    world.sources["anime"].answers[EN] = replace(frieren(EN, "10"), poster_path="/b.jpg")
    world.poll()
    assert world.title(anime)[-1] == "/b.jpg"

    world.turn(RU)

    assert world.title(anime)[1] == "Фрирен" and world.title(anime)[-1] == "/b.jpg"


def test_a_poster_of_its_own_language_stays_when_the_other_one_moves(world):
    film = world.add("movie")
    language.choose(EN)
    world.write(lambda session: title_texts.keep(session, session.get(Title, film), Texts.of(DUNE[EN]), NOW))
    world.sources["movie"].answers[EN] = replace(DUNE[EN], poster_path="/en2.jpg")
    world.poll()

    world.turn(RU)

    assert world.title(film)[-1] == "/ru.jpg"


def test_a_poll_with_no_poster_leaves_the_stored_one(world):
    film = world.add("movie")
    world.sources["movie"].answers[RU] = replace(DUNE[RU], poster_path=None)

    world.poll()

    assert world.title(film)[4] == world.row(film, RU)[3] == "/ru.jpg"


def test_a_poll_in_another_language_does_not_mix_two_languages_in_a_title(world):
    """The language is English, the title is not translated yet: its poster waits for the other texts, and nothing makes
    it pass for a translated one."""
    film, show, anime = world.add("movie"), world.add("series", "2"), world.add("anime", "10")
    before = [world.title(t) for t in (film, show, anime)]
    language.choose(EN)

    world.poll()

    assert [world.title(t) for t in (film, show, anime)] == before and world.left(EN) == [film, show, anime]
    assert [world.row(t, EN) for t in (film, show, anime)] == [None] * 3
    assert world.names() == [
        ("Философский камень", {"ru": "Философский камень", "en": "Philosopher's Stone"}),
        ("Фрирен 10", {"ru": "Фрирен 10", "en": "Frieren 10"}),
    ]
    assert world.names(MovieRecord) == [("Фрирен. Фильм", {"ru": "Фрирен. Фильм", "en": "Frieren the Movie"})]


def test_a_poll_begun_before_the_change_writes_to_its_language_only(world):
    show = world.add("series", "2")
    language.choose(EN)
    keep(world, show, Texts.of(POTTER[EN]))
    world.turn(RU)
    world.sources["series"].answers[RU] = replace(POTTER[RU], poster_path="/new.jpg", seasons=[season(1, "Камень")])
    world.sources["series"].during = lambda: world.turn(EN)

    world.poll()

    assert world.title(show)[1] == "Harry Potter" and world.title(show)[4] == "/en.jpg"
    assert world.row(show, RU)[3] == "/new.jpg" and world.names()[0][1]["ru"] == "Камень"
    world.turn(RU)
    assert world.title(show)[4] == "/new.jpg" and world.names()[0][0] == "Камень"


def test_a_season_found_in_english_is_english_until_the_next_poll_in_russian(world):
    show = world.add("series", "2")
    language.choose(EN)
    keep(world, show, Texts.of(POTTER[EN]))
    for spoken, name in ((EN, "Chamber of Secrets"), (RU, "Тайная комната")):
        world.sources["series"].answers[spoken] = replace(
            POTTER[spoken], seasons=[*POTTER[spoken].seasons, season(2, name)]
        )
    world.poll()
    assert [name for name, _ in world.names()] == ["Philosopher's Stone", "Chamber of Secrets"]

    world.turn(RU)
    assert [name for name, _ in world.names()] == ["Философский камень", "Chamber of Secrets"]
    world.poll()

    assert world.names()[1] == ("Тайная комната", {"en": "Chamber of Secrets", "ru": "Тайная комната"})


def test_the_names_move_with_a_renumbered_season(world):
    world.add("anime", "10")
    language.choose(EN)
    world.poll()  # the English names of the season and the film beside the Russian ones
    language.choose(RU)
    world.sources["anime"].answers[RU] = frieren(RU, "5", "10")  # a season that goes before the known one

    world.poll()

    with world.sessions() as session:
        found = {r.number: (r.name, r.names) for r in session.scalars(select(SeasonRecord))}
    assert found == {1: ("Фрирен 5", {"ru": "Фрирен 5"}), 2: ("Фрирен 10", {"ru": "Фрирен 10", "en": "Frieren 10"})}


def test_a_season_the_source_left_out_keeps_its_name_in_its_own_language(world):
    world.sources["series"].answers[RU] = replace(POTTER[RU], seasons=[*POTTER[RU].seasons, season(2, "Тайная комната")])
    world.add("series", "2")
    language.choose(EN)

    world.poll()  # the English answer has the first season only

    assert world.names()[1] == ("Тайная комната", {"ru": "Тайная комната"})
