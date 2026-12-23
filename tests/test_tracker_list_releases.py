"""The releases of the rows of the Список (ticket 9.2c.10): «Вышло» by the card's own rule (`Poller.list_releases`), the
day of the last release, the next release (the first piece of the Лента), the order «По выходу» and the words of the
date pill — and the reads of the list do not grow with the titles. Titles, seasons, snapshots and platforms are put
straight into the database, so the dates are exactly what a test needs; the clock is a stand-in. No network."""

import asyncio
from datetime import date, datetime, time, timedelta, timezone

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy import select

from app.tracker import game_rows, list_releases, movie_events, storage
from app.tracker import seasons as season_logic
from app.tracker.core import ListOrder, Tracker
from app.tracker.db import create_session_factory
from app.tracker.feed_rows import FeedTitle, Piece
from app.tracker.games import GameState, Release
from app.tracker.models import (
    EpisodeRecord, EpisodeTiming, ExternalId, GamePlatformRecord, MovieRecord, PartRecord, SeasonRecord, SourceSnapshot, Title,
    TitleKind, TitleStatus,
)
from app.tracker.platforms import WORLD
from app.tracker.release_dates import ReleaseDate

NOW = datetime(2026, 12, 9, 12, 0)  # naive UTC, like everything stored
TODAY = NOW.date()
MSK = timezone(timedelta(hours=3))
MOVIE, SERIES, ANIME, GAME = TitleKind.MOVIE, TitleKind.SERIES, TitleKind.ANIME, TitleKind.GAME
PC, PS5, SWITCH = 6, 167, 130  # IGDB numbers of the platforms


class FakeSender:
    async def send(self, message, actions=()):
        pass


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


def make_tracker(session_factory, now=NOW, tz=timezone.utc):
    return Tracker(session_factory, clock=lambda: now.replace(tzinfo=timezone.utc), sender=FakeSender(), default_tz=tz)


@pytest.fixture
def tracker(session_factory):
    return make_tracker(session_factory)


def day(days):
    return TODAY + timedelta(days=days)


def at(days, hour=12):
    return datetime.combine(day(days), time(hour))


def put_title(session_factory, name, kind=MOVIE, status=TitleStatus.WANT, year=None):
    with session_factory() as session:
        title = Title(
            kind=kind, name=name, original_name=name, genres=[], status=status, tracking_enabled=True, year=year,
            added_at=NOW - timedelta(days=400), status_changed_at=NOW - timedelta(days=400),
        )
        session.add(title)
        session.commit()
        return title.id


def put_state(session_factory, title_id, source, state):
    with session_factory() as session:
        session.add(ExternalId(title_id=title_id, source=source, external_id=str(title_id), role="primary"))
        session.add(SourceSnapshot(title_id=title_id, source=source, state=state, observed_at=NOW))
        session.commit()


def film(session_factory, name, theatrical=None, digital=None, year=None, status=TitleStatus.WANT):
    title_id = put_title(session_factory, name, MOVIE, status, year)
    put_state(session_factory, title_id, "tmdb_movie", movie_events.MovieDates(theatrical, digital).to_state())
    return title_id


def seasonal(session_factory, name, episodes, kind=SERIES, status=TitleStatus.WANT, number=1):
    """`episodes`: number → moment (None: no date)."""
    title_id = put_title(session_factory, name, kind, status)
    with session_factory() as session:
        record = SeasonRecord(title_id=title_id, number=number, name=f"Сезон {number}", episode_count=None, watched=False)
        session.add(record)
        session.flush()
        session.add_all(EpisodeRecord(season_id=record.id, number=n, air_at=moment, timing=EpisodeTiming.EXACT)
                        for n, moment in episodes.items())
        session.commit()
    return title_id


