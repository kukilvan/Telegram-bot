"""The places beside the title that follow the language too (ticket 8.2.03, spec 5 of stage 8.2): the search of the Список
and the Архив, «Недавно», the films of a franchise, expansions and sequels, names of editions and bundles, «Трейлер»."""

import asyncio
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import language
from app.language import Language
from app.tracker import franchise_films, price_events
from app.tracker.core import SettingsChange, Tracker
from app.tracker.db import create_session_factory
from app.tracker.follow_ups import NOT_CHECKED, FollowUps, check
from app.tracker.models import (
    ARCHIVE_STATUSES, Event, ExternalId, MovieRecord, PartRecord, SeasonRecord, SourceSnapshot, Title, TitleKind,
    TitleStatus,
)
from app.tracker.platforms import Platform
from app.tracker.prices import PRICE, Bundle, Price, PriceLook
from app.tracker.sources.igdb_follow_ups import parse_follow_ups
from app.tracker.sources.steam_prices import SteamPriceSource
from app.tracker.sources.tmdb_sequels import SequelSnapshot, TmdbSequelSource
from app.tracker.sources.tmdb_videos import film_trailer, series_trailer
from app.tracker.text_models import TitleText
from test_tracker_trailers import AskedSource
from test_web_card import FILM, FakeSender, FakeSource, add, run

RU, EN = Language.RU, Language.EN
T0 = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
NAIVE = T0.replace(tzinfo=None)
PC, RUSSIA_WIDE = 6, 8


def put(sessions, kind, name, other=None, status=TitleStatus.WANT, original="Original", external_id="1", source=None):
    """A title whose columns are in English, with its other name stored in Russian; its number."""
    with sessions() as session:
        title = Title(
            kind=kind, name=name, original_name=original, genres=[], overview="", status=status, tracking_enabled=True,
            added_at=NAIVE, status_changed_at=NAIVE, year=2026, language=EN,
        )
        session.add(title)
        session.flush()
        session.add(TitleText(title_id=title.id, language=EN, name=name))
        if other:
            session.add(TitleText(title_id=title.id, language=RU, name=other))
        if source:
            session.add(ExternalId(title_id=title.id, source=source, external_id=external_id, role="primary"))
        session.commit()
        return title.id


@pytest.fixture
def sessions():
    return create_session_factory("sqlite://")


def plain_tracker(sessions, **more):
    return Tracker(sessions, clock=lambda: T0, sender=FakeSender(), sources={}, **more)


# --- the search of the Список and the Архив --------------------------------------------------------------------------


@pytest.mark.parametrize("spoken", [RU, EN])
@pytest.mark.parametrize("statuses", [None, ARCHIVE_STATUSES])
def test_the_search_finds_a_title_by_either_name_and_the_original_one(sessions, spoken, statuses):
    status = TitleStatus.WATCHED if statuses else TitleStatus.WANT
    found = put(sessions, TitleKind.MOVIE, "Arrival", "Прибытие", status, original="Story of Your Life")
    put(sessions, TitleKind.MOVIE, "Sicario", "Убийца", status)
    tracker = plain_tracker(sessions)
    language.choose(spoken)

    for query in ("arriv", "прибыт", "ПРИБЫТИЕ", "your life"):
        assert [t.id for t in run(tracker.list_titles(statuses=statuses, query=query))] == [found], query
    assert run(tracker.list_titles(statuses=statuses, query="нет такого")) == []


# --- «Недавно» -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("spoken, line", [(RU, "Вышла серия 4 из 10"), (EN, "Episode 4 of 10 is out")])
def test_the_line_of_an_event_loses_any_known_name_of_the_title(sessions, spoken, line):
    title_id = put(sessions, TitleKind.SERIES, "Silo", "Укрытие")
    with sessions() as session:
        payload = {
            "text": "📺 Укрытие — вышла серия 4 из 10", "en": {"text": "📺 Укрытие — episode 4 of 10 is out"},
        }
        session.add(Event(
            title_id=title_id, type="episode_released", dedup_key="k", payload=payload, detected_at=NAIVE,
        ))
        session.commit()
    language.choose(spoken)

    [day] = run(plain_tracker(sessions).feed()).recent

    assert [(row.title.name, row.event) for row in day.rows] == [("Silo", line)]


