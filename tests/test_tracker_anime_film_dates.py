"""A franchise film known by the month or the year (spec 7 of stage 9.2a, KI-85): the precision kept from Shikimori
through the chain, the base and back; the message «премьера в апреле 2027»; the «Позже» piece on the end of the period
with its label, never in «Скоро», gone after the period; the export; the history rule by the end of the period; nothing
new when the day becomes known; the stored date and precision kept when Shikimori drops the date.

The precisions are those of the saved answer `premiere_precision.json` (9.1c): «Монолог фармацевта», season 3 part 2
(April 2027, `day: null`) and «Реинкарнация безработного» III part 2 (2027, `month: null`), put on films. The polls run
through the facade on «Made in Abyss» (its last film «Mezameru Shinpi Part 2» is announced with no date in the saved
chain): fake clock, the real Shikimori adapter over the saved answers, in-memory SQLite.
"""

import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from anime_fakes import FakeShikimori, real_anilist
from app.tracker import anime_events, export_all, feed_rows
from app.tracker.cards import format_card
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.feed_rows import FeedTitle
from app.tracker.models import EpisodeTiming, MovieRecord, SourceSnapshot, TitleKind
from app.tracker.release_dates import NOT_ANNOUNCED, ReleaseDate
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.shikimori_chain import SourceIds, build_snapshot, parse_entry

FIXTURE = Path(__file__).parent / "fixtures" / "shikimori" / "premiere_precision.json"
SAVED = {raw["id"]: raw["airedOn"] for raw in json.loads(FIXTURE.read_text(encoding="utf-8"))["data"]["animes"]}
IN_APRIL = SAVED["62841"]  # {"date": "2027-04-01", "year": 2027, "month": 4, "day": None}
IN_2027 = SAVED["65077"]  # {"date": "2027-01-01", "year": 2027, "month": None, "day": None}
NINTH_OF_APRIL = {"date": "2027-04-09", "year": 2027, "month": 4, "day": 9}
NO_DATE = {"date": None, "year": None, "month": None, "day": None}
APRIL, YEAR_2027 = ReleaseDate(2027, 4), ReleaseDate(2027)
MONTH, YEAR = EpisodeTiming.MONTH, EpisodeTiming.YEAR

ABYSS, LAST_FILM, FILM_BEFORE = "34599", "65248", "54250"
T0 = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
TITLE = FeedTitle(7, TitleKind.ANIME, "Made in Abyss")


def film_entry(sid, aired_on, status="anons"):
    return parse_entry({"id": sid, "name": f"Film {sid}", "kind": "movie", "status": status, "airedOn": aired_on})


def film(aired, released=False, sid="1"):
    """A film of the chain as `detect_movie_events` reads it."""
    return SimpleNamespace(ids=SourceIds(sid, None), name="Фильм", aired_on=aired.start, aired=aired, released=released)


# --- the chain and the base (7.1) -----------------------------------------------------------------------------------


def test_the_chain_keeps_the_month_and_the_year_of_a_film():
    snapshot = build_snapshot({"1": film_entry("1", IN_APRIL), "2": film_entry("2", IN_2027), "3": film_entry("3", None)})
    movies = {m.ids.shikimori: m for m in snapshot.movies}

    assert (movies["1"].aired, movies["1"].aired_on, movies["1"].timing) == (APRIL, date(2027, 4, 1), MONTH)
    assert (movies["2"].aired, movies["2"].aired_on, movies["2"].timing) == (YEAR_2027, date(2027, 1, 1), YEAR)
    assert (movies["3"].aired, movies["3"].aired_on, movies["3"].timing) == (NOT_ANNOUNCED, None, None)


def test_a_film_with_a_day_has_no_timing():
    [movie] = build_snapshot({"1": film_entry("1", NINTH_OF_APRIL)}).movies

    assert (movie.aired, movie.timing) == (ReleaseDate(2027, 4, 9), None)


def test_the_stored_row_gives_the_date_back_as_precisely_as_it_was_kept():
    assert MovieRecord(aired_on=date(2027, 4, 1), aired_timing=MONTH).aired == APRIL
    assert MovieRecord(aired_on=date(2027, 1, 1), aired_timing=YEAR).aired == YEAR_2027
    assert MovieRecord(aired_on=date(2027, 4, 9), aired_timing=None).aired == ReleaseDate(2027, 4, 9)
    assert MovieRecord(aired_on=None, aired_timing=None).aired == NOT_ANNOUNCED