def game(session_factory, name, *releases, status=TitleStatus.WANT, playing=None):
    """`releases`: (IGDB platform, type, date text) of the world region; `playing`: platform value → the mark."""
    records = tuple(Release(platform=p, region=WORLD, type=k, date=ReleaseDate.parse(d)) for p, k, d in releases)
    state = GameState(platforms=tuple(sorted({r.platform for r in records})), releases=records).state()
    title_id = put_title(session_factory, name, GAME, status)
    put_state(session_factory, title_id, "igdb", state)
    with session_factory() as session:
        session.add_all(GamePlatformRecord(title_id=title_id, platform=platform, playing=mark)
                        for platform, mark in (playing or {}).items())
        session.commit()
    return title_id


def listed(tracker, order=None):
    return {row.id: row for row in run(tracker.list_titles(order=order))}


def names(tracker, order):
    return [row.name for row in run(tracker.list_titles(order=order))]


# --- «Вышло»: the card's rule, one function per kind (4.1, 4.2) ------------------------------------------------------


SCENARIOS = {
    "a film before its dates": (lambda sf: film(sf, "Ф", theatrical=day(5)), False),
    "a film between its dates": (lambda sf: film(sf, "Ф", theatrical=day(-5), digital=day(20)), True),
    "a film after its dates": (lambda sf: film(sf, "Ф", theatrical=day(-30), digital=day(-3)), True),
    "a film out today": (lambda sf: film(sf, "Ф", digital=day(0)), True),
    "an old film without dates": (lambda sf: film(sf, "Ф", year=2020), True),
    "a film of this year without dates": (lambda sf: film(sf, "Ф", year=TODAY.year), False),
    "a series before its first episode": (lambda sf: seasonal(sf, "С", {1: at(3), 2: at(10)}), False),
    "a series with episodes out": (lambda sf: seasonal(sf, "С", {1: at(-10), 2: at(-3), 3: at(4)}), True),
    "a series with no date at all": (lambda sf: seasonal(sf, "С", {1: None}), False),
    "a game on early access": (lambda sf: game(sf, "И", (PC, "early", day(-10).isoformat()), (PC, "full", "2027")), True),
    "a game released": (lambda sf: game(sf, "И", (PC, "full", day(-20).isoformat()), (PS5, "full", day(-5).isoformat())), True),
    "a game out tomorrow": (lambda sf: game(sf, "И", (PC, "full", day(1).isoformat())), False),
    "a game known by its month": (lambda sf: game(sf, "И", (PC, "full", f"{TODAY.year}-{TODAY.month:02d}")), False),
    "a game cancelled": (lambda sf: game(sf, "И", (PC, "cancelled", None)), False),
    "a game on no platform": (lambda sf: game(sf, "И"), False),
    "an old game known by its year alone": (lambda sf: game(sf, "И", (PC, "full", "1997")), True),
    "a game out only off «Мои платформы»": (lambda sf: game(sf, "И", (SWITCH, "full", day(-1).isoformat())), True),
}


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_out_in_the_list_is_exactly_the_card_released(tracker, session_factory, scenario):
    make, expected = SCENARIOS[scenario]
    title_id = make(session_factory)

    card = run(tracker.title_card(title_id))

    assert card.released is expected
    assert listed(tracker)[title_id].released is expected


def test_an_anime_with_only_a_film_out_is_not_out(tracker, session_factory):
    anime = seasonal(session_factory, "А", {1: at(30)}, kind=ANIME)
    with session_factory() as session:
        session.add(MovieRecord(title_id=anime, name="Фильм", aired_on=day(-100), released=True, shikimori_id="m1"))
        session.commit()

    assert run(tracker.title_card(anime)).released is False
    assert listed(tracker)[anime].released is False


def test_an_archived_title_is_out_by_the_same_rule(tracker, session_factory):
    watched = film(session_factory, "Ф", theatrical=day(-40), status=TitleStatus.WATCHED)

    assert listed(tracker)[watched].released is True


def test_a_game_whose_state_cannot_be_read_is_not_out_and_the_list_still_opens(tracker, session_factory):
    spoiled = put_title(session_factory, "И", GAME)
    put_state(session_factory, spoiled, "igdb", {"releases": "garbage", "platforms": "garbage"})
    fine = film(session_factory, "Ф", theatrical=day(-1))

    rows = listed(tracker)

    assert rows[spoiled].released is False and rows[fine].released is True