# --- «Фильмы франшизы» -----------------------------------------------------------------------------------------------


def anime_with_film(sessions, names):
    with sessions() as session:
        title = Title(
            kind=TitleKind.ANIME, name="Frieren", original_name="Sousou no Frieren", genres=[], overview="",
            status=TitleStatus.WANT, tracking_enabled=True, added_at=NAIVE, status_changed_at=NAIVE, language=EN,
        )
        session.add(title)
        session.flush()
        season = SeasonRecord(title_id=title.id, number=1, name="Frieren", watched=False)
        session.add(season)
        session.flush()
        session.add(PartRecord(title_id=title.id, season_id=season.id, number=1, first_episode=1, shikimori_id="1"))
        session.add(MovieRecord(
            title_id=title.id, name=names["en"], names=names, released=False, shikimori_id="2", aired_on=date(2026, 3, 1),
        ))
        session.commit()
        return title.id


def films_of(tracker, title_id):
    return [line.title_id for line in run(tracker.title_card(title_id)).franchise_movies]


@pytest.mark.parametrize("spoken", [RU, EN])
@pytest.mark.parametrize("film_names, title_name, title_ru", [
    ({"en": "The Movie", "ru": "Фильм"}, "Something Else", "Фильм"),  # the Russian names meet
    ({"en": "The Movie", "ru": "Фильм"}, "The Movie", "Другое"),  # the English ones
])
def test_a_film_of_a_franchise_is_found_by_the_names_of_both_in_either_language(
    sessions, spoken, film_names, title_name, title_ru
):
    film = put(sessions, TitleKind.MOVIE, title_name, title_ru)
    anime = anime_with_film(sessions, film_names)
    tracker = Tracker(sessions, clock=lambda: T0, sender=FakeSender(),
                      sources={"anime": FakeSource("shikimori")})
    language.choose(spoken)

    assert films_of(tracker, anime) == [film]


def test_the_match_takes_the_other_names_of_the_film_and_of_the_title():
    listed = [franchise_films.ListedFilm(1, "A", "A", 2026, TitleStatus.WANT, ("Б",))]

    assert franchise_films.match("В", 2026, listed, 2026) is None
    assert franchise_films.match("В", 2026, listed, 2026, also=("б",)).title_id == 1


# --- «Дополнения» and «Продолжения» of a game ------------------------------------------------------------------------


def answer(name="Blood and Wine", russian="Кровь и вино", follow=True):
    expansion = {
        "id": 5, "name": name, "game_type": 2, "platforms": [PC],
        "alternative_names": [{"name": russian, "comment": "Russian title"}],
        "release_dates": [{"platform": PC, "release_region": RUSSIA_WIDE, "y": 2027, "date_format": 2}],
    }
    return {"id": 1, "name": "Game", "game_type": 0, "expansions": [expansion] if follow else []}


def run_check(previous, snapshot):
    return check(previous, snapshot, "Ведьмак", (Platform.PC,), "il", date(2026, 12, 26))


def test_a_follow_up_keeps_its_name_in_igdb_and_shows_it_in_english():
    [follow_up] = parse_follow_ups(answer()).expansions
    assert (follow_up.name, follow_up.original) == ("Кровь и вино", "Blood and Wine")

    assert follow_up.shown == "Кровь и вино"
    language.choose(EN)
    assert follow_up.shown == "Blood and Wine"


def test_the_message_of_a_follow_up_names_it_by_the_language():
    before = run_check(NOT_CHECKED, parse_follow_ups(answer(follow=False))).state

    [event] = run_check(before, parse_follow_ups(answer())).events

    assert event.data["sequel_title"] == "Кровь и вино" and "Кровь и вино" in event.text
    assert event.english["sequel_title"] == "Blood and Wine" and "Blood and Wine" in event.english["text"]


