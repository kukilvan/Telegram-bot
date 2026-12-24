"""The Steam wishlist through the facade (stage 6.6, ticket 01): the profile saved, refused, changed and cleared; the check —
new, gone and returned games, a hidden and an empty wishlist, a failure, the moment of the next check, one check at a time,
the profile changed while it runs; the lines of Settings (table 6.2). Nothing is added and nothing is queued."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, select

from app.providers.steam import SteamError
from app.tracker.core import SettingsField, SettingsRefused, Tracker, WishlistBlock
from app.tracker.db import create_session_factory
from app.tracker.models import DeliveryItem, Event, Title
from app.tracker.sources.steam_wishlist import Wish
from app.tracker.wishlist import BAD_LINK, CHECK_EVERY, NO_SUCH_PROFILE, NOT_SAVED, RETRY_AFTER
from app.tracker.wishlist_models import WishlistGameRecord, WishlistOutcome, WishlistProblem, WishlistRecord
from app.tracker.wishlist_rows import (
    CHECKING, EVERY, FAILED, HIDDEN, HIDDEN_SHORT, NO_PROFILE, READING, profile_link, wishlist_block,
)

T0 = datetime(2026, 12, 24, 11, 5, tzinfo=timezone.utc)  # 14:05 in Moscow
NAIVE = T0.replace(tzinfo=None)
ONE, TWO = "76561190000000001", "76561190000000002"
OLD = datetime(2026, 1, 1)


def wishes(*numbers, at=OLD):
    return tuple(Wish(str(number), at) for number in numbers)


class FakeSender:
    def __init__(self):
        self.sent = []

    async def send(self, message, actions=()):
        self.sent.append(message)


class FakeWishlist:
    """`answers` by profile: a tuple of wishes, None (hidden) or an exception; `gate` holds an answer back."""

    def __init__(self):
        self.pages = {"id/primer": ONE, f"profiles/{ONE}": ONE, f"profiles/{TWO}": TWO}
        self.answers = {ONE: wishes(10, 20), TWO: wishes(30)}
        self.asked, self.asked_pages = [], []
        self.gate = None

    async def profile(self, path):
        self.asked_pages.append(path)
        page = self.pages.get(path)
        if isinstance(page, Exception):
            raise page
        return page

    async def wishlist(self, profile):
        self.asked.append(profile)
        answer = self.answers[profile]
        if self.gate is not None:
            await self.gate.wait()
        if isinstance(answer, Exception):
            raise answer
        return answer


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


class World:
    def __init__(self, url="sqlite://"):
        self.steam, self.clock, self.sender = FakeWishlist(), Clock(), FakeSender()
        self.factory = create_session_factory(url)
        self.tracker = Tracker(
            self.factory, clock=self.clock, sender=self.sender, default_tz=ZoneInfo("Europe/Moscow"), wishlist_source=self.steam
        )

    async def settle(self):
        """The check that runs ends."""
        task = self.tracker._wishlist._task
        if task is not None:
            await task

    async def save(self, text):
        await self.tracker.save_steam_profile(text)
        await self.settle()

    async def press(self):
        await self.tracker.check_steam_wishlist()
        await self.settle()

    async def beat(self):
        await self.tracker.check_steam_wishlist_due()
        await self.settle()

    def state(self):
        with self.factory() as session:
            return session.scalar(select(WishlistRecord))

    def games(self):
        """Steam number → in the wishlist."""
        with self.factory() as session:
            return {row.appid: row.present for row in session.scalars(select(WishlistGameRecord))}

    def game(self, appid):
        with self.factory() as session:
            return session.get(WishlistGameRecord, appid)

    def change(self, appid, **values):
        with self.factory() as session:
            row = session.get(WishlistGameRecord, appid)
            for name, value in values.items():
                setattr(row, name, value)
            session.commit()


@pytest.fixture
def world():
    return World()


def run(coro):
    return asyncio.run(coro)


def refusal(world, text):
    with pytest.raises(SettingsRefused) as caught:
        run(world.save(text))
    assert caught.value.field is SettingsField.STEAM_PROFILE
    return caught.value.text


# --- the profile ---


def test_a_saved_profile_is_kept_by_its_number_and_checked_at_once(world):
    run(world.save(" https://steamcommunity.com/id/primer/ "))

    state = world.state()
    assert (state.id, state.profile, state.count, state.problem) == (1, ONE, 2, None)
    assert state.read_at == NAIVE and state.next_check_at == NAIVE + CHECK_EVERY and state.connected_at is None
    assert world.steam.asked_pages == ["id/primer"] and world.steam.asked == [ONE]


def test_every_refusal_has_its_words_and_leaves_the_old_profile(world, caplog):
    run(world.save(TWO))
    world.steam.pages |= {"id/nobody": None, "id/broken": SteamError("Steam profile page failed (HTTP 502)", 502)}

    assert refusal(world, "https://example.com") == BAD_LINK
    assert refusal(world, "steamcommunity.com/id/nobody") == NO_SUCH_PROFILE
    assert refusal(world, "steamcommunity.com/id/broken") == NOT_SAVED
    assert "https://example.com" not in BAD_LINK and "HTTP 502" in caplog.text
    assert world.state().profile == TWO and world.games() == {"30": True} and world.steam.asked == [TWO]


def test_the_words_of_the_refusals():
    assert BAD_LINK == ("Профиль Steam: вставьте ссылку вида https://steamcommunity.com/id/… или "
                        "https://steamcommunity.com/profiles/…")
    assert NO_SUCH_PROFILE == "Профиль Steam не найден, проверьте ссылку"
    assert NOT_SAVED == "Steam не ответил, профиль не сохранён. Попробуйте чуть позже"


def test_the_same_profile_starts_nothing_by_its_number_or_its_name(world):
    run(world.save(ONE))

    run(world.save(profile_link(ONE)))
    assert len(world.steam.asked_pages) == 1  # the page was asked when it was saved
    run(world.save("steamcommunity.com/id/primer"))

    assert world.steam.asked == [ONE] and world.state().next_check_at == NAIVE + CHECK_EVERY


def test_another_profile_begins_anew_and_only_the_deleted_games_are_remembered(world):
    run(world.save(ONE))
    world.change("10", outcome=WishlistOutcome.DECLINED, told=True)
    world.change("20", outcome=WishlistOutcome.ADDED)

    run(world.save(TWO))

    assert world.state().profile == TWO and world.state().count == 1
    assert world.games() == {"10": False, "30": True} and world.game("10").outcome is WishlistOutcome.DECLINED


@pytest.mark.parametrize("empty", ["", "  \n"])
def test_an_empty_field_stops_the_following_and_a_second_one_changes_nothing(world, empty):
    run(world.save(ONE))
    world.change("20", outcome=WishlistOutcome.DECLINED)

    for _ in range(2):
        run(world.save(empty))
        assert world.state() is None and world.games() == {"20": False}
    assert run(world.tracker.steam_wishlist()) == WishlistBlock()
    run(world.beat())
    run(world.press())
    assert world.steam.asked == [ONE]


def test_without_a_source_a_profile_is_not_saved_and_the_job_does_nothing():
    world = World()
    tracker = Tracker(world.factory, clock=world.clock, sender=world.sender)

    with pytest.raises(SettingsRefused):
        run(tracker.save_steam_profile(ONE))
    run(tracker.check_steam_wishlist_due())
    assert world.state() is None


# --- the check ---


def test_a_new_a_gone_and_a_returned_game(world):
    async def scenario():
        await world.save(ONE)
        world.steam.answers[ONE] = wishes(20, 40)
        await world.press()
        assert world.games() == {"10": False, "20": True, "40": True} and world.state().count == 2
        world.steam.answers[ONE] = wishes(10, 20, at=datetime(2026, 12, 1))
        await world.press()

    run(scenario())
    assert world.games() == {"10": True, "20": True, "40": False}
    assert world.game("10").wished_at == datetime(2026, 12, 1)  # put there again: a new wish


def test_a_game_without_its_moment_has_that_of_the_check_and_keeps_a_known_one(world):
    world.steam.answers[ONE] = (Wish("10", None), Wish("20", OLD))

    async def scenario():
        await world.save(ONE)
        world.clock.now += timedelta(days=1)
        world.steam.answers[ONE] = (Wish("10", None), Wish("20", None))
        await world.press()

    run(scenario())
    assert (world.game("10").wished_at, world.game("20").wished_at) == (NAIVE, OLD)


def test_an_empty_wishlist_is_believed_at_once(world):
    async def scenario():
        await world.save(ONE)
        world.steam.answers[ONE] = ()
        await world.press()

    run(scenario())
    assert world.games() == {"10": False, "20": False} and (world.state().count, world.state().problem) == (0, None)


@pytest.mark.parametrize("answer, problem, again", [
    (None, WishlistProblem.HIDDEN, CHECK_EVERY),
    (SteamError("Steam GetWishlist failed (HTTP 503)", 503), WishlistProblem.STEAM, RETRY_AFTER),
    (RuntimeError("a bug"), WishlistProblem.STEAM, RETRY_AFTER),
])
def test_hidden_and_failed_change_no_games_and_the_next_check_has_its_moment(world, answer, problem, again):
    later = NAIVE + timedelta(hours=7)

    async def scenario():
        await world.save(ONE)
        world.clock.now += timedelta(hours=7)
        world.steam.answers[ONE] = answer
        await world.beat()
        state = world.state()
        assert (state.problem, state.next_check_at) == (problem, later + again)
        assert (state.count, state.read_at) == (2, NAIVE) and world.games() == {"10": True, "20": True}
        world.steam.answers[ONE] = wishes(10)
        await world.press()

    run(scenario())
    assert (world.state().problem, world.state().count) == (None, 1)


def test_the_job_checks_when_the_time_has_come_and_not_before(world):
    async def scenario():
        await world.beat()  # no profile
        await world.save(ONE)
        for minutes, asked in ((0, 1), (359, 1), (360, 2), (361, 2)):
            world.clock.now = T0 + timedelta(minutes=minutes)
            await world.beat()
            assert len(world.steam.asked) == asked, minutes

    run(scenario())
    assert (CHECK_EVERY, RETRY_AFTER) == (timedelta(hours=6), timedelta(minutes=30))


def test_a_check_missed_while_the_app_was_off_or_cut_by_its_stop_runs_at_the_next_beat(tmp_path):
    url = f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}"
    before = World(url)

    async def cut():
        before.steam.gate = asyncio.Event()
        await before.tracker.save_steam_profile(ONE)
        await asyncio.sleep(0.05)
        assert before.steam.asked == [ONE]

    run(cut())  # the loop ends and cancels the check
    after = World(url)
    assert after.state().read_at is None
    assert run(after.tracker.steam_wishlist()).running  # about to begin: the page waits for it
    run(after.beat())
    assert after.state().count == 2


def test_two_presses_the_job_and_a_save_of_the_same_profile_make_one_check(world):
    async def scenario():
        await world.save(ONE)
        world.steam.gate = asyncio.Event()
        world.clock.now += CHECK_EVERY
        await asyncio.gather(world.tracker.check_steam_wishlist(), world.tracker.check_steam_wishlist())
        await world.tracker.check_steam_wishlist_due()
        await world.tracker.save_steam_profile(ONE)
        assert (await world.tracker.steam_wishlist()).running
        world.steam.gate.set()
        await world.settle()
        assert not (await world.tracker.steam_wishlist()).running

    run(scenario())
    assert world.steam.asked == [ONE, ONE]


@pytest.mark.parametrize("answer", [wishes(10, 20), None, SteamError("down")])
def test_a_profile_changed_during_a_check_gets_nothing_of_it_and_its_own_check(world, answer):
    async def scenario():
        world.steam.answers[ONE] = answer
        world.steam.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        await asyncio.sleep(0.05)
        await world.tracker.save_steam_profile(TWO)
        world.steam.gate.set()
        await world.settle()

    run(scenario())
    assert world.steam.asked == [ONE, TWO]
    assert (world.state().profile, world.state().count, world.state().problem) == (TWO, 1, None)
    assert world.games() == {"30": True}


@pytest.mark.parametrize("answer", [wishes(10, 20), None, SteamError("down")])
def test_a_profile_cleared_during_a_check_stays_cleared(world, answer):
    async def scenario():
        world.steam.answers[ONE] = answer
        world.steam.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        await asyncio.sleep(0.05)
        await world.tracker.save_steam_profile("")
        world.steam.gate.set()
        await world.settle()

    run(scenario())
    assert world.state() is None and world.games() == {} and world.steam.asked == [ONE]


def test_nothing_is_added_queued_or_sent_and_the_log_does_not_name_the_profile(world, caplog):
    caplog.set_level(logging.INFO)

    async def scenario():
        await world.save("steamcommunity.com/id/primer")
        world.steam.answers[ONE] = SteamError("Steam GetWishlist failed (HTTP 503)", 503)
        await world.press()
        world.steam.answers[ONE] = None
        await world.press()
        await world.tracker.deliver_pending()

    run(scenario())
    with world.factory() as session:
        for table in (Title, Event, DeliveryItem):
            assert session.scalar(select(func.count()).select_from(table)) == 0
    assert world.sender.sent == []
    assert "steam wishlist: 2 games, 2 new, 0 gone" in caplog.text and "HTTP 503" in caplog.text
    assert ONE not in caplog.text and "primer" not in caplog.text


# --- the lines (table 6.2) ---

NOW = datetime(2026, 12, 24, 15, 0)
READ = datetime(2026, 12, 24, 14, 5)
HIDE, STEAM = WishlistProblem.HIDDEN, WishlistProblem.STEAM


@pytest.mark.parametrize("count, read_at, problem, running, line, short", [
    (None, None, None, True, READING, ""),
    (None, None, None, False, READING, ""),  # after a restart, before the job
    (None, None, STEAM, True, READING, ""),
    (147, READ, None, True, CHECKING, "вишлист: 147"),
    (0, READ, None, True, CHECKING, "вишлист пуст"),
    (147, READ, None, False, "Вишлист Steam: 147 игр, проверен сегодня в 14:05", "вишлист: 147"),
    (1, READ, None, False, "Вишлист Steam: 1 игра, проверен сегодня в 14:05", "вишлист: 1"),
    (22, READ - timedelta(days=1), None, False, "Вишлист Steam: 22 игры, проверен вчера в 14:05", "вишлист: 22"),
    (0, READ, None, False, "Вишлист Steam пуст, проверен сегодня в 14:05", "вишлист пуст"),
    (None, None, HIDE, False, HIDDEN, HIDDEN_SHORT),
    (147, READ, HIDE, False, HIDDEN, HIDDEN_SHORT),
    (147, READ, STEAM, False, FAILED, "вишлист: 147"),
    (None, None, STEAM, False, FAILED, ""),
])
def test_the_lines_of_a_profile(count, read_at, problem, running, line, short):
    block = wishlist_block(ONE, count, read_at, problem, running=running, now=NOW)

    assert (block.line, block.short, block.hint) == (line, short, EVERY)
    assert block.running is (line in (READING, CHECKING)) and block.trouble is (line == HIDDEN)
    assert block.followed and block.link == f"https://steamcommunity.com/profiles/{ONE}/"


def test_the_words_of_the_lines():
    assert NO_PROFILE == ("Вставьте ссылку на свой профиль, и трекер будет проверять ваш вишлист Steam. Вишлист должен быть "
                          "открыт: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»")
    assert HIDDEN == ("Steam не показывает вишлист. Откройте его: Steam → «Настройки приватности» → «Сведения об играх» → "
                      "«Открытые»")
    assert (READING, CHECKING, FAILED) == (
        "Читаю вишлист Steam…", "Проверяю вишлист Steam…", "Steam не ответил, попробую ещё раз через полчаса"
    )
    assert (EVERY, HIDDEN_SHORT) == ("Проверяю каждые 6 часов", "Steam не показывает вишлист")


def test_the_moment_is_on_the_owners_clock(world):
    run(world.save(ONE))

    assert run(world.tracker.steam_wishlist()).line == "Вишлист Steam: 2 игры, проверен сегодня в 14:05"
