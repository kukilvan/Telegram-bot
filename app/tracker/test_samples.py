"""«Тестовое событие»: samples of the messages the owner can ask for, and the check of the delivery rules.

A sample is delivered the way a real event would be, but only the sample itself is touched: what really waits in the
queue stays where it is. `TestSamples.delivery_check` is the one place of «Проверка правил доставки» (the moment, the
rules, the sample, the outcome): the bot and Settings both ask it and only word the answer themselves. A sample is stored
in both languages, as a real event is (`event_words`).
"""

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from enum import StrEnum
from typing import Any

from app.language import Language, Phrase, current, say
from app.tracker import (
    anime_samples, backup_events, failures, follow_ups, game_events, login_events, movie_events, price_events, russian_events,
    sequel_events, series_events, series_messages, wishlist_events,
)
from app.tracker.moment_words import format_weekday_date
from app.tracker.context import CoreContext, naive_utc
from app.tracker.delivery_service import DeliveryService
from app.tracker.errors import UnknownCheck, UnknownSample
from app.tracker.event_words import DetectedEvent, both, payload_of
from app.tracker.queue import EventQueue
from app.tracker.results import TestEventResult
from app.tracker.settings_store import SettingsStore


@dataclass(frozen=True)
class TestSample:
    """One entry of the "Тестовое событие" menu. Later tickets register their own samples."""

    __test__ = False  # not a pytest test class

    id: str
    label: Phrase | str  # in both languages: take it through `str()`
    build: Callable[[], dict[str, Any]]  # payload of the sample event in the language of now; must contain "text"
    # several events instead of one (event type and payload each); the summary folds them like real ones
    events: Callable[[], list[tuple[str, dict[str, Any]]]] | None = None


@dataclass(frozen=True)
class DeliveryCheck:
    """A moment of the week for «Тестовое событие»: the owner sees how the rules treat an event queued then."""

    id: str
    label: Phrase  # take it through `str()`
    weekday: int  # Monday is 0
    at: time

    def next_moment(self, now_local: datetime) -> datetime:
        """The next such moment on the owner's clock (naive), today's included when it is still ahead."""
        ahead = (self.weekday - now_local.weekday()) % 7
        moment = datetime.combine(now_local.date() + timedelta(days=ahead), self.at)
        return moment if moment > now_local else moment + timedelta(days=7)


DELIVERY_CHECKS: tuple[DeliveryCheck, ...] = (
    DeliveryCheck("work-morning", Phrase("Вс, 10:00 — рабочий день до сводки", "Sun, 10:00 — work day before the summary"), 6, time(10, 0)),
    DeliveryCheck("work-afternoon", Phrase("Вс, 16:00 — рабочий день после сводки", "Sun, 16:00 — work day after the summary"), 6, time(16, 0)),
    DeliveryCheck("friday", Phrase("Пт, 12:00 — выходной", "Fri, 12:00 — day off"), 4, time(12, 0)),
    DeliveryCheck("saturday", Phrase("Сб, 10:00 — выходной", "Sat, 10:00 — day off"), 5, time(10, 0)),
    DeliveryCheck(
        "night-before-day-off", Phrase("Чт, 22:00 — ночь перед выходным", "Thu, 22:00 — night before a day off"), 3, time(22, 0)
    ),
    DeliveryCheck(
        "night-before-workday", Phrase("Сб, 22:00 — ночь перед рабочим днём", "Sat, 22:00 — night before a work day"), 5,
        time(22, 0),
    ),
    DeliveryCheck(
        "quiet-ends", Phrase("Пт, 07:29 — за минуту до конца тихих часов", "Fri, 07:29 — a minute before the quiet hours end"),
        4, time(7, 29),
    ),
    DeliveryCheck("quiet-ended", Phrase("Пт, 07:30 — тихие часы кончились", "Fri, 07:30 — the quiet hours are over"), 4, time(7, 30)),
)