def test_a_snapshot_from_before_shows_the_name_it_has():
    state = run_check(NOT_CHECKED, parse_follow_ups(answer())).state.state()
    for expansion in state["expansions"]:
        del expansion["original"]
    language.choose(EN)

    [follow_up] = FollowUps.from_state(state).snapshot.expansions

    assert follow_up.shown == "Кровь и вино"


@pytest.mark.parametrize("spoken", [RU, EN])
def test_a_name_alone_is_no_reason_for_a_message(spoken):
    language.choose(spoken)
    old = run_check(NOT_CHECKED, parse_follow_ups(answer())).state.state()
    for expansion in old["expansions"]:
        del expansion["original"]

    result = run_check(FollowUps.from_state(old), parse_follow_ups(answer(name="Blood & Wine", russian="Иначе")))

    assert result.events == ()


# --- «Продолжения» of a film -----------------------------------------------------------------------------------------


class Tmdb:
    def __init__(self):
        self.asked = []

    async def get_movie_with_release_dates(self, movie_id, language="ru"):
        self.asked.append(language)
        return {"id": movie_id, "release_date": "2020-01-01", "belongs_to_collection": {"id": 3}}

    async def get_collection(self, collection_id, language="ru"):
        self.asked.append(language)
        return {"parts": [{"id": 9, "title": "Two" if language == "en-US" else "Два"}]}


@pytest.mark.parametrize("spoken, asked, name", [(RU, "ru", "Два"), (EN, "en-US", "Two")])
def test_the_sequels_are_asked_in_the_language_of_now(spoken, asked, name):
    provider = Tmdb()
    language.choose(spoken)

    snapshot = asyncio.run(TmdbSequelSource(provider).snapshot("1"))

    assert provider.asked == [asked, asked] and snapshot.language is spoken
    assert [part.name for part in snapshot.parts] == [name]


class Sequels:
    source_key = "tmdb_sequels"

    def __init__(self, spoken=RU):
        self.spoken = spoken

    async def snapshot(self, external_id):
        return SequelSnapshot(date(2020, 1, 1), [], self.spoken)


def watched_film(sessions, sequels, language_of_texts=RU):
    out = replace(FILM, theatrical_date=date(2020, 1, 1), digital_date=date(2020, 2, 1))
    tracker = Tracker(
        sessions, clock=lambda: T0, sender=FakeSender(),
        sources={"movie": FakeSource("tmdb_movie", out)}, sequel_sources={"movie": sequels},
    )
    title_id = add(tracker, "movie", FILM.external_id)
    run(tracker.mark_watched(title_id))
    with sessions() as session:
        stored = session.scalar(select(SourceSnapshot).where(SourceSnapshot.source == "tmdb_sequels"))
        stored.next_check_at = NAIVE + timedelta(days=5)
        session.get(Title, title_id).language = language_of_texts
        session.commit()
    return tracker, title_id


def next_check(sessions):
    with sessions() as session:
        return session.scalar(select(SourceSnapshot.next_check_at).where(SourceSnapshot.source == "tmdb_sequels"))


def test_a_change_of_the_language_makes_the_sequel_check_of_a_film_due(sessions):
    tracker, _ = watched_film(sessions, Sequels())

    run(tracker.save_settings(SettingsChange(language="en")))

    assert next_check(sessions) == NAIVE


def test_a_save_of_the_same_language_leaves_the_sequel_check(sessions):
    tracker, _ = watched_film(sessions, Sequels())

    run(tracker.save_settings(SettingsChange(language="ru")))

    assert next_check(sessions) == NAIVE + timedelta(days=5)