@pytest.mark.parametrize("module, name, make", [
    (movie_events, "is_out", lambda sf: film(sf, "Ф", theatrical=day(5))),
    (season_logic, "is_out", lambda sf: seasonal(sf, "С", {1: at(3)})),
    (game_rows, "is_out", lambda sf: game(sf, "И", (PC, "full", day(5).isoformat()))),
])
def test_the_card_and_the_list_ask_one_function_per_kind(tracker, session_factory, monkeypatch, module, name, make):
    title_id = make(session_factory)
    assert run(tracker.title_card(title_id)).released is False and listed(tracker)[title_id].released is False

    monkeypatch.setattr(module, name, lambda *args, **kwargs: True)

    assert run(tracker.title_card(title_id)).released is True
    assert listed(tracker)[title_id].released is True


def last_days(tracker, session_factory, title_ids, kind):
    """`Poller.list_releases` of one kind asked straight, as the listing asks it."""
    from sqlalchemy import select

    from app.tracker.feed_rows import FeedBasis

    with session_factory() as session:
        titles = list(session.scalars(select(Title).where(Title.id.in_(title_ids))))
        tz = tracker._listing.settings.time_zone(session)
        basis = FeedBasis(tz, timedelta(weeks=6), (NOW.replace(tzinfo=timezone.utc).astimezone(tz)).date())
        found = tracker._listing.pollers.reader_of(kind).list_releases(session, titles, basis)
    return {title_id: found[title_id].last_day for title_id in title_ids}


def test_the_last_release_day_of_each_kind(tracker, session_factory):
    films = [
        film(session_factory, "до", theatrical=day(5)),
        film(session_factory, "между", theatrical=day(-5), digital=day(20)),
        film(session_factory, "после", theatrical=day(-3), digital=day(-30)),
        film(session_factory, "старый", year=2020),
    ]
    series = [seasonal(session_factory, "С", {1: at(-10), 2: at(-3), 3: at(4)}), seasonal(session_factory, "Н", {1: at(2)})]
    games = [
        game(session_factory, "ранний", (PC, "early", day(-10).isoformat()), (PC, "full", "2027")),
        game(session_factory, "вышла", (PC, "full", day(-20).isoformat()), (PS5, "full", day(-5).isoformat()),
             (SWITCH, "full", day(9).isoformat())),
        game(session_factory, "отменена", (PC, "cancelled", None)),
    ]

    assert last_days(tracker, session_factory, films, MOVIE) == dict(zip(films, [None, day(-5), day(-3), None]))
    assert last_days(tracker, session_factory, series, SERIES) == dict(zip(series, [day(-3), None]))
    assert last_days(tracker, session_factory, games, GAME) == dict(zip(games, [day(-10), day(-5), None]))


def test_the_last_episode_of_an_anime_is_counted_on_the_owners_clock(session_factory):
    tracker = make_tracker(session_factory, tz=MSK)
    anime = seasonal(session_factory, "А", {1: at(-5), 2: at(-1, hour=22)}, kind=ANIME)  # 01:00 today in Moscow

    assert last_days(tracker, session_factory, [anime], ANIME) == {anime: day(0)}


def test_a_kind_without_dates_answers_not_out_and_no_day():
    from app.tracker.pollers.base import Poller

    title = Title(id=7, kind=MOVIE, name="Ф", status=TitleStatus.WANT)
    assert Poller.list_releases(None, None, [title], None) == {7: list_releases.Released(False, None)}


# --- the next release: the first piece of the Лента (4.3) and its words (4.5) ----------------------------------------


