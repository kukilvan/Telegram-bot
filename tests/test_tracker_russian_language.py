"""«Русский язык» of a game only in Russian (spec 7 of stage 8.2, ticket 04) through the facade on a fake clock: every
line of the section in both languages — no request to Steam and ZoG in English, no block on the card and no line in the
bot's card, the presses of the ZoG page, the samples of «Тестовое событие», «Недавно», the withdrawal of the undelivered
messages in the save — and the pause: a day or less loses nothing, more than a day makes the first check of each game a
reference point, by the save, by a language of `.env` or of a restored base, and while a source answers.

The fakes are those of the Russian checks (`test_tracker_russian_check`, `test_tracker_zog_check`).
"""

import json
from datetime import timedelta

import pytest
from aiogram.types import CallbackQuery
from sqlalchemy import select

from app import language
from app.language import Language
from app.tracker import russian_events, russian_pause
from app.tracker.cards import format_card
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.event_words import payload_of
from app.tracker.models import Event, SettingRecord, TitleKind
from app.tracker.pollers import game_zog
from app.tracker.results import SettingsChange
from app.tracker.russian import Support
from test_tracker_bot import OWNER, make_dispatcher, press_sample_button
from test_tracker_game_prices import FakeClock, MadeUpGames, naive, run
from test_tracker_russian_check import FakeLanguages, failure_sources, russian_texts, snapshot
from test_tracker_steam_events import T0
from test_tracker_zog_check import BALDURS, TEXT, VOICE, FakeZog, Sender, add, card, made_up_page, zog_snapshot

NO = Support(False, False)
BOTH = Support(True, True)
RU, EN = Language.RU, Language.EN
DAY = timedelta(days=1)


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def igdb():
    return MadeUpGames()


@pytest.fixture
def steam():
    return FakeLanguages()


@pytest.fixture
def zog(monkeypatch):
    async def no_wait(seconds):  # the pause between two requests to ZoG
        pass

    monkeypatch.setattr(game_zog, "sleep", no_wait)
    return FakeZog()


@pytest.fixture
def tracker(session_factory, clock, igdb, steam, zog):
    return Tracker(
        session_factory, clock=clock, sender=Sender(), sources={TitleKind.GAME: igdb}, language_source=steam,
        zog_source=zog,
    )


@pytest.fixture
def replies(monkeypatch):
    """What the bot answers a button with."""
    said = []

    async def answer(self, text=None, **kwargs):
        said.append(text)

    monkeypatch.setattr(CallbackQuery, "answer", answer)
    return said


def choose(tracker, spoken):
    """The save of Settings, with the pass of the translation it starts."""
    async def whole():
        await tracker.save_settings(SettingsChange(language=spoken.value))
        while tracker._translation.running:
            await tracker._translation._task

    run(whole())


def later(tracker, clock, **passed):
    clock.advance(**passed)
    run(tracker.poll_due())


def page(*entries):
    return made_up_page("Stray", tuple(f"Русификатор ({entry})" for entry in entries), 2023)


def stray(tracker, igdb, steam, zog, *, official=NO, fan=()):
    """A game looked at by both checks in Russian: its reference point."""
    steam.support[BALDURS] = official
    zog.pages["stray"] = page(*fan)
    title_id = add(tracker, igdb, "Stray")
    run(tracker.poll_due())
    return title_id


def record(tracker, title_id, parts, previous):
    event = russian_events.official_event(title_id, "Stray", parts, "steam", BALDURS, False, previous)
    return run(tracker.record_event(event.type, payload_of(event), event.dedup_key, title_id=title_id))


def recent(tracker):
    """The lines of «Недавно»."""
    return [row.event for day in run(tracker.feed()).recent for row in day.rows]


def pause_row(session_factory):
    with session_factory() as session:
        stored = session.get(SettingRecord, russian_pause.SETTING)
        return None if stored is None else stored.value


# --- in English ------------------------------------------------------------------------------------------------------


def test_in_english_steam_and_zog_are_not_asked_and_the_snapshots_stay(tracker, igdb, steam, zog, session_factory, clock):
    title_id = stray(tracker, igdb, steam, zog, fan=("текст",))
    before = (snapshot(session_factory, title_id).state, zog_snapshot(session_factory, title_id).state)
    choose(tracker, EN)
    new = add(tracker, igdb, "Hades", external_id="2")
    steam.calls.clear(), zog.calls.clear()

    later(tracker, clock, days=8)

    assert (steam.calls, zog.calls) == ([], [])
    assert (snapshot(session_factory, title_id).state, zog_snapshot(session_factory, title_id).state) == before
    assert snapshot(session_factory, new) is None and zog_snapshot(session_factory, new) is None