@pytest.mark.parametrize("asked_in, due_in", [(EN, timedelta(days=7)), (RU, timedelta())])
def test_an_answer_of_the_other_language_is_looked_at_again_at_once(sessions, asked_in, due_in):
    """A check that began before a change of the language stores old names; it is asked again at the next pass."""
    tracker, _ = watched_film(sessions, Sequels(asked_in), EN)
    language.choose(EN)
    with sessions() as session:
        session.scalar(select(SourceSnapshot).where(SourceSnapshot.source == "tmdb_sequels")).next_check_at = NAIVE
        session.commit()

    run(tracker.poll_due())

    assert next_check(sessions) == NAIVE + due_in


# --- the names of editions and bundles -------------------------------------------------------------------------------


class Steam:
    def __init__(self):
        self.asked = []

    async def store_items(self, appids, country, **more):
        self.asked.append(more)
        return []


@pytest.mark.parametrize("spoken, asked", [(RU, {}), (EN, {"language": "english"})])
def test_the_prices_are_asked_in_the_language_of_now(spoken, asked):
    steam = Steam()
    language.choose(spoken)

    asyncio.run(SteamPriceSource(steam).price_looks(["730"], "il"))

    assert steam.asked == [asked]


def test_a_bundle_whose_name_changed_with_the_language_makes_no_event():
    old = PriceLook("730", "il", PRICE, "₪{}", Price(100), (Bundle("bundle:1", "Набор", 2, 300),))
    new = replace(old, bundles=(Bundle("bundle:1", "Pack", 2, 300),))

    assert price_events.detect_events(1, "Hades", old, new, NAIVE, None, None, NAIVE) == []


# --- «Трейлер» -------------------------------------------------------------------------------------------------------

EARLY, LATE = "2026-01-01T00:00:00.000Z", "2026-02-01T00:00:00.000Z"


def video(key, language_code, published=EARLY, name="Official Trailer"):
    return {
        "site": "YouTube", "official": True, "type": "Trailer", "iso_639_1": language_code, "key": key,
        "name": name, "published_at": published,
    }


def film_answer(*videos, original="fr"):
    return {"original_language": original, "release_date": "2027-01-01", "videos": {"results": list(videos)}}


RUSSIAN_ID, ENGLISH_ID, ORIGINAL_ID = "ru_trailer0", "en_trailer0", "fr_trailer0"


@pytest.mark.parametrize("spoken, videos, expected", [
    (RU, ("ru", "en", "fr"), RUSSIAN_ID), (EN, ("ru", "en", "fr"), ENGLISH_ID), (RU, ("en", "fr"), ENGLISH_ID),
    (EN, ("ru", "fr"), ORIGINAL_ID), (EN, ("ru",), None), (RU, ("fr",), ORIGINAL_ID),
])
def test_the_trailer_is_in_the_language_of_now_then_in_the_original_one(spoken, videos, expected):
    ids = {"ru": RUSSIAN_ID, "en": ENGLISH_ID, "fr": ORIGINAL_ID}
    results = [video(ids[code], code, name="Трейлер trailer") for code in videos]
    today = date(2026, 12, 26)
    series = {"original_language": "fr", "season/1/videos": {"results": results}, "seasons": []}

    assert film_trailer(film_answer(*results), today, spoken) == expected
    assert series_trailer(series, 1, today, spoken) == expected


def test_a_trailer_is_remembered_by_the_language_it_was_asked_in(sessions):
    films = AskedSource("tmdb_movie", FILM)
    tracker = Tracker(sessions, clock=lambda: T0, sender=FakeSender(), sources={"movie": films})
    title_id = add(tracker, "movie", FILM.external_id)
    films.says = {FILM.external_id: "uJqaGLmZpGo"}
    run(tracker.trailer_link(title_id))

    language.choose(EN)
    films.says = {FILM.external_id: "NdvqHc56lE0"}
    assert run(tracker.trailer_link(title_id)).endswith("NdvqHc56lE0")
    language.choose(RU)
    assert run(tracker.trailer_link(title_id)).endswith("uJqaGLmZpGo")

    assert len(films.packs) == 2
