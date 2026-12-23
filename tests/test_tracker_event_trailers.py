"""«Трейлер» and «Обзоры» under the messages of the bot (ticket 9.2e.08; spec 7.1 of part 2 of 9.2e): whose trailer each
event has and the order of its buttons, the announced title and not its parent, a season and one part of it, a folded
game, none in the summary, in the Лента and under a sample, a source that is slow or fails, more than ten titles.

The real core on in-memory SQLite; the sources are the fakes of `test_tracker_trailers`."""

import asyncio
import logging
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from anime_fakes import FakeAniList, FakeShikimori
from app.tracker import anime_events, follow_ups, game_events, movie_events, sequel_events, series_events, trailers
from app.tracker.actions import FOLLOW_TYPES, REVIEWS, TRAILER, Action, event_actions, video_actions
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import FULL
from app.tracker.models import PartRecord, SeasonRecord, TitleKind
from test_tracker_game_prices import FakeClock, T0
from test_tracker_trailers import OTHER, VIDEO, WATCH, AskedAnime, AskedGames, AskedSource, game_out
from test_web_card import ABYSS, FILM, SHOW, add, run

OTHER_WATCH = f"https://www.youtube.com/watch?v={OTHER}"
FOLLOW, CARD, FILM_OF, VIDEOS, STORE = "👀 Следить", "📄 Карточка", "🎬 Трейлер", "🔍 Обзоры", "🛒 Открыть в магазине Meta"
SEQUEL = {"kind": "movie", "sequel_id": "9", "sequel_title": "Дюна 3", "date": "2028-12-15"}
EXPANSION = {"kind": "game", "sequel_id": "9", "sequel_title": "Hades II: Тени", "date": "2027-Q4"}
FRANCHISE_FILM = {"film": "Рассвет глубокой души", "shikimori_id": "36862"}
PC, QUEST = {"name": "Hades II", "platform": "pc", "via": ""}, {"name": "Hades II", "platform": "meta_quest", "via": ""}


class Sender:
    """Every message with its buttons, and how many requests for trailers had been made when it went."""

    def __init__(self, sources):
        self.sources, self.sent, self.asked_before = sources, [], []

    async def send(self, message, actions=()):
        self.sent.append((message, list(actions)))
        self.asked_before.append(sum(len(source.packs) for source in self.sources))


@pytest.fixture
def world():
    """The core with one title of each kind; `titles`: kind → its number."""
    films, shows = AskedSource("tmdb_movie", FILM), AskedSource("tmdb_tv", SHOW)
    anime, games = AskedAnime(FakeShikimori(), FakeAniList()), AskedGames()
    games.put("1", game_out((FULL, "2025-01-01")), "Hades II")
    factory, sender = create_session_factory("sqlite://"), Sender((films, shows, anime, games))
    tracker = Tracker(
        factory, clock=FakeClock(T0), sender=sender, sources={"movie": films, "series": shows, "anime": anime, "game": games}
    )
    titles = {kind: add(tracker, kind, number) for kind, number in
              (("movie", "1"), ("series", "10"), ("anime", ABYSS), ("game", "1"))}
    return SimpleNamespace(
        tracker=tracker, factory=factory, sender=sender, titles=titles, movie=films, series=shows, anime=anime, game=games
    )


def event(world, event_type, kind=None, key="", /, **data):
    """An event of the title of `kind` in the queue (None: of no title)."""
    payload = {"text": f"{event_type}{key}", **data}
    title_id = world.titles[kind] if kind else None
    return run(world.tracker.record_event(event_type, payload, f"{event_type}:{key}", title_id=title_id))


def send(world):
    """Everything waiting goes out one by one; the buttons of each message."""
    run(world.tracker.deliver_pending(force=True))
    return [actions for _, actions in world.sender.sent]


def labels(actions):
    return [action.label for action in actions]


def trailer(actions):
    [address] = [action.url for action in actions if action.name == TRAILER]
    return address


def words(address):
    assert address.startswith("https://www.youtube.com/results?")
    return parse_qs(urlsplit(address).query)["search_query"][0]


def asked(world):
    """Every ask of the sources: (kind, ids, season)."""
    return [
        (ask.kind.value, ask.external_ids, ask.season)
        for kind in ("movie", "series", "anime", "game") for pack in getattr(world, kind).packs for ask in pack
    ]