def test_the_pill_of_each_kind_of_next_release(tracker, session_factory):
    rows = {
        "завтра": film(session_factory, "Завтра", theatrical=day(1)),
        "сегодня": seasonal(session_factory, "Сегодня", {1: at(-7), 2: at(0, hour=20)}),
        "18 дек": film(session_factory, "Через девять", digital=day(9)),
        "12 мар 2027": film(session_factory, "В другом году", theatrical=date(2027, 3, 12)),
        "янв 2027": game(session_factory, "Месяц", (PC, "full", "2027-01")),
        "май 2027": game(session_factory, "Май", (PS5, "full", "2027-05")),
        "1 кв. 2027": game(session_factory, "Квартал", (PC, "full", "2027-Q1")),
        "2028": game(session_factory, "Год", (PC, "full", "2028")),
    }
    nothing = film(session_factory, "Ничего", theatrical=day(-3))

    found = listed(tracker)

    assert {words: found[title_id].when for words, title_id in rows.items()} == {words: words for words in rows}
    assert {words: found[title_id].when_rough for words, title_id in rows.items()} == {
        "завтра": False, "сегодня": False, "18 дек": False, "12 мар 2027": False,
        "янв 2027": True, "май 2027": True, "1 кв. 2027": True, "2028": True,
    }
    assert (found[nothing].when, found[nothing].when_rough) == ("", False)


def test_the_first_of_several_pieces_is_the_next_release(tracker, session_factory):
    two_dates = film(session_factory, "Две даты", theatrical=day(20), digital=day(3))
    exact_first = game(session_factory, "Точная раньше", (PC, "full", "2026-12"), (PS5, "full", "2026-12-31"))
    episodes = seasonal(session_factory, "Серии", {1: at(-3), 2: at(4), 3: at(11)})

    found = listed(tracker)

    assert found[two_dates].when == "12 дек"
    assert (found[exact_first].when, found[exact_first].when_rough) == ("31 дек", False)
    assert found[episodes].when == "13 дек"


def test_a_title_in_the_archive_has_no_next_release(tracker, session_factory):
    watched = film(session_factory, "Посмотрел", theatrical=day(-10), digital=day(5), status=TitleStatus.WATCHED)

    assert listed(tracker)[watched].when == ""


def test_a_game_not_told_about_has_no_pill_but_is_out_by_any_platform(tracker, session_factory):
    unmarked = game(session_factory, "Не играю на ПК", (PC, "full", day(5).isoformat()), (SWITCH, "full", day(-1).isoformat()),
                    playing={"pc": False})

    row = listed(tracker)[unmarked]

    assert row.released is True and row.when == ""


def first_in_feed(feed):
    """The first row each title has in «Скоро», else in «Позже»: (day, approximate period or None)."""
    first = {}
    for feed_day in feed.upcoming:
        for row in feed_day.rows:
            first.setdefault(row.title.id, (row.day, row.rough))
    for group in feed.later:
        for row in group.rows:
            first.setdefault(row.title.id, (row.day, row.rough))
    return first


def test_the_pill_names_the_same_date_the_feed_shows_first(tracker, session_factory):
    film(session_factory, "Фильм", theatrical=day(20), digital=day(3))
    film(session_factory, "Далёкий", theatrical=day(60))
    seasonal(session_factory, "Сериал", {1: at(-3), 2: at(2), 3: at(30)})
    game(session_factory, "Игра", (PC, "full", "2027-Q2"), (PS5, "full", "2027-05-20"))
    game(session_factory, "Месяц", (PC, "full", "2026-12"), (PS5, "full", day(25).isoformat()))
    film(session_factory, "Архив", digital=day(4), status=TitleStatus.DROPPED)

    first = first_in_feed(run(tracker.feed()))
    rows = listed(tracker)

    assert set(first) == {t for t, row in rows.items() if row.when}
    for title_id, (first_day, rough) in first.items():
        assert rows[title_id].when == list_releases.pill(Piece(FeedTitle(title_id, MOVIE, ""), first_day, None, (0,), "", rough), TODAY)[0]
        assert rows[title_id].when_rough is (rough is not None)


@pytest.mark.parametrize("today, upcoming, words", [
    (date(2026, 12, 31), date(2026, 12, 31), "сегодня"),
    (date(2026, 12, 31), date(2027, 1, 1), "завтра"),
    (date(2026, 12, 31), date(2027, 1, 2), "2 янв 2027"),
    (date(2027, 1, 1), date(2027, 12, 31), "31 дек"),
    (date(2027, 1, 1), date(2027, 1, 2), "завтра"),
    (date(2027, 1, 1), date(2028, 1, 1), "1 янв 2028"),
    (date(2026, 12, 9), date(2026, 5, 18), "18 мая"),
])
def test_the_words_of_an_exact_day(today, upcoming, words):
    piece = Piece(FeedTitle(1, MOVIE, "Ф"), upcoming, None, (0,), "")

    assert list_releases.pill(piece, today) == (words, False)


