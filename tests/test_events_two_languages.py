"""The events in both languages (`event_words`, spec 4 of stage 8.1): `both` and what goes wrong in it, the payload and its
reading; every detector words the same facts twice; the queue, the folding, «Недавно» and the samples of «Тестовое событие»
follow the language of now, and an event without English stays Russian."""

import asyncio
import re
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.language import Language, choose, say, using
from app.tracker import (
    anime_events, backup_events, delivery, failures, folding, follow_ups, game_events, game_rows, login_events, movie_events, prices,
    price_events, russian, russian_events, sequel_events, series_events, test_samples, wishlist_events,
)
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.event_lines import event_line
from app.tracker.feed_rows import FeedTitle
from app.tracker.event_words import DetectedEvent, both, found_in_both, payload_of, sample, worded
from app.tracker.games import GameState, Release
from app.tracker.models import Event, Title, TitleKind, TitleStatus
from app.tracker.platforms import NO_REGION, REGION_WORDS, WORLD, Platform
from app.tracker.prices import Bundle, Lowest, Money, Price, PriceLook
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Episode, PartCut, Season
from app.tracker.sources.tmdb_movies import MovieSnapshot
from test_tracker_wishlist_message import World, connected

RUSSIAN = re.compile("[А-Яа-яЁё]")
NOW = datetime(2026, 11, 10, 12, 0)
YESTERDAY = NOW - timedelta(days=1)
TODAY = NOW.date()


def run(coro):
    return asyncio.run(coro)


def event(text="текст", key="k", type_="t", **data):
    return DetectedEvent(type_, key, text, data)


# --- `both`, the payload, the reading ---------------------------------------------------------------------------------


def test_the_russian_is_the_text_and_the_english_holds_only_what_differs():
    [found] = both(lambda: [event(say("вышла", "out"), line=say("строка", "line"), name="Silo")])

    assert (found.text, found.data) == ("вышла", {"line": "строка", "name": "Silo"})
    assert found.english == {"text": "out", "line": "line"}
    assert payload_of(found) == {"text": "вышла", "line": "строка", "name": "Silo", "en": {"text": "out", "line": "line"}}


@pytest.mark.parametrize("language", list(Language))
def test_the_payload_does_not_depend_on_the_language_of_now(language):
    choose(language)
    [found] = both(lambda: [event(say("вышла", "out"))])
    assert payload_of(found) == {"text": "вышла", "en": {"text": "out"}}


@pytest.mark.parametrize("english", [
    [], [event(), event(key="k2")], [event(key="other")], [event(type_="other")],
])
def test_an_english_run_that_finds_something_else_leaves_the_russian_alone_with_a_line_in_the_log(caplog, english):
    found = both(lambda: say("ru", "en") == "ru" and [event()] or english)

    assert found == [event()] and payload_of(found[0]) == {"text": "текст"}
    assert "stay Russian" in caplog.text


def test_an_english_run_that_breaks_does_not_lose_the_message(caplog):
    def build():
        if say("ru", "en") == "en":
            raise KeyError("no such word")
        return [event()]

    assert both(build) == [event()]
    assert "cannot be worded in English" in caplog.text


def test_a_russian_run_that_breaks_is_an_error_as_before():
    with pytest.raises(ZeroDivisionError):
        both(lambda: [event(str(1 / 0))])


def test_a_detector_keeps_its_arguments_and_its_name():
    @found_in_both
    def detect(name, *, number=1):
        """Docs."""
        return [event(say(f"{name} вышла", f"{name} is out"), number=number)]

    assert detect.__name__ == "detect" and detect.__doc__ == "Docs."
    assert detect("Silo", number=2)[0].english == {"text": "Silo is out"}


def test_a_payload_is_read_in_the_language_of_now():
    payload = {"text": "вышла", "line": "строка", "pct": 30, "en": {"text": "out", "line": "line"}}
    assert worded(payload) is payload
    with using(Language.EN):
        words = worded(payload)
        assert (words["text"], words["line"], words["pct"]) == ("out", "line", 30)
        assert worded({"text": "старое"}) == {"text": "старое"}
        assert worded({"text": "старое", "en": None})["text"] == "старое"
    assert payload["text"] == "вышла"  # what the database gave is not touched


def test_the_text_of_a_sample_follows_the_language():
    text = sample(lambda: say("да", "yes"))
    assert str(text) == "да"
    with using(Language.EN):
        assert str(text) == "yes"