# ---- the table of 7.1 ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("event_type, kind, data, buttons, search, ask", [
    (sequel_events.SEQUEL_ANNOUNCED, "movie", SEQUEL, [FOLLOW, FILM_OF], "Дюна 3 2028 трейлер", ("movie", ("9",), None)),
    *[(one, "game", EXPANSION, [FOLLOW, CARD, FILM_OF], "Hades II: Тени трейлер", ("game", ("9",), None))
      for one in follow_ups.TYPES],
    *[(one, "anime", FRANCHISE_FILM, [CARD, FILM_OF], "Рассвет глубокой души трейлер", ("anime", ("36862",), None))
      for one in (anime_events.MOVIE_ANNOUNCED, anime_events.MOVIE_RELEASED)],
    *[(one, "movie", {}, [CARD, FILM_OF], "Дюна 2021 трейлер", ("movie", ("1",), None))
      for one in (movie_events.DATE_ANNOUNCED, movie_events.DATE_MOVED, movie_events.RELEASED, movie_events.DIGITAL)],
    *[(one, "series", {"season": 2}, [CARD, FILM_OF], "Идущий сезон 2 трейлер", ("series", ("10",), 2))
      for one in (series_events.DATE_ANNOUNCED, series_events.DATE_MOVED, series_events.SEASON_STARTED)],
    *[(one, "game", PC, [CARD, FILM_OF], "Hades II трейлер", ("game", ("1",), None))
      for one in (game_events.DATE_ANNOUNCED, game_events.DATE_MOVED)],
    *[(one, "game", PC, [CARD, FILM_OF, VIDEOS], "Hades II трейлер", ("game", ("1",), None))
      for one in (game_events.RELEASED, game_events.EARLY_ACCESS)],
])
def test_each_event_has_its_buttons_in_order_and_the_trailer_of_what_it_is_about(
    world, event_type, kind, data, buttons, search, ask
):
    if event_type in (game_events.DATE_ANNOUNCED, game_events.DATE_MOVED):
        data = {**data, "date": "2027-03-12", "old": "2027-03-12", "new": "2027-06-09"}
    event(world, event_type, kind, **data)

    [actions] = send(world)

    assert [label for label in labels(actions) if label != "✅ Посмотрел"] == buttons
    assert words(trailer(actions)) == search and asked(world) == [ask]


@pytest.mark.parametrize("event_type", [
    series_events.EPISODE_OUT, series_events.SEASON_ENDED, "steam_discount", "game_russian_added", "source_failure", "web_login",
])
def test_any_other_event_has_no_trailer_and_nothing_is_asked(world, event_type):
    event(world, event_type, "series", season=1, episode=2)

    [actions] = send(world)

    assert not {TRAILER, REVIEWS} & {action.name for action in actions} and asked(world) == []


def test_the_video_is_of_the_announced_title_and_not_of_the_one_it_continues(world):
    world.movie.says, world.game.says = {"1": VIDEO, "9": OTHER}, {"1": VIDEO, "9": OTHER}
    event(world, sequel_events.SEQUEL_ANNOUNCED, "movie", **SEQUEL)
    event(world, follow_ups.EXPANSION_ANNOUNCED, "game", **EXPANSION)

    assert [trailer(actions) for actions in send(world)] == [OTHER_WATCH, OTHER_WATCH]


def test_the_reviews_are_the_search_and_stand_before_the_store(world):
    event(world, game_events.RELEASED, "game", **QUEST, meta_url="https://www.meta.com/experiences/1/")

    [actions] = send(world)

    assert labels(actions) == [CARD, FILM_OF, VIDEOS, STORE]
    assert words(actions[2].url) == "Hades II обзор"


def test_a_game_folded_over_two_platforms_has_one_trailer(world):
    world.game.says = {"1": VIDEO}
    event(world, game_events.RELEASED, "game", "pc", **PC)
    event(world, game_events.RELEASED, "game", "quest", **QUEST, meta_url="https://www.meta.com/experiences/1/")

    [actions] = send(world)

    assert labels(actions) == [CARD, FILM_OF, VIDEOS, STORE] and trailer(actions) == WATCH


# ---- the season and its parts ----------------------------------------------------------------------------------------


def second_part(world):
    """Season 1 of the anime gets a second part with the entry 777; the entry of the first one."""
    with world.factory() as session:
        season = session.scalar(
            select(SeasonRecord.id).where(SeasonRecord.title_id == world.titles["anime"], SeasonRecord.number == 1)
        )
        first = session.scalar(select(PartRecord.shikimori_id).where(PartRecord.season_id == season))
        session.add(
            PartRecord(title_id=world.titles["anime"], season_id=season, number=2, first_episode=9, shikimori_id="777")
        )
        session.commit()
    return first


def test_an_anime_season_is_asked_by_all_its_parts_and_a_part_by_itself_alone(world):
    first = second_part(world)
    event(world, series_events.SEASON_STARTED, "anime", "season", season=1)
    event(world, series_events.DATE_ANNOUNCED, "anime", "part", season=1, part=2)

    send(world)

    assert asked(world) == [("anime", (first, "777"), 1), ("anime", ("777",), 1)]


@pytest.mark.parametrize("data", [{"season": 77}, {"season": 1, "part": 5}])
def test_a_season_or_a_part_the_title_no_longer_has_is_the_search_with_its_number(world, data):
    event(world, series_events.SEASON_STARTED, "anime", **data)

    [actions] = send(world)

    assert words(trailer(actions)).endswith(f" сезон {data['season']} трейлер") and asked(world) == []


def test_a_series_is_asked_by_the_season_of_the_event_whatever_is_watched_next(world):
    world.series.says = {("10", 1): VIDEO, ("10", 2): OTHER}
    event(world, series_events.SEASON_STARTED, "series", season=2, part=1)

    [actions] = send(world)

    assert trailer(actions) == OTHER_WATCH