# --- how it reads (7.2) ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "premiere, words",
    [
        (ReleaseDate(2027, 3, 12), "«Фильм» · премьера: 12 марта 2027"),
        (ReleaseDate(2027, 3), "«Фильм» · премьера в марте 2027"),
        (YEAR_2027, "«Фильм» · премьера в 2027"),
        (NOT_ANNOUNCED, "«Фильм» · дата не объявлена"),
    ],
)
def test_the_announcement_names_the_premiere_as_precisely_as_known(premiere, words):
    assert anime_events.message_movie_announced("Аниме", "Фильм", premiere) == (
        f"🎌 Аниме — анонсирован фильм франшизы\n{words}"
    )


def test_a_film_known_by_the_month_stands_in_later_on_the_last_day_of_the_month_never_in_soon():
    today = date(2027, 4, 25)  # the end of April is within the 14 days of «Скоро»
    pieces = feed_rows.franchise_pieces(TITLE, [("Фильм", APRIL)], today)

    soon, later = feed_rows.upcoming(pieces, today)

    assert [(p.day, p.rough.label, p.text) for p in pieces] == [(date(2027, 4, 30), "апрель 2027", "Фильм «Фильм»")]
    assert soon == () and [(r.day, r.rough.label) for g in later for r in g.rows] == [(date(2027, 4, 30), "апрель 2027")]


def test_a_film_of_the_current_month_stays_and_one_whose_period_ended_goes():
    assert [p.rough.label for p in feed_rows.franchise_pieces(TITLE, [("Фильм", APRIL)], date(2027, 4, 15))] == ["апрель 2027"]
    assert [p.rough.label for p in feed_rows.franchise_pieces(TITLE, [("Фильм", YEAR_2027)], date(2027, 12, 31))] == ["2027"]
    assert feed_rows.franchise_pieces(TITLE, [("Фильм", APRIL)], date(2027, 5, 1)) == []


def test_a_film_with_a_day_stays_in_soon_as_before():
    pieces = feed_rows.franchise_pieces(TITLE, [("Фильм", ReleaseDate(2027, 4, 9))], date(2027, 4, 1))

    soon, later = feed_rows.upcoming(pieces, date(2027, 4, 1))

    assert [(p.day, p.rough) for p in pieces] == [(date(2027, 4, 9), None)]
    assert [day.day for day in soon] == [date(2027, 4, 9)] and later == ()


def test_the_export_gives_the_period_of_an_approximate_film_and_the_day_of_an_exact_one():
    month = MovieRecord(name="Фильм", aired_on=date(2027, 4, 1), aired_timing=MONTH, released=False)
    year = MovieRecord(name="Фильм", aired_on=date(2027, 1, 1), aired_timing=YEAR, released=False)
    day = MovieRecord(name="Фильм", aired_on=date(2027, 4, 9), aired_timing=None, released=False)

    assert export_all._movie(month) == {"name": "Фильм", "aired_on": None, "approximate": "2027-04", "released": False}
    assert export_all._movie(year) == {"name": "Фильм", "aired_on": None, "approximate": "2027", "released": False}
    assert export_all._movie(day) == {"name": "Фильм", "aired_on": "2027-04-09", "released": False}


# --- events (7.3) ---------------------------------------------------------------------------------------------------


def released(stored, movie, observed_on):
    return [e for e in anime_events.detect_movie_events(1, "Аниме", stored, [movie], observed_on)
            if e.type == anime_events.MOVIE_RELEASED]


def test_a_film_out_in_its_month_seen_before_the_month_ended_is_news_with_no_day():
    [event] = released({}, film(APRIL, released=True), date(2027, 4, 20))

    assert event.happened_at is None


def test_a_film_out_whose_period_ended_before_the_look_is_history():
    assert released({}, film(APRIL, released=True), date(2027, 5, 1)) == []
    assert released({}, film(YEAR_2027, released=True), date(2028, 1, 1)) == []
    assert released({}, film(YEAR_2027, released=True), date(2027, 12, 31)) != []


def test_a_film_with_a_day_keeps_the_rule_of_the_day():
    assert released({}, film(ReleaseDate(2027, 4, 9), released=True), date(2027, 4, 9)) == []
    [event] = released({}, film(ReleaseDate(2027, 4, 9), released=True), date(2027, 4, 8))
    assert event.happened_at == datetime(2027, 4, 9)


def test_a_known_film_whose_day_becomes_known_sends_nothing():
    assert anime_events.detect_movie_events(1, "Аниме", {"1": False}, [film(ReleaseDate(2027, 4, 9))], T0.date()) == []


# --- through the facade -----------------------------------------------------------------------------------------------


