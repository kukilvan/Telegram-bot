"""«Вышло» as the one rule of the status marks (ticket 9.2e.01, idea 011): `Pollers.released` for every kind, the core
that refuses a mark of a title not out (`NotReleased`), and «Посмотрел» of an event — under a message, in a summary and in
«Недавно» — only for a film that is out now. Titles are put straight into the database; the clock is a stand-in."""

import logging
from datetime import timedelta, timezone

import pytest
from sqlalchemy import event as sa_event
from sqlalchemy import select

from app.tracker import movie_events
from app.tracker.actions import CARD, TRAILER, WATCHED, event_actions
from app.tracker.core import NotReleased, Tracker
from app.tracker.db import create_session_factory
from app.tracker.kinds import KINDS, not_out_text
from app.tracker.models import Event, Title, TitleKind, TitleStatus, TrackerBase
from test_tracker_list_releases import (
    GAME, MOVIE, MSK, NOW, PC, PS5, SCENARIOS, SERIES, at, day, film, game, make_tracker, put_state, put_title, run,
    seasonal,
)

MOVIE_EVENTS = [movie_events.DATE_ANNOUNCED, movie_events.DATE_MOVED, movie_events.RELEASED, movie_events.DIGITAL]


class RecordingSender:
    def __init__(self):
        self.sent = []

    async def send(self, message, actions=()):
        self.sent.append((message, [(action.name, action.arg) for action in actions]))


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory):
    return make_tracker(session_factory)


@pytest.fixture
def sender():
    return RecordingSender()


@pytest.fixture
def telling(session_factory, sender):
    """A tracker whose messages the test reads."""
    return Tracker(session_factory, clock=lambda: NOW.replace(tzinfo=timezone.utc), sender=sender)


def released(tracker, session_factory, now=NOW):
    """`Pollers.released` of every title of the base."""
    with session_factory() as session:
        return tracker._statuses.pollers.released(session, session.scalars(select(Title)).all(), now)


def stored(session_factory):
    """Every row of every table: what a refused press must leave as it was."""
    with session_factory() as session:
        return {
            table.name: [tuple(row) for row in session.execute(select(table).order_by(*table.primary_key.columns))]
            for table in TrackerBase.metadata.sorted_tables
        }


def without_trailer(actions):
    """The buttons but «Трейлер», which every event of a film has (`test_tracker_event_trailers`)."""
    return [action for action in actions if action[0] != TRAILER]


def film_event(tracker, title_id, type_=movie_events.DATE_MOVED, text="🎬 Ф — премьера перенесена"):
    return run(tracker.record_event(type_, {"text": text}, f"{type_}:{title_id}", title_id=title_id))


# --- one rule (2.1) --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_released_is_the_rule_of_the_card(tracker, session_factory, scenario):
    make, expected = SCENARIOS[scenario]
    title_id = make(session_factory)

    assert released(tracker, session_factory) == {title_id: expected}
    assert run(tracker.title_card(title_id)).released is expected


def test_released_of_no_titles_is_empty(tracker, session_factory):
    assert released(tracker, session_factory) == {}


@pytest.mark.parametrize("kind, source, state", [
    (MOVIE, "tmdb_movie", {"theatrical_date": "garbage", "digital_date": None}),
    (MOVIE, "tmdb_movie", {"theatrical_date": 20261001, "digital_date": None}),
    (GAME, "igdb", {"releases": "garbage", "platforms": "garbage"}),
])
def test_a_title_whose_dates_cannot_be_read_is_not_out_and_leaves_the_others(
    tracker, session_factory, caplog, kind, source, state
):
    spoiled = put_title(session_factory, "Сломан", kind, year=2020)
    put_state(session_factory, spoiled, source, state)
    fine = film(session_factory, "Ф", theatrical=day(-1))
    fine_game = game(session_factory, "И", (PC, "full", day(-1).isoformat()))

    with caplog.at_level(logging.WARNING):
        assert released(tracker, session_factory) == {spoiled: False, fine: True, fine_game: True}

    assert [r.levelname for r in caplog.records if f"title {spoiled}:" in r.getMessage()] == ["WARNING"]


def test_a_kind_whose_reading_fails_is_not_out_with_one_warning(tracker, session_factory, monkeypatch, caplog):
    films = [film(session_factory, name, theatrical=day(-1)) for name in ("А", "Б")]
    out = game(session_factory, "И", (PC, "full", day(-1).isoformat()))

    def broken(*args):
        raise RuntimeError("a bug in the reading")

    monkeypatch.setattr(tracker._statuses.pollers.reader_of(MOVIE), "list_releases", broken)

    with caplog.at_level(logging.WARNING):
        assert released(tracker, session_factory) == {films[0]: False, films[1]: False, out: True}

    assert len([r for r in caplog.records if "a bug in the reading" in r.getMessage()]) == 1