def test_the_card_has_russian_only_in_russian_and_at_once_with_what_was_known(tracker, igdb, steam, zog):
    title_id = stray(tracker, igdb, steam, zog, official=TEXT, fan=("звук",))
    known = card(tracker, title_id).russian
    assert "Русский: " in format_card(card(tracker, title_id))

    choose(tracker, EN)
    shown = card(tracker, title_id)
    assert shown.russian is None
    assert "Russian" not in format_card(shown) and "Русский" not in format_card(shown)

    steam.calls.clear(), zog.calls.clear()
    choose(tracker, RU)
    back = card(tracker, title_id).russian
    assert (back.line, back.zog_link, back.checked) == (known.line, known.zog_link, known.checked)
    assert (steam.calls, zog.calls) == ([], [])


@pytest.mark.parametrize("press", ["set", "reject"])
def test_the_presses_of_the_zog_page_change_nothing_in_english(press, tracker, igdb, steam, zog, session_factory):
    title_id = stray(tracker, igdb, steam, zog, fan=("текст",))
    before = zog_snapshot(session_factory, title_id).state
    choose(tracker, EN)
    zog.calls.clear()
    link = "https://www.zoneofgames.ru/games/other/"

    result = run(tracker.set_zog_page(title_id, link) if press == "set" else tracker.reject_zog_page(title_id))

    assert not result.changed and zog.calls == []
    assert zog_snapshot(session_factory, title_id).state == before
    choose(tracker, RU)
    assert run(tracker.reject_zog_page(title_id)).changed


def test_the_samples_of_russian_are_offered_only_in_russian(tracker):
    samples = {"game-russian", "game-russian-fan"}
    assert samples <= {sample.id for sample in tracker.test_samples()}
    count = len(tracker.test_samples())

    language.choose(EN)
    assert len(tracker.test_samples()) == count - 2
    assert not samples & {sample.id for sample in tracker.test_samples()}

def test_an_old_button_of_a_sample_of_russian_sends_nothing_in_english(tracker, replies):
    dispatcher = make_dispatcher(tracker)
    language.choose(EN)

    press_sample_button(dispatcher, OWNER, "tev:game-russian")

    assert tracker._deliveries.ctx.sender.sent == []
    assert replies == ["There is no such event anymore, open the menu again."]


def test_recent_hides_the_events_about_russian_in_english_and_keeps_them_in_the_log(
    tracker, igdb, steam, zog, session_factory, clock
):
    title_id = stray(tracker, igdb, steam, zog)
    record(tracker, title_id, TEXT, naive(clock.now))
    run(tracker.deliver_pending(force=True))
    assert recent(tracker) == ["Появился русский текст"]

    choose(tracker, EN)
    assert recent(tracker) == []
    assert len(russian_texts(session_factory)) == 1  # still in the log

    choose(tracker, RU)
    assert recent(tracker) == ["Появился русский текст"]


# --- the save and the queue --------------------------------------------------------------------------------------------


def test_the_change_to_english_withdraws_the_undelivered_messages_and_frees_their_keys(
    tracker, igdb, steam, zog, session_factory, clock
):
    title_id = stray(tracker, igdb, steam, zog)
    record(tracker, title_id, TEXT, naive(clock.now))
    run(tracker.deliver_pending(force=True))
    assert record(tracker, title_id, VOICE, naive(clock.now)) is not None
    run(tracker.record_event("game_release", {"text": "вышла"}, "game:1:released", title_id=title_id))

    choose(tracker, EN)

    with session_factory() as session:
        assert sorted(session.scalars(select(Event.type))) == ["game_release", russian_events.OFFICIAL]
    assert russian_texts(session_factory) == ["🎮 В «Stray» появился русский текст"]  # the delivered one
    choose(tracker, RU)
    assert record(tracker, title_id, VOICE, naive(clock.now)) is not None  # the key is free


def test_a_change_to_english_while_steam_answers_queues_and_stores_nothing(
    tracker, igdb, steam, zog, session_factory, clock
):
    title_id = stray(tracker, igdb, steam, zog)
    before = snapshot(session_factory, title_id).state
    steam.support[BALDURS] = TEXT

    async def english_meanwhile():  # the pass the save starts waits for the poll lock: not awaited here
        await tracker.save_settings(SettingsChange(language="en"))

    steam.during = english_meanwhile
    later(tracker, clock, hours=6)

    assert russian_texts(session_factory) == [] and failure_sources(session_factory) == []
    assert snapshot(session_factory, title_id).state == before
    steam.during = None
    choose(tracker, RU)
    later(tracker, clock, hours=6)
    assert russian_texts(session_factory) == ["🎮 В «Stray» появился русский текст"]  # a short pause loses nothing


def test_a_change_to_english_while_zog_answers_queues_and_stores_nothing(
    tracker, igdb, steam, zog, session_factory, clock, monkeypatch
):
    title_id = stray(tracker, igdb, steam, zog)
    before = zog_snapshot(session_factory, title_id).state
    zog.pages["stray"] = page("текст")
    answer = zog.page

    async def english_meanwhile(name):
        await tracker.save_settings(SettingsChange(language="en"))
        return await answer(name)

    monkeypatch.setattr(zog, "page", english_meanwhile)
    later(tracker, clock, days=7)

    assert russian_texts(session_factory) == []
    assert zog_snapshot(session_factory, title_id).state == before