# --- every detector ---------------------------------------------------------------------------------------------------


def weekly(start, first, last, timing="day"):
    return tuple(Episode(n, start + timedelta(weeks=n - first), timing) for n in range(first, last + 1))


def series(old, new, status=(None, None), observed_at=YESTERDAY, **kwargs):
    states = [
        series_events.ShowState(tuple(seasons), show_status) for seasons, show_status in ((old, status[0]), (new, status[1]))
    ]
    return series_events.detect_events(1, "Silo", *states, observed_at, NOW, **kwargs)


def one_season(*episodes, expected=10):
    return [Season(2, "Сезон 2", expected, tuple(episodes))]


def film(name, released, aired_on=None, aired=ReleaseDate()):
    return SimpleNamespace(name=name, released=released, aired_on=aired_on, aired=aired, ids=SimpleNamespace(shikimori=name))


def game(*records):
    releases = tuple(Release(number, WORLD, kind, ReleaseDate.parse(text)) for number, kind, text in records)
    return GameState(platforms=tuple(sorted({r.platform for r in releases})), releases=releases)


def games(old, new):
    told = (Platform.PC, Platform.PS5, Platform.META_QUEST)
    return game_events.detect_events(1, "Hades II", game(*old), game(*new), "il", told, YESTERDAY, TODAY, TODAY)


def look(price, bundles=()):
    return PriceLook("1145350", "il", prices.PRICE, "₪{}", price, tuple(bundles))


def discounts(new, old=Price(27900), lowest=None, bundles=()):
    return price_events.detect_events(
        1, "Hades II", look(old), look(new, bundles), NOW, timezone.utc, lowest, YESTERDAY
    )


ENDS = datetime(2026, 11, 20, 18, 0)
BREAK = weekly(datetime(2026, 9, 1), 1, 8) + weekly(datetime(2027, 3, 29), 9, 16)  # a season in two parts
SEASON_OUT = weekly(datetime(2026, 9, 8), 1, 10)  # its last episode is out on 10 November


def follow(name, first=None, when=None):
    releases = (Release(6, WORLD, "full", ReleaseDate.parse(when)),) if when else ()
    return follow_ups.FollowUp(name, name, first, (6,), releases)


def announcements():
    before = follow_ups.FollowUps(follow_ups.FollowUpsSnapshot(own_date=date(2015, 5, 19)), frozenset())
    now = follow_ups.FollowUpsSnapshot(
        date(2015, 5, 19), ("The Witcher",), (follow("Songs of the Past", when="2027"),), (follow("The Witcher IV"),)
    )
    return list(follow_ups.check(before, now, "The Witcher 3", (Platform.PC,), "il", TODAY).events)