def test_the_day_is_the_owners(session_factory):
    """22:00 UTC is the next day in Moscow already."""
    tomorrow = film(session_factory, "Ф", theatrical=day(1))
    late = at(0, hour=22)

    assert released(make_tracker(session_factory, tz=MSK), session_factory, late) == {tomorrow: True}
    assert released(make_tracker(session_factory), session_factory, late) == {tomorrow: False}
    assert released(make_tracker(session_factory, tz=timezone(timedelta(hours=-5))), session_factory, at(1, hour=2)) == {
        tomorrow: False}


def test_the_reads_do_not_grow_with_the_titles():
    def reads(count):
        factory = create_session_factory("sqlite://")
        for n in range(count):
            film(factory, f"Ф{n}", theatrical=day(-1))
            seasonal(factory, f"С{n}", {1: at(-1)})
            game(factory, f"И{n}", (PC, "full", day(-1).isoformat()))
        tracker = make_tracker(factory)
        with factory() as session:
            titles = session.scalars(select(Title)).all()
            statements = []
            engine = session.get_bind()
            listener = lambda conn, cursor, statement, *rest: statements.append(statement)  # noqa: E731
            sa_event.listen(engine, "before_cursor_execute", listener)
            found = tracker._statuses.pollers.released(session, titles, NOW)
            sa_event.remove(engine, "before_cursor_execute", listener)
        assert len(found) == 3 * count and all(found.values())
        return len(statements)

    assert reads(1) == reads(20)


# --- the core refuses (2.2) ------------------------------------------------------------------------------------------


NOT_OUT = {
    "film": lambda sf, **kw: film(sf, "Ф", theatrical=day(5), **kw),
    "game": lambda sf, **kw: game(sf, "И", (PC, "full", day(5).isoformat()), playing={"pc": True}, **kw),
    "series": lambda sf, **kw: seasonal(sf, "С", {1: at(3)}, **kw),
}


@pytest.mark.parametrize("what, mark", [
    ("film", "mark_watched"), ("film", "mark_dropped"),
    ("game", "mark_started"), ("game", "mark_watched"), ("game", "mark_dropped"),
    ("series", "mark_dropped"),
])
def test_a_mark_of_a_title_not_out_is_refused_and_writes_nothing(tracker, session_factory, what, mark):
    title_id = NOT_OUT[what](session_factory)
    film_event(tracker, title_id)  # its undelivered message must stay in the queue
    before = stored(session_factory)

    with pytest.raises(NotReleased) as refused:
        run(getattr(tracker, mark)(title_id))

    with session_factory() as session:
        assert refused.value.kind is session.get(Title, title_id).kind
    assert stored(session_factory) == before


@pytest.mark.parametrize("what, status, mark", [
    ("film", TitleStatus.WATCHED, "mark_watched"),
    ("film", TitleStatus.DROPPED, "mark_dropped"),
    ("film", TitleStatus.WANT, "mark_started"),  # a kind without the button
    ("game", TitleStatus.IN_PROGRESS, "mark_started"),
    ("game", TitleStatus.COMPLETED, "mark_watched"),
    ("series", TitleStatus.DROPPED, "mark_dropped"),
])
def test_a_press_that_changes_nothing_says_so_before_the_rule(tracker, session_factory, what, status, mark):
    title_id = NOT_OUT[what](session_factory, status=status)

    assert run(getattr(tracker, mark)(title_id)).changed is False


@pytest.mark.parametrize("make, mark, status", [
    (lambda sf: film(sf, "Ф", theatrical=day(-1), digital=day(20)), "mark_watched", TitleStatus.WATCHED),
    (lambda sf: film(sf, "Ф", digital=day(0)), "mark_dropped", TitleStatus.DROPPED),
    (lambda sf: game(sf, "И", (PC, "early", day(-1).isoformat())), "mark_started", TitleStatus.IN_PROGRESS),
    (lambda sf: game(sf, "И", (PC, "full", day(-1).isoformat()), (PS5, "full", day(9).isoformat())), "mark_watched",
     TitleStatus.COMPLETED),
    (lambda sf: seasonal(sf, "С", {1: at(-1), 2: at(6)}), "mark_dropped", TitleStatus.DROPPED),
])
def test_a_mark_of_a_title_that_is_out_works_as_before(tracker, session_factory, make, mark, status):
    title_id = make(session_factory)

    assert run(getattr(tracker, mark)(title_id)).changed is True
    assert run(tracker.title_card(title_id)).status == status


def test_a_title_of_the_archive_whose_date_moved_ahead_stays_there_and_comes_back(tracker, session_factory):
    title_id = NOT_OUT["film"](session_factory, status=TitleStatus.WATCHED)

    assert run(tracker.title_card(title_id)).status == TitleStatus.WATCHED
    assert run(tracker.restore_title(title_id)).changed is True
    assert run(tracker.title_card(title_id)).status == TitleStatus.WANT


def test_the_words_of_a_refusal_are_in_the_table_of_kinds():
    ending = " — отметить можно после выхода"
    assert {kind: not_out_text(kind) for kind in KINDS} == {
        TitleKind.MOVIE: "Фильм ещё не вышел" + ending,
        TitleKind.SERIES: "Сериал ещё не вышел" + ending,
        TitleKind.ANIME: "Аниме ещё не вышло" + ending,
        TitleKind.GAME: "Игра ещё не вышла" + ending,
    }