@pytest.mark.parametrize("rough, words", [
    (ReleaseDate(2027, 1), "янв 2027"), (ReleaseDate(2027, 5), "май 2027"), (ReleaseDate(2026, 12), "дек 2026"),
    (ReleaseDate(2027, quarter=1), "1 кв. 2027"), (ReleaseDate(2028), "2028"),
])
def test_the_words_of_an_approximate_date(rough, words):
    piece = Piece(FeedTitle(1, GAME, "И"), rough.end, None, (0,), "", rough)

    assert list_releases.pill(piece, date(2026, 12, 31)) == (words, True)
    assert list_releases.pill(None, date(2026, 12, 31)) == ("", False)


def test_the_first_piece_is_the_earliest_day_exact_before_approximate_then_no_hour_then_the_hour():
    title = FeedTitle(1, ANIME, "А")
    december = ReleaseDate(2026, 12)
    pieces = [
        Piece(title, date(2026, 12, 31), None, (0,), "месяц", december),
        Piece(title, date(2026, 12, 31), time(18), (1,), "вечер"),
        Piece(title, date(2026, 12, 31), time(9), (2,), "утро"),
        Piece(title, date(2027, 1, 5), None, (3,), "потом"),
    ]
    assert list_releases.next_releases(pieces)[1].text == "утро"
    assert list_releases.next_releases(pieces + [Piece(title, date(2026, 12, 31), None, (4,), "день")])[1].text == "день"
    assert list_releases.next_releases(pieces[:1] + pieces[3:])[1].text == "месяц"


# --- «По выходу» (4.4) ---------------------------------------------------------------------------------------------


def test_by_release_the_next_ones_then_the_latest_out_then_the_rest(tracker, session_factory):
    film(session_factory, "Яблоко", theatrical=day(1))
    film(session_factory, "Арбуз", digital=day(1))  # the same day: by name
    game(session_factory, "Декабрь примерно", (PC, "full", "2026-12"))
    film(session_factory, "Декабрь точно", theatrical=date(2026, 12, 31))  # exact before approximate of that day
    film(session_factory, "Вчера", theatrical=day(-30), digital=day(-1))
    film(session_factory, "Год назад", theatrical=day(-365))
    film(session_factory, "В архиве", theatrical=day(10), digital=day(-2), status=TitleStatus.WATCHED)  # by its last day
    film(session_factory, "Без дат")
    seasonal(session_factory, "Анонс без дат", {1: None})

    assert names(tracker, ListOrder.RELEASE) == [
        "Арбуз", "Яблоко", "Декабрь точно", "Декабрь примерно", "Вчера", "В архиве", "Год назад", "Анонс без дат", "Без дат",
    ]


def test_by_release_ties_of_the_last_day_go_by_name(tracker, session_factory):
    film(session_factory, "Б", theatrical=day(-4))
    film(session_factory, "А", digital=day(-4))
    film(session_factory, "В", theatrical=day(-9))

    assert names(tracker, ListOrder.RELEASE) == ["А", "Б", "В"]


def test_the_other_orders_do_not_change_and_keep_the_pill(tracker, session_factory):
    film(session_factory, "Б завтра", theatrical=day(1))
    film(session_factory, "А потом", theatrical=day(9))

    assert names(tracker, ListOrder.NAME) == ["А потом", "Б завтра"]
    assert names(tracker, ListOrder.ADDED) == ["А потом", "Б завтра"]
    assert [row.when for row in run(tracker.list_titles(order=ListOrder.NAME))] == ["18 дек", "завтра"]


# --- the reads do not grow with the titles ---------------------------------------------------------------------------