D = movie_events.MovieDates
DETECTED = {
    "film: date": (lambda: movie_events.detect_events(1, "Dune", D(), D(date(2026, 12, 16)), YESTERDAY, TODAY),
                   ["🎬 Dune — release date announced\nIn cinemas: 16 December 2026"]),
    "film: moved": (lambda: movie_events.detect_events(
        1, "Dune", D(date(2026, 12, 15)), D(date(2027, 1, 22)), YESTERDAY, TODAY),
        ["🎬 Dune — release moved\n15 Dec 2026 → 22 Jan 2027"]),
    "film: out": (lambda: movie_events.detect_events(1, "Dune", D(TODAY, TODAY), D(TODAY, TODAY), YESTERDAY, TODAY),
                  ["🎬 Dune — out in cinemas", "🎬 Dune — out on digital"]),
    "film: sequel": (lambda: sequel_events.detect_sequel_events(
        "Dune", TitleKind.MOVIE, sequel_events.Sequels(), sequel_events.Sequels(parts=(
            sequel_events.Part("2", "Dune: Part Four", date(2028, 12, 15)), sequel_events.Part("3", "Dune: Part Five", None)))),
        ["🎬 Sequel announced: Dune: Part Four\nSequel to “Dune”\nPremiere: 15 December 2028",
         "🎬 Sequel announced: Dune: Part Five\nSequel to “Dune”\nPremiere: not announced"]),
    "season: date": (lambda: series([], one_season(Episode(1, datetime(2027, 7, 8), "day"))),
                     ["📺 Silo — date announced for season 2\nPremiere: 8 July 2027"]),
    "season: moved": (lambda: series(
        one_season(Episode(1, datetime(2027, 7, 8), "day")), one_season(Episode(1, datetime(2027, 7, 15), "day"))),
        ["📺 Silo — season 2 has a new date\n8 Jul 2027 → 15 Jul 2027"]),
    "season: started": (lambda: series(
        one_season(*weekly(datetime(2026, 11, 10), 1, 3)), one_season(*weekly(datetime(2026, 11, 10), 1, 3))),
        ["📺 Silo — season 2 has started\nEpisode 1 of 10 is out · next: Tue, 17 Nov"]),
    "season: ended": (lambda: series(one_season(*SEASON_OUT), one_season(*SEASON_OUT)),
                      ["📺 Silo — season 2 has ended\nThe last episode is out: 10 of 10"]),
    "episode": (lambda: series(
        one_season(*weekly(datetime(2026, 10, 13), 1, 5)), one_season(*weekly(datetime(2026, 10, 13), 1, 5))),
        ["📺 Silo — episode 5 of 10 is out\nSeason 2 · next: not announced"]),
    "episode: moved": (lambda: series(
        one_season(Episode(1, datetime(2026, 11, 1), "day"), Episode(2, datetime(2026, 11, 12), "day")),
        one_season(Episode(1, datetime(2026, 11, 1), "day"), Episode(2, datetime(2026, 11, 19), "day"))),
        ["📺 Silo — episode 2 has a new date\nSeason 2 · Thu, 12 Nov → Thu, 19 Nov"]),
    "part: episode": (lambda: series(
        one_season(*weekly(datetime(2026, 10, 13), 1, 8), *weekly(datetime(2027, 3, 29), 9, 16), expected=16),
        one_season(*weekly(datetime(2026, 10, 13), 1, 8), *weekly(datetime(2027, 3, 29), 9, 16), expected=16)),
        ["📺 Silo — episode 5 is out\nSeason 2, part 1: 5 of 8 out · next: Tue, 17 Nov"]),
    "series: ended": (lambda: series(one_season(), one_season(), ("Returning Series", "Ended")),
                      ["📺 Silo — the series has ended\nThe last season: 2"]),
    "series: canceled": (lambda: series(one_season(), one_season(), ("Returning Series", "Canceled")),
                         ["📺 Silo — the series is canceled\nThe last season: 2"]),
    "anime: hour": (lambda: series(
        one_season(*weekly(datetime(2026, 11, 3, 15, 0), 1, 3, "exact")),
        one_season(*weekly(datetime(2026, 11, 3, 15, 0), 1, 3, "exact")), observed_at=datetime(2026, 11, 1),
        flavor=anime_events.flavor(timezone(timedelta(hours=3)))),
        ["🎌 Silo — season 2 has started\nEpisode 1 of 10 is out · next: Tue, 10 Nov at 18:00"]),
    "anime: films": (lambda: anime_events.detect_movie_events(1, "Jujutsu Kaisen", {"Zero": False}, [
        film("Zero", True, TODAY), film("Two", False, date(2027, 2, 5)), film("Three", False, None, ReleaseDate(2027, 3)),
        film("Four", False)], YESTERDAY.date()),
        ["🎌 Jujutsu Kaisen — a film of the franchise is out\n“Zero”",
         "🎌 Jujutsu Kaisen — a film of the franchise is announced\n“Two” · premiere: 5 February 2027",
         "🎌 Jujutsu Kaisen — a film of the franchise is announced\n“Three” · premiere in March 2027",
         "🎌 Jujutsu Kaisen — a film of the franchise is announced\n“Four” · date not announced"]),
    "game: date": (lambda: games([(6, "full", None)], [(6, "full", "2027-03-12")]),
                   ["🎮 Hades II: date announced for PC — 12 March 2027"]),
    "game: moved": (lambda: games([(6, "full", "2027-03-12")], [(6, "full", "2027-06-09")]),
                    ["🎮 Hades II: new date for PC — 12 March → 9 June 2027"]),
    "game: out by an older console and late": (
        lambda: games([(6, "full", None), (48, "full", None)], [(6, "full", "2026-11-10"), (48, "full", "2026-10-20")]),
        ["🎮 Hades II: out on PC", "🎮 Hades II: out on PS4 (runs on PS5) on 20 October"]),
    "game: early access": (lambda: games([(6, "early", "2026-11-10")], [(6, "early", "2026-11-10")]),
                           ["🎮 Hades II: out in early access on PC"]),
    "game: expansion and series": (announcements, [
        "🎮 Expansion announced: Songs of the Past\nExpansion of “The Witcher 3”\nRelease: 2027",
        "🎮 New game of the series announced: The Witcher IV\nFollows “The Witcher 3”\nRelease: date not announced"]),
    "steam: discount": (lambda: discounts(
        Price(19530, 27900, 30, ENDS), lowest=Lowest(Money(19530, "₪{}"), YESTERDAY),
        bundles=[Bundle("bundle:1", "Hades + Hades II", 2, 25000)]),
        ["🎮 Hades II: 30% off on Steam — ₪279 → ₪195.30, until 20 November\nThe lowest price since the game was added",
         "🎮 Hades II: in the bundle “Hades + Hades II” on Steam (2 games) — ₪250 for the whole set"]),
    "steam: free": (lambda: discounts(Price(0, 27900, 100, ENDS)),
                    ["🎮 Hades II: free to keep on Steam until 20 November (usually ₪279)"]),
    "steam: preorder of an edition": (
        lambda: discounts(Price(120000, 150000, 20, None, preorder=True, edition="Deluxe")),
        ["🎮 Hades II: 20% off the preorder on Steam — ₪1,500 → ₪1,200 (“Deluxe”)"]),
    "steam: page": (lambda: [price_events.steam_page_event(1, "Hades II", "1145350")],
                    ["🎮 Hades II: now has a page on Steam"]),
    "russian: official": (lambda: [russian_events.official_event(
        1, "Stray", russian.Support(*parts), "steam", "1", pc, YESTERDAY)
        for parts, pc in (((True, False), True), ((False, True), False), ((True, True), False))],
        ["🎮 Stray: Russian text added (PC)", "🎮 Stray: Russian voice added", "🎮 Stray: Russian text and voice added"]),
    "russian: fan": (lambda: [russian_events.fan_event(1, "Stray", russian.Support(*parts), "stray", pc, YESTERDAY)
                              for parts, pc in (((True, False), True), ((False, True), False), ((True, True), False))],
                     ["🎮 Stray: fan translation into Russian: text (PC)", "🎮 Stray: fan translation into Russian: voice",
                      "🎮 Stray: fan translation into Russian: text and voice"]),
    "could not check": (lambda: [failures.failure_event("Dune", "TMDb", reason, "s", "k") for reason in
                                 (failures.TIMEOUT, failures.CONNECTION)],
                        ["⚠️ Could not check “Dune”: TMDb did not answer in time. I will try again in 30 min.",
                         "⚠️ Could not check “Dune”: no connection to TMDb. I will try again in 30 min."]),
}
NAMES = ("Dune", "Silo", "Jujutsu Kaisen", "Hades II", "Stray")