# --- the messages (2.3) ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("event_type", MOVIE_EVENTS)
def test_watched_stands_under_an_event_of_a_film_only_when_it_is_out(event_type):
    assert [a.name for a in event_actions(event_type, 1, 7, released=True)] == [WATCHED, CARD]
    assert [a.name for a in event_actions(event_type, 1, 7, released=False)] == [CARD]
    assert [a.name for a in event_actions(event_type, 1, 7)] == [CARD]  # a caller that does not say offers too little


def test_an_event_of_another_kind_gets_no_watched_though_its_title_is_out():
    assert [a.name for a in event_actions("episode_out", 1, 7, released=True)] == [CARD]


def test_a_message_has_watched_only_for_a_film_that_is_out(telling, session_factory, sender):
    ahead, out = film(session_factory, "Рано", theatrical=day(5)), film(session_factory, "Вышел", theatrical=day(-5))
    film_event(telling, ahead)
    film_event(telling, out)

    run(telling.deliver_pending(force=True))

    assert [without_trailer(actions) for _, actions in sender.sent] == [[(CARD, ahead)], [(WATCHED, out), (CARD, out)]]


def test_a_summary_has_watched_only_for_a_film_that_is_out(telling, session_factory, sender):
    ahead, out = film(session_factory, "Рано", theatrical=day(5)), film(session_factory, "Вышел", theatrical=day(-5))
    film_event(telling, ahead)
    film_event(telling, out)

    run(telling.summary_now())

    [(_, actions)] = sender.sent
    assert actions == [(WATCHED, out), (CARD, ahead), (CARD, out)]


@pytest.mark.parametrize("days, names", [(0, [CARD]), (1, [WATCHED, CARD])])
def test_the_film_is_out_or_not_at_the_moment_of_the_pass(telling, session_factory, sender, days, names):
    tomorrow = film(session_factory, "Ф", theatrical=day(1))
    film_event(telling, tomorrow)

    run(telling.deliver_pending(force=True, now=(NOW + timedelta(days=days)).replace(tzinfo=timezone.utc)))

    [(_, actions)] = sender.sent
    assert [name for name, _ in without_trailer(actions)] == names


def test_a_film_that_cannot_be_read_does_not_stop_the_delivery(telling, session_factory, sender):
    spoiled = put_title(session_factory, "Сломан", MOVIE, year=2020)
    put_state(session_factory, spoiled, "tmdb_movie", {"theatrical_date": "garbage"})
    film_event(telling, spoiled)

    assert run(telling.deliver_pending(force=True)).delivered == 1
    assert [without_trailer(actions) for _, actions in sender.sent] == [[(CARD, spoiled)]]


# --- «Недавно» (2.3) -------------------------------------------------------------------------------------------------


def put_moved(session_factory, title_id):
    """«Премьера перенесена», found two days ago."""
    with session_factory() as session:
        session.add(Event(type=movie_events.DATE_MOVED, title_id=title_id, payload={"text": "🎬 Ф — премьера перенесена"},
                          dedup_key=f"moved:{title_id}", detected_at=at(-2)))
        session.commit()


@pytest.mark.parametrize("make, offered", [
    (lambda sf: film(sf, "Ф", theatrical=day(200)), False),
    (lambda sf: film(sf, "Ф", theatrical=day(0)), True),  # out since: the older row gets the button too
    (lambda sf: film(sf, "Ф", theatrical=day(-30), digital=day(20)), True),  # in the cinema, at home later
    (lambda sf: film(sf, "Ф", theatrical=day(-30), status=TitleStatus.WATCHED), False),
    (lambda sf: film(sf, "Ф", theatrical=day(-30), status=TitleStatus.DROPPED), False),
])
def test_recent_offers_watched_only_under_a_wanted_film_that_is_out_now(tracker, session_factory, make, offered):
    put_moved(session_factory, make(session_factory))

    [row] = [row for one in run(tracker.feed()).recent for row in one.rows if row.event == "Премьера перенесена"]

    assert row.watched is offered


def test_the_feed_asks_the_rule_once(tracker, session_factory, monkeypatch):
    pollers, asked = tracker._feed.pollers, []
    real = pollers.released
    monkeypatch.setattr(pollers, "released", lambda *args: asked.append(1) or real(*args))
    for name in ("А", "Б", "В"):
        put_moved(session_factory, film(session_factory, name, theatrical=day(-1)))

    run(tracker.feed())

    assert asked == [1]


def test_a_series_can_be_marked_by_its_seasons_without_the_rule(tracker, session_factory):
    """The season marks have a rule of their own: something of the season is out."""
    series = seasonal(session_factory, "С", {1: at(-3)}, kind=SERIES)
    [season] = run(tracker.watchable_seasons(series))

    assert run(tracker.toggle_season(series, season.id))[0].watched is True