# ---- where there is none ---------------------------------------------------------------------------------------------


def queue_of_all(world):
    event(world, sequel_events.SEQUEL_ANNOUNCED, "movie", **SEQUEL)
    event(world, follow_ups.EXPANSION_ANNOUNCED, "game", **EXPANSION)
    event(world, game_events.RELEASED, "game", **PC)
    event(world, series_events.SEASON_STARTED, "series", season=1)


def test_a_summary_has_neither_and_asks_nothing(world):
    queue_of_all(world)

    run(world.tracker.summary_now())

    [(_, actions)] = world.sender.sent
    assert actions and not {TRAILER, REVIEWS} & {action.name for action in actions} and asked(world) == []


def test_the_buttons_of_the_summary_and_of_the_feed_never_hold_them():
    types = [*FOLLOW_TYPES, *game_events.TYPES, movie_events.RELEASED, series_events.SEASON_STARTED]

    names = {action.name for one in types for action in event_actions(one, 1, 7, {**SEQUEL, "season": 1}, released=True)}

    assert names and not {TRAILER, REVIEWS} & names


@pytest.mark.parametrize("event_type, kind, data", [
    (game_events.RELEASED, None, PC),  # a sample of «Тестовое событие»: no title
    (sequel_events.SEQUEL_ANNOUNCED, None, SEQUEL),
    (sequel_events.SEQUEL_ANNOUNCED, "movie", {}),  # old events without the fields
    (follow_ups.SEQUEL_ANNOUNCED, "game", {"kind": "game", "sequel_id": "9"}),
    (anime_events.MOVIE_ANNOUNCED, "anime", {"film": "Фильм"}),
    (series_events.SEASON_STARTED, "series", {}),
])
def test_an_event_without_a_title_or_without_its_fields_has_no_button(world, event_type, kind, data):
    event(world, event_type, kind, **data)

    [actions] = send(world)

    assert not {TRAILER, REVIEWS} & {action.name for action in actions} and asked(world) == []


def test_an_event_that_cannot_be_read_goes_without_the_button_and_does_not_stop_the_others(world, caplog):
    event(world, sequel_events.SEQUEL_ANNOUNCED, "movie", **{**SEQUEL, "date": "garbage"})
    event(world, movie_events.DIGITAL, "movie")

    first, second = send(world)

    assert FILM_OF not in labels(first) and FILM_OF in labels(second)
    assert "cannot be read" in caplog.text


def test_reviews_never_come_without_a_trailer_nor_for_what_is_not_out():
    assert video_actions(game_events.RELEASED, "", "r") == []
    assert video_actions(game_events.DATE_MOVED, "t", "r") == [Action(FILM_OF, TRAILER, "t", "t")]


# ---- the asking ------------------------------------------------------------------------------------------------------


def test_everything_is_asked_before_the_first_message_goes(world):
    queue_of_all(world)

    send(world)

    assert world.sender.asked_before == [3] * 4  # a film, a series and both games in one request


def test_a_source_slow_or_down_neither_holds_nor_loses_a_message(world, monkeypatch, caplog):
    assert trailers.BOT_SECONDS == 3
    monkeypatch.setattr(trailers, "BOT_SECONDS", 0.1)
    world.movie.says, world.series.error, world.game.wait = {"9": OTHER}, RuntimeError("no"), 30
    queue_of_all(world)

    async def go():
        return await asyncio.wait_for(world.tracker.deliver_pending(force=True), 5)

    with caplog.at_level(logging.INFO):
        report = run(go())

    assert (report.delivered, report.failed) == (4, 0)
    film, expansion, game, season = [trailer(actions) for _, actions in world.sender.sent]
    assert film == OTHER_WATCH
    assert [words(one) for one in (expansion, game, season)] == [
        "Hades II: Тени трейлер", "Hades II трейлер", "Идущий сезон 1 трейлер"]


def test_of_more_than_ten_titles_the_first_ten_are_asked_and_the_rest_get_the_search(world):
    world.movie.says = {str(number): VIDEO for number in range(100, 112)}
    for number in range(100, 112):
        event(world, sequel_events.SEQUEL_ANNOUNCED, "movie", str(number), **{**SEQUEL, "sequel_id": str(number)})

    found = [trailer(actions) for actions in send(world)]

    assert found[:10] == [WATCH] * 10 and [words(one) for one in found[10:]] == ["Дюна 3 2028 трейлер"] * 2
    assert len(asked(world)) == 10


def test_a_variant_of_an_inbox_item_is_asked_by_its_own_record(world):
    record = world.tracker._trailers.record

    assert words(record(TitleKind.ANIME, "5", "Бездна", 2017).search) == "Бездна сезон 1 трейлер"
    assert words(record(TitleKind.MOVIE, "5", "Дюна", None).search) == "Дюна трейлер"
    assert record(TitleKind.SERIES, "5", "Укрытие", 2023).ask.season == 1