@pytest.mark.parametrize("name", DETECTED)
def test_a_detector_words_the_same_facts_in_both_languages(name):
    detect, english = DETECTED[name]
    found = detect()

    assert [e.english["text"] for e in found] == english
    for one in found:
        assert RUSSIAN.search(one.text)
        assert not RUSSIAN.search(str(one.english)), "a Russian word in the English message"
        assert "en" not in one.data and set(one.english) - {"text"} <= {"line"}
    with using(Language.EN):  # the language of now changes nothing in what is stored
        assert [payload_of(e) for e in detect()] == [payload_of(e) for e in found]


@pytest.mark.parametrize("name", DETECTED)
def test_the_name_of_the_title_is_cut_off_every_english_message(name):
    for one in DETECTED[name][0]():
        text = one.english["text"]
        first = text.split("\n", 1)[0]
        if one.type == failures.SOURCE_FAILED or " announced: " in first:
            continue  # not in the Feed; an announcement names the new title
        line = event_line(text, NAMES)
        assert not line[0].islower() and not line.startswith(NAMES), line


def test_the_announcement_of_a_part_and_its_end_name_the_part():
    [ended] = series(one_season(*BREAK[:8], expected=16), one_season(*BREAK, expected=16))
    assert ended.english["text"] == (
        "📺 Silo — season 2, part 1 has ended\nThe last episode of the part is out: 8; part 2 — from 29 March"
    )
    running = one_season(*weekly(datetime(2026, 10, 13), 1, 8), expected=8)
    longer = one_season(*weekly(datetime(2026, 10, 13), 1, 8), *weekly(datetime(2027, 3, 29), 9, 16), expected=16)
    found = {e.type: e for e in series(running, longer)}
    assert found[series_events.DATE_ANNOUNCED].english["text"] == (
        "📺 Silo — date announced for season 2, part 2\nPremiere: 29 March 2027"
    )


