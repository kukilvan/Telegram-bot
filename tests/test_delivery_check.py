"""«Проверка правил доставки» (ticket 02 of stage 7.2): `Tracker.delivery_check` (every outcome of the eight moments) and the
bot's check, which says what the core said. The forms of Settings are gone (spec 9.2c · 8, section 6). On the real core; the
clock stands on Sunday 1 Nov 2026 10:00 in Asia/Jerusalem (a working morning, UTC+2)."""

import asyncio
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from app.bot.access import AccessMiddleware
from app.bot.tracker_handlers import TelegramSender, register_tracker_handlers
from app.tracker.core import CheckOutcome, Tracker, UnknownCheck
from app.tracker.db import create_session_factory
from app.tracker.test_samples import DELIVERY_CHECKS

OWNER = 42
JERUSALEM = ZoneInfo("Asia/Jerusalem")
HELD = {"work-morning", "night-before-day-off", "night-before-workday", "quiet-ends"}  # the rules hold these; the rest go at once


class Sender:
    def __init__(self):
        self.messages = []
        self.failing = False

    async def send(self, message, actions=()):
        if self.failing:
            raise ConnectionError("telegram is down")
        self.messages.append(message)


def run(coro):
    return asyncio.run(coro)


def make_tracker(sender):
    clock = lambda: datetime(2026, 11, 1, 10, 0, tzinfo=JERUSALEM).astimezone(timezone.utc)  # noqa: E731
    tracker = Tracker(create_session_factory("sqlite://"), clock=clock, sender=sender, sources={})
    run(
        tracker.set_delivery_rules(
            tz_name="Asia/Jerusalem", workdays=[6, 0, 1, 2, 3], summary_at="15:00", quiet_from="21:00", quiet_until="07:30"
        )
    )
    return tracker


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
def tracker(sender):
    return make_tracker(sender)


# --- Tracker.delivery_check -----------------------------------------------------------------------


@pytest.mark.parametrize("check", DELIVERY_CHECKS, ids=lambda c: c.id)
def test_every_moment_ends_as_the_rules_say(tracker, sender, check):
    result = run(tracker.delivery_check(check.id))

    assert result.outcome is (CheckOutcome.HELD if check.id in HELD else CheckOutcome.AT_ONCE)
    assert result.moment
    assert bool(result.release) is (check.id in HELD)
    assert sender.messages  # the sample reached the owner either way


def test_the_moment_and_the_release_are_written_on_the_owners_clock(tracker):
    held = run(tracker.delivery_check("work-morning"))

    assert held.moment == "вс, 8 ноя в 10:00" and held.release == "вс, 8 ноя в 15:00"


def test_a_failing_sender_is_not_delivered_and_not_held(tracker, sender):
    sender.failing = True

    result = run(tracker.delivery_check("friday"))

    assert result.outcome is CheckOutcome.NOT_DELIVERED and result.release == ""


def test_an_unknown_moment_is_an_unknown_check(tracker):
    with pytest.raises(UnknownCheck):
        run(tracker.delivery_check("gone"))


def test_the_core_hands_out_the_eight_moments():
    from app.tracker import core

    assert core.DELIVERY_CHECKS is DELIVERY_CHECKS and len(DELIVERY_CHECKS) == 8


# --- the check of the bot --------------------------------------------------------------------------


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append(text)


def bot_says(check_id, monkeypatch):
    """What the bot's check answers for this moment, on a core of its own (the delivered messages included)."""
    said, bot = [], FakeBot()
    tracker = make_tracker(TelegramSender(bot, OWNER))

    async def message_answer(self, text=None, **kwargs):
        said.append(text)

    async def callback_answer(self, text=None, **kwargs):
        pass

    monkeypatch.setattr(Message, "answer", message_answer)
    monkeypatch.setattr(CallbackQuery, "answer", callback_answer)
    dp = Dispatcher()
    dp.update.outer_middleware(AccessMiddleware([OWNER]))
    register_tracker_handlers(dp, tracker, [OWNER])
    user = User(id=OWNER, is_bot=False, first_name="x")
    message = Message(message_id=1, date=1, chat=Chat(id=OWNER, type="private"), from_user=user, text="m")
    callback = CallbackQuery(id="1", from_user=user, chat_instance="c", data=f"twin:{check_id}", message=message)
    asyncio.run(dp.feed_update(Bot(token="123456:TEST"), Update(update_id=2, callback_query=callback)))
    return said[-1], bot.sent


@pytest.mark.parametrize("check", DELIVERY_CHECKS, ids=lambda c: c.id)
def test_the_bot_says_the_outcome_of_the_core(check, monkeypatch):
    core = run(make_tracker(Sender()).delivery_check(check.id))
    text, sent = bot_says(check.id, monkeypatch)

    assert f"Как будто сейчас {core.moment}:" in text
    if core.outcome is CheckOutcome.HELD:
        assert "ничего не пришло" in text and core.release in text
    else:
        assert "сообщения пришли сразу" in text
    assert any(m.startswith("📋") for m in sent) is (core.outcome is CheckOutcome.HELD)