class CheckOutcome(StrEnum):
    """What the delivery rules did with the sample of a check."""

    AT_ONCE = "at_once"  # the messages came at once: the rules do not hold them at that moment
    HELD = "held"  # the rules held them and the summary was played out at the release moment
    NOT_DELIVERED = "not_delivered"  # the sender failed: the events stay queued


@dataclass(frozen=True)
class DeliveryCheckResult:
    """The answer of `delivery_check`. `moment` and `release` are written on the owner's clock («вс, 1 ноя в 10:00»);
    `release` is empty unless the outcome is `HELD`."""

    outcome: CheckOutcome
    moment: str
    release: str = ""


def delivery_check_by_id(check_id: str) -> DeliveryCheck | None:
    return next((c for c in DELIVERY_CHECKS if c.id == check_id), None)


def _ping_payload() -> dict[str, Any]:
    return {"text": say("если вы это видите, доставка работает.", "if you see this, the delivery works.")}


def _sample_episode_events() -> list[tuple[str, dict[str, Any]]]:
    """Two episodes of one season as real «вышла серия» events (type and payload): a summary folds them into one line."""
    return [(series_events.EPISODE_OUT, payload) for payload in series_messages.sample_episode_payloads()]


# (id, menu label, the events: type and payload each) of the samples made of events of the real types: they fold and have
# their buttons as the real ones do
_SAMPLE_EVENTS: tuple[tuple[str, Phrase, Callable[[], list[tuple[str, dict[str, Any]]]]], ...] = (
    (failures.SAMPLE_MANY_ID, failures.SAMPLE_MANY_LABEL, failures.sample_failure_events),
    (game_events.SAMPLE_TWO_PLATFORMS_ID, game_events.SAMPLE_TWO_PLATFORMS_LABEL, game_events.sample_two_platforms_events),
    (game_events.SAMPLE_META_ID, game_events.SAMPLE_META_LABEL, game_events.sample_meta_events),
    *price_events.TEST_SAMPLES,
    *russian_events.TEST_SAMPLES,
    (series_messages.SAMPLE_EPISODES_ID, series_messages.SAMPLE_EPISODES_LABEL, _sample_episode_events),
)


_RUSSIAN_SAMPLES = frozenset(sample_id for sample_id, _, _ in russian_events.TEST_SAMPLES)


def _sample_run(sample: TestSample, run_id: str) -> list[DetectedEvent]:
    """The events of one press in the language of now, each saying in front of its text that it is a test."""
    built = sample.events() if sample.events is not None else [("test", sample.build())]
    prefix = say(f"Тестовое событие «{sample.label}»: ", f"Test event “{sample.label}”: ")
    return [
        DetectedEvent.of_payload(
            event_type, f"test:{sample.id}:{run_id}:{number}", {**payload, "text": prefix + payload["text"], "prefix": prefix}
        )
        for number, (event_type, payload) in enumerate(built)
    ]