class FakeClock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class FakeSender:
    def __init__(self):
        self.sent = []

    async def send(self, message, actions=()):
        self.sent.append(message)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def sender():
    return FakeSender()


@pytest.fixture
def shikimori():
    shikimori = FakeShikimori("made_in_abyss.json")
    shikimori.by_id[LAST_FILM]["airedOn"] = IN_APRIL
    return shikimori


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory, clock, sender, shikimori):
    return Tracker(
        session_factory, clock=clock, sender=sender, default_tz=ZoneInfo("Europe/Moscow"),
        sources={"anime": ShikimoriAnimeSource(shikimori, real_anilist())},
    )


def poll(tracker, clock, session_factory, title_id):
    """The next pass with the Shikimori snapshot due, as after migration 0020."""
    clock.now += timedelta(minutes=1)
    with session_factory() as s:
        s.scalar(select(SourceSnapshot).where(SourceSnapshot.title_id == title_id)).next_check_at = clock().replace(
            tzinfo=None
        )
        s.commit()
    run(tracker.poll_due())
    run(tracker.deliver_pending())


def stored(session_factory, title_id):
    with session_factory() as s:
        row = s.scalar(select(MovieRecord).where(MovieRecord.title_id == title_id, MovieRecord.shikimori_id == LAST_FILM))
        return row.aired_on, row.aired_timing


def later(tracker, title_id):
    rows = [row for group in run(tracker.feed()).later for row in group.rows if row.title.id == title_id]
    return [(row.rough.label if row.rough else "", row.text) for row in rows]


def test_an_added_franchise_keeps_the_month_and_shows_it_in_later_the_card_and_the_export(tracker, session_factory):
    title_id = run(tracker.add_title("anime", ABYSS)).title_id

    document = json.loads(run(tracker.export_all()).content)
    [title] = [t for t in document["titles"] if t["id"] == title_id]
    card = format_card(run(tracker.title_card(title_id)))

    assert stored(session_factory, title_id) == (date(2027, 4, 1), MONTH)
    assert [when for when, _ in later(tracker, title_id)] == ["апрель 2027"]
    assert title["franchise_movies"][-1]["aired_on"] is None
    assert title["franchise_movies"][-1]["approximate"] == "2027-04"
    assert "(2027) — анонсирован" in card and "1 апреля" not in card


def test_a_film_new_in_the_chain_is_announced_by_its_month(tracker, clock, sender, session_factory, shikimori):
    links = shikimori.by_id[FILM_BEFORE]["related"]
    shikimori.by_id[FILM_BEFORE]["related"] = [r for r in links if not (r.get("anime") or {}).get("id") == LAST_FILM]
    title_id = run(tracker.add_title("anime", ABYSS)).title_id
    shikimori.by_id[FILM_BEFORE]["related"] = links

    poll(tracker, clock, session_factory, title_id)

    [message] = sender.sent
    assert "анонсирован фильм франшизы" in message and message.endswith(" · премьера в апреле 2027")


def test_the_year_then_a_silent_source_then_the_day_send_nothing_and_keep_what_is_known(
    tracker, clock, sender, session_factory, shikimori
):
    title_id = run(tracker.add_title("anime", ABYSS)).title_id

    shikimori.by_id[LAST_FILM]["airedOn"] = IN_2027
    poll(tracker, clock, session_factory, title_id)
    assert stored(session_factory, title_id) == (date(2027, 1, 1), YEAR)

    shikimori.by_id[LAST_FILM]["airedOn"] = NO_DATE
    poll(tracker, clock, session_factory, title_id)
    assert stored(session_factory, title_id) == (date(2027, 1, 1), YEAR)

    shikimori.by_id[LAST_FILM]["airedOn"] = NINTH_OF_APRIL
    poll(tracker, clock, session_factory, title_id)
    assert stored(session_factory, title_id) == (date(2027, 4, 9), None)
    assert [when for when, _ in later(tracker, title_id)] == [""]  # «Позже» on the day itself, with no label

    assert sender.sent == []


def test_the_feed_reads_a_film_of_the_current_month_whose_first_day_is_past(tracker, clock, session_factory):
    title_id = run(tracker.add_title("anime", ABYSS)).title_id

    clock.now = datetime(2027, 4, 15, 12, 0, tzinfo=timezone.utc)
    in_april = later(tracker, title_id)
    clock.now = datetime(2027, 5, 1, 12, 0, tzinfo=timezone.utc)

    assert [when for when, _ in in_april] == ["апрель 2027"]
    assert later(tracker, title_id) == []