# --- the pause ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("length, told", [
    (DAY, ["🎮 В «Stray» появилась русская озвучка", "🎮 В «Stray» появился русский текст"]),
    (DAY + timedelta(seconds=1), ["🎮 В «Stray» появился русский текст"]),
])
def test_steam_after_a_pause(length, told, tracker, igdb, steam, zog, session_factory, clock):
    stray(tracker, igdb, steam, zog)
    choose(tracker, EN)
    steam.support[BALDURS] = VOICE
    clock.advance(seconds=length.total_seconds())
    choose(tracker, RU)

    run(tracker.poll_due())
    steam.support[BALDURS] = BOTH
    later(tracker, clock, hours=6)

    assert russian_texts(session_factory) == told


@pytest.mark.parametrize("length, told", [
    (DAY, [
        "🎮 Для «Stray» вышел народный русский перевод текста", "🎮 Для «Stray» вышла народная русская озвучка",
    ]),
    (DAY + timedelta(seconds=1), ["🎮 Для «Stray» вышла народная русская озвучка"]),
])
def test_zog_after_a_pause(length, told, tracker, igdb, steam, zog, session_factory, clock):
    stray(tracker, igdb, steam, zog)
    choose(tracker, EN)
    zog.pages["stray"] = page("текст")
    clock.advance(seconds=length.total_seconds())
    choose(tracker, RU)

    later(tracker, clock, days=7)  # the weekly check comes days after the return: still the first one
    zog.pages["stray"] = page("текст", "звук")
    later(tracker, clock, days=7)

    assert russian_texts(session_factory) == told


def test_steam_silent_at_the_first_check_leaves_the_reference_point_for_the_next(
    tracker, igdb, steam, zog, session_factory, clock
):
    title_id = stray(tracker, igdb, steam, zog)
    choose(tracker, EN)
    clock.advance(days=30)
    choose(tracker, RU)
    steam.support[BALDURS] = None

    run(tracker.poll_due())
    steam.support[BALDURS] = TEXT
    later(tracker, clock, hours=6)
    assert russian_texts(session_factory) == []

    steam.support[BALDURS] = BOTH
    later(tracker, clock, hours=6)
    assert russian_texts(session_factory) == ["🎮 В «Stray» появилась русская озвучка"]
    assert snapshot(session_factory, title_id).observed_at == naive(clock.now)


def test_an_unreadable_page_at_the_first_check_leaves_the_reference_point_for_the_next(
    tracker, igdb, steam, zog, session_factory, clock
):
    stray(tracker, igdb, steam, zog)
    choose(tracker, EN)
    clock.advance(days=30)
    choose(tracker, RU)
    zog.pages["stray"] = made_up_page("Stray", (), 2023) + "<table><tr><td>Переводы:</td></tr></table>"

    run(tracker.poll_due())
    zog.pages["stray"] = page("текст")
    later(tracker, clock, days=7)

    assert russian_texts(session_factory) == []


def test_a_short_pause_does_not_forget_a_long_one_for_a_game_not_looked_at_since(
    tracker, igdb, steam, zog, session_factory, clock
):
    stray(tracker, igdb, steam, zog)
    choose(tracker, EN)
    clock.advance(days=30)
    choose(tracker, RU)
    ended = pause_row(session_factory)
    choose(tracker, EN)
    clock.advance(hours=1)
    choose(tracker, RU)
    assert pause_row(session_factory) == ended

    steam.support[BALDURS] = TEXT
    run(tracker.poll_due())

    assert russian_texts(session_factory) == []


def test_a_language_of_env_or_of_a_restored_base_counts_the_pause_at_the_start(
    tracker, igdb, steam, zog, session_factory, clock
):
    title_id = stray(tracker, igdb, steam, zog)
    record(tracker, title_id, VOICE, naive(clock.now))
    began = naive(clock.now).isoformat()

    language.choose(EN)  # as the start of the app reads it, with no save
    run(tracker.follow_language())

    assert russian_texts(session_factory) == []  # withdrawn before it can go out
    assert pause_row(session_factory) == {"from": began, "until": None}
    clock.advance(days=2)
    run(tracker.follow_language())  # another start in English: the pause began where it did
    assert pause_row(session_factory) == {"from": began, "until": None}

    language.choose(RU)
    run(tracker.follow_language())
    steam.support[BALDURS] = TEXT
    run(tracker.poll_due())

    assert pause_row(session_factory) == {"from": None, "until": naive(clock.now).isoformat()}
    assert russian_texts(session_factory) == []


def test_the_row_of_the_pause_is_not_in_the_export(tracker, session_factory):
    choose(tracker, EN)
    assert pause_row(session_factory) is not None

    settings = json.loads(run(tracker.export_all()).content)["settings"]

    assert settings == {"language": "en"}