def test_the_start_and_the_move_of_a_part():
    cuts = (PartCut(1, 8, "a"), PartCut(9, 8, "b"))
    first = weekly(datetime(2026, 8, 1), 1, 8)

    def parts(start):
        return [Season(2, "Сезон 2", 16, first + weekly(start, 9, 16), cuts)]

    [started] = series(parts(datetime(2026, 11, 10)), parts(datetime(2026, 11, 10)))
    assert started.english["text"] == "📺 Silo — season 2, part 2 has started\nEpisode 9 is out · next: Tue, 17 Nov"
    [moved] = series(parts(datetime(2026, 12, 1)), parts(datetime(2026, 12, 8)))
    assert moved.english["text"] == "📺 Silo — season 2, part 2 has a new date\n1 Dec 2026 → 8 Dec 2026"


# --- prices and words of the tables -----------------------------------------------------------------------------------


@pytest.mark.parametrize("cents, currency, russian_text, english_text", [
    (19530, "₪{}", "₪195,30", "₪195.30"), (27900, "₪{}", "₪279", "₪279"), (134900, "{}₴", "1\u00a0349₴", "1,349₴"),
    (123456789, "{} руб", "1\u00a0234\u00a0567,89 руб", "1,234,567.89 руб"), (0, "₪{}", "бесплатно", "free"),
])
def test_an_amount_keeps_the_currency_where_steam_writes_it(cents, currency, russian_text, english_text):
    assert str(Money(cents, currency)) == russian_text
    with using(Language.EN):
        assert str(Money(cents, currency)) == english_text


def test_the_line_of_russian_knows_no_data_in_english():
    support = russian.Support
    with using(Language.EN):
        assert russian.line(None, False, None, True).no_data and russian.line(None, False, None, True).text == "no data"
        assert russian.line(support(False, False), True, None, True).text == "not officially (PC)"
        assert russian.line(support(True, False), True, support(True, True), False).segments == (
            "Text — official", "Voice — fan translation",
        )
        assert str(REGION_WORDS[NO_REGION]) == "in another country"


def test_the_rules_of_the_delivery_say_what_they_do_in_english():
    rules = delivery.DeliveryRules(workdays=frozenset({6, 0, 1, 2, 3}), quiet_from=datetime(2026, 1, 1, 21).time(),
                                   quiet_until=datetime(2026, 1, 1, 7, 30).time())
    with using(Language.EN):
        assert [rules.now_words(datetime(2026, 11, day, hour)).sentence for day, hour in ((1, 9), (1, 16), (5, 22), (6, 12))] == [
            "Work day: new events come in a summary at 15:00", "Work day: new events come at once",
            "Quiet hours: new events come in a summary tomorrow at 07:30", "Day off: new events come at once",
        ]
        with pytest.raises(ValueError, match="the summary time 22:00 is inside the quiet hours 21:00–07:30"):
            delivery.DeliveryRules(summary_at=datetime(2026, 1, 1, 22).time(), quiet_from=rules.quiet_from,
                                   quiet_until=rules.quiet_until).check()


# --- the queue, the folding, «Недавно» --------------------------------------------------------------------------------


class Sender:
    def __init__(self):
        self.sent = []

    async def send(self, message, actions=()):
        self.sent.append(message)


@pytest.fixture
def base():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(base):
    tracker = Tracker(base, clock=lambda: NOW.replace(tzinfo=timezone.utc), sender=Sender(), sources={}, default_tz=timezone.utc)
    with base() as session:
        session.add(Title(kind=TitleKind.SERIES, name="Silo", original_name="Silo", year=2023, genres=[],
                          status=TitleStatus.IN_PROGRESS, tracking_enabled=True, added_at=YESTERDAY, status_changed_at=NOW))
        session.commit()
    return tracker


def episode(number):
    """The event of an episode as the poll stores it."""
    aired = weekly(NOW.replace(hour=0) - timedelta(weeks=number - 1), 1, number)
    [found] = series(one_season(*aired), one_season(*aired))
    return found


def put(tracker, number, english=True):
    payload = payload_of(episode(number))
    if not english:
        del payload["en"]
    run(tracker.record_event(series_events.EPISODE_OUT, payload, f"e{number}", title_id=1))