def fill(session_factory, count):
    for n in range(count):
        film(session_factory, f"Фильм {n}", theatrical=day(-5), digital=day(n + 1))
        seasonal(session_factory, f"Сериал {n}", {1: at(-3), 2: at(4)})
        seasonal(session_factory, f"Аниме {n}", {1: at(2)}, kind=ANIME)
        game(session_factory, f"Игра {n}", (PC, "full", day(-1).isoformat()), (PS5, "full", "2027-03"))
        film(session_factory, f"Архив {n}", theatrical=day(-50), status=TitleStatus.WATCHED)


def count_reads(session_factory, counted=lambda statement: True):
    statements = []
    engine = session_factory.kw["bind"]

    def note(conn, cursor, statement, *args):
        if counted(statement):
            statements.append(statement)

    sa_event.listen(engine, "before_cursor_execute", note)
    try:
        rows = run(make_tracker(session_factory).list_titles(order=ListOrder.RELEASE))
    finally:
        sa_event.remove(engine, "before_cursor_execute", note)
    return len(statements), rows


def test_the_list_reads_as_much_for_three_titles_of_each_sort_as_for_thirty():
    three, thirty = create_session_factory("sqlite://"), create_session_factory("sqlite://")
    fill(three, 3)
    fill(thirty, 30)

    reads_three, _ = count_reads(three)
    reads_thirty, rows = count_reads(thirty)

    assert reads_three == reads_thirty
    assert len(rows) == 150 and sum(row.released for row in rows) == 120  # the anime is not out yet
    assert sum(bool(row.when) for row in rows) == 120  # every title out of the archive has something ahead


# --- the seasons are read once (spec 9.2e · 3, 4) --------------------------------------------------------------------


def episode_reads(session_factory):
    """How many times one asking of the list reads the episodes, and the rows by name."""
    statements, rows = count_reads(session_factory, lambda statement: "FROM episodes" in statement)
    return statements, {row.name: row for row in rows}


def test_the_list_reads_the_episodes_of_a_kind_once_for_both_the_out_and_the_next_release(session_factory):
    seasonal(session_factory, "Сериал", {1: at(-3), 2: at(4)})
    seasonal(session_factory, "Прошлый", {1: at(-30)}, status=TitleStatus.WATCHED)
    seasonal(session_factory, "Аниме", {1: at(2)}, kind=ANIME)

    reads, rows = episode_reads(session_factory)

    assert reads == 2  # one for the series, one for the anime
    assert (rows["Сериал"].released, bool(rows["Сериал"].when)) == (True, True)
    assert (rows["Прошлый"].released, rows["Прошлый"].when) == (True, "")  # read with the others, no piece
    assert (rows["Аниме"].released, bool(rows["Аниме"].when)) == (False, True)


def test_an_archived_season_ahead_gives_no_pill_though_its_episodes_are_read(session_factory):
    seasonal(session_factory, "Брошенный", {1: at(-3), 2: at(4)}, status=TitleStatus.DROPPED)

    reads, rows = episode_reads(session_factory)

    assert reads == 1
    assert (rows["Брошенный"].released, rows["Брошенный"].when) == (True, "")


def test_the_seasons_of_many_titles_read_as_those_of_one(session_factory):
    title_id = seasonal(session_factory, "Аниме", {2: at(4), 1: at(-3), 3: None}, kind=ANIME)
    with session_factory() as session:
        rough = SeasonRecord(title_id=title_id, number=2, name="Сезон 2", episode_count=12, watched=False)
        session.add(rough)
        session.flush()
        session.add(EpisodeRecord(season_id=rough.id, number=1, air_at=datetime(2027, 4, 1), timing=EpisodeTiming.MONTH))
        session.add(PartRecord(title_id=title_id, season_id=rough.id, number=1, first_episode=1, episode_count=12, shikimori_id="7"))
        session.commit()

        many = storage.load_seasons_of(session, select(Title.id))
        one = [season for _, season in storage.load_seasons(session, title_id)]

    assert many == {title_id: one}
    assert one[1].episodes[0].rough == ReleaseDate.of_period(date(2027, 4, 1), EpisodeTiming.MONTH)