class TestSamples:
    __test__ = False

    def __init__(
        self, ctx: CoreContext, queue: EventQueue, deliveries: DeliveryService, settings: SettingsStore
    ) -> None:
        self.ctx = ctx
        self.queue = queue
        self.deliveries = deliveries
        self.settings = settings
        self._samples: dict[str, TestSample] = {}
        self._register_own_samples()

    def _register_own_samples(self) -> None:
        self.register(TestSample("ping", Phrase("Проверка связи", "Connection check"), _ping_payload))
        sample_texts = (
            movie_events.TEST_SAMPLES
            + sequel_events.TEST_SAMPLES
            + series_messages.TEST_SAMPLES
            + anime_samples.TEST_SAMPLES
            + game_events.TEST_SAMPLES
            + follow_ups.TEST_SAMPLES
            + failures.TEST_SAMPLES
            + backup_events.TEST_SAMPLES
            + login_events.TEST_SAMPLES
            + wishlist_events.TEST_SAMPLES
        )
        for sample_id, label, text in sample_texts:
            self.register(TestSample(sample_id, label, lambda text=text: {"text": str(text)}))
        for sample_id, label, events in _SAMPLE_EVENTS:
            self.register(TestSample(sample_id, label, lambda events=events: events()[0][1], events))

    def register(self, sample: TestSample) -> None:
        self._samples[sample.id] = sample

    def samples(self) -> list[TestSample]:
        """The samples of the menu; in English none about Russian in games (spec 7 of stage 8.2)."""
        if current() is Language.RU:
            return list(self._samples.values())
        return [sample for sample in self._samples.values() if sample.id not in _RUSSIAN_SAMPLES]

    async def send_test_event(self, sample_id: str, at: datetime | None = None) -> TestEventResult:
        """Create a fresh sample of the given id and deliver it.

        Without `at` it goes out at once, whatever the hour: this checks that the channel works. With `at` (an aware
        moment) the sample is queued as if that moment were now and judged by the delivery rules of the owner. When
        the rules make it wait, the moment it would be released is played out too, so the owner sees the summary.
        Only the sample itself is touched: what really waits in the queue stays where it is. An id the core does not
        know is an `UnknownSample`."""
        sample = self._samples.get(sample_id)
        if sample is None:
            raise UnknownSample(sample_id)
        run_id = uuid.uuid4().hex
        events = both(lambda: _sample_run(sample, run_id))
        event_ids = await asyncio.to_thread(self._record_sample_events, events, at)
        only = frozenset(event_ids)
        if at is None:
            await self.deliveries.deliver_pending(force=True, only=only)
            delivered = await self.deliveries.all_delivered(only)
            return TestEventResult(delivered=delivered, delivered_at_once=delivered)

        await self.deliveries.deliver_pending(now=at, only=only)
        if await self.deliveries.all_delivered(only):
            return TestEventResult(delivered=True, delivered_at_once=True)
        rules = await self.settings.delivery_rules()
        release, waited = rules.release(naive_utc(at))
        if not waited:  # the rules let it go at once, so the sender failed
            return TestEventResult(delivered=False)
        released_at = release.replace(tzinfo=timezone.utc)
        await self.deliveries.deliver_pending(now=released_at, only=only)
        return TestEventResult(delivered=await self.deliveries.all_delivered(only), held_until=released_at)

    def _record_sample_events(self, events: list[DetectedEvent], at: datetime | None) -> list[int]:
        return [self.queue.record(event.type, payload_of(event), event.dedup_key, at=at) for event in events]

    async def delivery_check_moment(self, check: DeliveryCheck) -> datetime:
        """The next moment of the delivery check on the owner's clock, as an aware moment."""
        rules = await self.settings.delivery_rules()
        local = check.next_moment(rules.local(self.ctx.now()))
        return rules.utc(local).replace(tzinfo=timezone.utc)

    async def delivery_check(self, check_id: str) -> DeliveryCheckResult:
        """«Проверка правил доставки»: sends the sample «Сериал: две серии подряд» as if the moment of the check were now
        and says what the delivery rules did with it. An unknown `check_id` is an `UnknownCheck`."""
        check = delivery_check_by_id(check_id)
        if check is None:
            raise UnknownCheck(check_id)
        moment = await self.delivery_check_moment(check)
        tz = (await self.settings.delivery_rules()).tz

        def when(value: datetime) -> str:
            local = value.astimezone(tz)
            day = format_weekday_date(local.date())
            return say(f"{day} в {local:%H:%M}", f"{day} at {local:%H:%M}")

        result = await self.send_test_event(series_messages.SAMPLE_EPISODES_ID, at=moment)
        if result.delivered_at_once:
            return DeliveryCheckResult(CheckOutcome.AT_ONCE, when(moment))
        if result.delivered and result.held_until is not None:
            return DeliveryCheckResult(CheckOutcome.HELD, when(moment), when(result.held_until))
        return DeliveryCheckResult(CheckOutcome.NOT_DELIVERED, when(moment))