def test_a_waiting_message_goes_out_in_the_language_of_its_sending(tracker):
    put(tracker, 5)
    choose(Language.EN)
    run(tracker.deliver_pending(force=True))
    put(tracker, 6)
    choose(Language.RU)
    run(tracker.deliver_pending(force=True))

    english, russian_text = tracker._deliveries.ctx.sender.sent
    assert english.startswith("📺 Silo — episode 5 of 10 is out\nSeason 2")
    assert russian_text.startswith("📺 Silo — вышла серия 6 из 10\nСезон 2")


@pytest.mark.parametrize("language, head, line", [
    (Language.RU, "📋 Сводка · вт, 10 ноя", "📺 Silo — вышли серии 5–6 · Сезон 2 · следующая: не объявлена"),
    (Language.EN, "📋 Summary · Tue, 10 Nov", "📺 Silo — episodes 5–6 are out · Season 2 · next: not announced"),
])
def test_two_episodes_fold_in_a_summary_of_each_language(tracker, language, head, line):
    put(tracker, 5)
    put(tracker, 6)
    choose(language)
    run(tracker.summary_now())
    assert tracker._deliveries.ctx.sender.sent == [f"{head}\n{line}"]


def test_an_event_without_english_stands_on_its_own_line_in_russian(tracker):
    for number in (4, 5, 6):
        put(tracker, number, english=number != 4)
    choose(Language.EN)
    run(tracker.summary_now())
    _, old, folded = tracker._deliveries.ctx.sender.sent[0].split("\n")
    assert old.startswith("📺 Silo — вышла серия 4 из 10") and folded.startswith("📺 Silo — episodes 5–6 are out")


def test_a_name_with_the_mark_of_an_episode_in_it_is_not_cut():
    def waiting(number):
        text = f"📺 Star Wars — episode IV — episode {number} of 10 is out\nSeason 1"
        return folding.Pending(number, number, series_events.EPISODE_OUT, 1, text, {"season": 1, "episode": number}, NOW)

    with using(Language.EN):
        [unit] = folding.fold([waiting(5), waiting(6)], episodes=True)
    assert unit.text == "📺 Star Wars — episode IV — episodes 5–6 are out\nSeason 1"


def recent(tracker):
    return [row.event for day in run(tracker.feed()).recent for row in day.rows]


def test_recent_follows_the_language_and_an_old_event_stays_russian(tracker):
    put(tracker, 5)
    put(tracker, 6)
    assert recent(tracker) == ["Вышли серии 5–6"]
    choose(Language.EN)
    assert recent(tracker) == ["Episodes 5–6 are out"]
    put(tracker, 4, english=False)
    assert recent(tracker) == ["Вышла серия 4 из 10", "Episodes 5–6 are out"]


def test_what_comes_out_of_a_game_is_english_in_the_feed():
    title = FeedTitle(1, TitleKind.GAME, "Hades II")
    state = game((6, "full", "2027-03-12"), (48, "full", "2027-03-12"), (6, "early", "2026-12-01"))
    with using(Language.EN):
        pieces = game_rows.feed_pieces(title, state, (Platform.PC, Platform.PS5), "il", TODAY)
    assert sorted(piece.text for piece in pieces) == ["Early access on PC", "Release on PC and PS4 (runs on PS5)"]


def test_the_russian_of_a_game_found_before_loses_its_name_in_english_too():
    with using(Language.EN):
        assert event_line("🎮 В «Stray» появился русский текст", ["Stray"]) == "Появился русский текст"
        assert event_line("🎮 Для «Stray» вышла народная русская озвучка", ["Stray"]) == "Вышла народная русская озвучка"


def test_folded_discounts_platforms_and_failures_are_of_the_language():
    def waiting(events):
        return [folding.Pending(n, n, e.type, 1, worded(payload_of(e))["text"], worded(payload_of(e)), NOW)
                for n, e in enumerate(events)]

    sale = discounts(Price(8876, 11095, 20, ENDS), Price(11095), Lowest(Money(8876, "₪{}"), YESTERDAY))
    out = games([], [(6, "full", "2026-11-10"), (167, "full", "2026-11-10")])
    failed = [failures.failure_event(name, "TMDb", failures.TIMEOUT, "s", name) for name in ("Dune", "Silo")]
    with using(Language.EN):
        [unit] = folding.fold(waiting(sale * 2), episodes=False, discounts=True)
        assert unit.text == "🎮 Discounts on Steam:\n" + "\n".join(
            ["Hades II — 20% off, ₪110.95 → ₪88.76, until 20 November, the lowest since added"] * 2)
        [unit] = folding.fold(waiting(out), episodes=False)
        assert unit.text == "🎮 Hades II: out on PC and PS5"
        [unit] = folding.fold(waiting(failed), episodes=False)
        assert unit.text == "⚠️ Could not check 2 titles: TMDb did not answer in time. Dune, Silo. I will try again in 30 min."


# --- through the doors that store the events --------------------------------------------------------------------------


class Films:
    source_key = "tmdb_movie"

    def __init__(self):
        self.dates = (None, None)

    async def snapshot(self, external_id):
        if self.dates is None:
            raise TimeoutError
        theatrical, digital = self.dates
        return MovieSnapshot(
            external_id=external_id, name="Dune", original_name="Dune", year=2026, genres=[],
            theatrical_date=theatrical, digital_date=digital,
        )


def test_a_poll_stores_both_languages_of_an_event_and_of_a_failure(base):
    source, clock = Films(), SimpleNamespace(now=NOW.replace(tzinfo=timezone.utc))
    tracker = Tracker(base, clock=lambda: clock.now, sender=Sender(), sources={"movie": source})
    run(tracker.add_title("movie", "1"))
    choose(Language.EN)
    source.dates = (date(2026, 12, 16), None)
    clock.now += timedelta(days=8)
    run(tracker.poll_due())
    source.dates = None
    clock.now += timedelta(days=8)
    run(tracker.poll_due())

    with base() as session:
        announced, failed = session.scalars(select(Event).order_by(Event.id)).all()
    assert announced.payload["text"] == "🎬 Dune — объявлена дата премьеры\nПремьера в кино: 16 декабря 2026"
    assert announced.payload["en"] == {"text": "🎬 Dune — release date announced\nIn cinemas: 16 December 2026"}
    assert failed.payload["text"].startswith("⚠️ Не удалось проверить «Dune»: TMDb не ответил вовремя.")
    assert failed.payload["en"]["text"].startswith("⚠️ Could not check “Dune”: TMDb did not answer in time.")


def test_the_messages_of_the_wishlist_are_stored_in_both_languages():
    world = World()
    for app_id in (10, 11):
        world.igdb.put(app_id)

    async def scenario():
        await connected(world)
        await world.read(10, 11)
        with using(Language.EN):
            await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert world.sender.sent == ["🎮 Added from the Steam wishlist to “Want to play”:\n• Game 910\n• Game 911"]


def test_the_result_of_the_first_read_of_the_wishlist_in_english():
    with using(Language.EN):
        assert wishlist_events.connected_text(1, 2, 1, ["“Tiny Farm”", wishlist_events.shown_name(None, "730")]) == (
            "🎮 Steam wishlist connected: added 1 new game to “Want to play”, 2 were already in the tracker, "
            "1 not brought back: you deleted it, 2 not found: “Tiny Farm”, game no. 730"
        )
        assert not RUSSIAN.search(wishlist_events.connected_text(0, 0, 0, []) + wishlist_events.missed_text(["“A”"])
                                  + wishlist_events.missed_text([f"“{n}”" for n in range(12)]))


NOT_YET = {name for name, *_ in (*backup_events.TEST_SAMPLES, *login_events.TEST_SAMPLES)}  # ticket 8.1.03


def test_every_sample_of_the_test_event_is_english_and_its_russian_stays(tracker):
    sent = tracker._deliveries.ctx.sender.sent
    for one in tracker.test_samples():
        if one.id in NOT_YET:
            continue
        with using(Language.EN):
            run(tracker.send_test_event(one.id))
            assert not RUSSIAN.search(str(one.label))
        run(tracker.send_test_event(one.id))
    english = [text for text in sent if "Test event “" in text]
    assert len(english) * 2 == len(sent) and [text for text in english if RUSSIAN.search(text)] == []


def test_the_moments_of_the_rules_check_are_english(tracker):
    with using(Language.EN):
        labels = [str(check.label) for check in test_samples.DELIVERY_CHECKS]
        result = run(tracker.delivery_check("friday"))
    assert not RUSSIAN.search("".join(labels)) and result.moment == "Fri, 13 Nov at 12:00"
