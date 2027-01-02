"""Delivery rules: when a queued event may reach the owner, and how a summary reads.

Pure functions, no database and no network. Moments are naive UTC, like everywhere in the tracker; the rules
turn them into the owner's wall clock (`DeliveryRules.tz`) to decide.

An event is judged by the moment it was queued:
  - in the quiet hours (21:00–07:30 by default) it waits for their end;
  - on a working day (by default those of the country of the launch file's zone, `home_country`) before the summary hour (15:00) it waits for that hour;
  - otherwise it goes out at once.
What waited goes out as one message: after the quiet hours of a day off, the message of that morning; on a working
day, the summary of 15:00 (a night's events join it). At any moment inside the quiet hours or on a working morning
nothing goes out, a retry of a failed send included. An event that should have gone at once, but whose send failed
and which outlived the quiet hours or a working morning, joins that summary too; a retry inside the same open
stretch of time goes out alone.

Which events are said together, as one line or one message, is `folding`. An event whose `expires_at` has come (a
discount that is over) goes out no more (`expired`).

A login report (`login_events.TYPES`) is outside all of this: it goes out as a message of its own at the first pass
after it is queued, in the quiet hours and on a working morning too, never joins a summary and never expires (KI-73).

A game added from the Steam wishlist (`wishlist_events.ADDED`) keeps the hours above but never joins a summary either: it
goes out as a message of its own, on a working day right before the summary.
"""

import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone, tzinfo
from typing import Any

from app.language import say
from app.tracker import folding
from app.tracker.folding import MESSAGE_LIMIT, Pending, Unit, is_report, stands_apart
from app.tracker.moment_words import format_weekday_date, local_moment
from app.tracker.sources.dates import parse_moment

logger = logging.getLogger(__name__)

DEFAULT_WORKDAYS = frozenset({0, 1, 2, 3, 4})  # Monday to Friday; Monday is 0, as in `date.weekday()`. An instance takes its own by its zone (`home_country`)
DEFAULT_SUMMARY_AT = time(15, 0)
DEFAULT_QUIET_FROM = time(21, 0)
DEFAULT_QUIET_UNTIL = time(7, 30)

_CLOCK = re.compile(r"[0-9]{1,2}:[0-9]{2}")  # «7:30» or «07:30», ASCII digits only
SUMMARY_ICON = "📋"

# what a summary says together (`folding`), under the name of the rules too
fold = folding.fold
episode_ranges = folding.episode_ranges


@dataclass(frozen=True)
class NowWords:
    """What the rules would do with an event at a minute, in words: the top card of Settings (spec 9.2c · 8, 2.1)."""

    moment: str  # «вс, 13 дек, 12:40», in the owner's time
    sentence: str  # «Рабочий день: новое придёт сводкой в 15:00»


@dataclass(frozen=True)
class DeliveryRules:
    tz: tzinfo = timezone.utc
    workdays: frozenset[int] = DEFAULT_WORKDAYS
    summary_at: time = DEFAULT_SUMMARY_AT
    quiet_from: time = DEFAULT_QUIET_FROM
    quiet_until: time = DEFAULT_QUIET_UNTIL

    # --- the clock of the owner ---

    def local(self, moment: datetime) -> datetime:
        """A naive UTC moment on the owner's wall clock (naive)."""
        return local_moment(moment, self.tz)

    def utc(self, local: datetime) -> datetime:
        """The owner's wall clock (naive) back to a naive UTC moment."""
        return local.replace(tzinfo=self.tz).astimezone(timezone.utc).replace(tzinfo=None)

    def is_quiet(self, local: datetime) -> bool:
        at = local.time()
        if self.quiet_from == self.quiet_until:
            return False  # no quiet hours
        if self.quiet_from < self.quiet_until:
            return self.quiet_from <= at < self.quiet_until
        return at >= self.quiet_from or at < self.quiet_until  # they cross midnight

    def check(self) -> None:
        """The rules can send a summary: its hour is not inside the quiet hours (with no quiet hours there is nothing
        to check). A ValueError says which hours clash."""
        if self.is_quiet(datetime.combine(datetime.min, self.summary_at)):
            at, quiet = format_time(self.summary_at), f"{format_time(self.quiet_from)}–{format_time(self.quiet_until)}"
            raise ValueError(
                say(f"час сводки {at} попадает в тихие часы {quiet}", f"the summary time {at} is inside the quiet hours {quiet}")
            )

    def now_words(self, moment: datetime) -> NowWords:
        """«чт, 29 окт, 22:10» and «Тихие часы: новое придёт сводкой завтра в 07:30»: what the rules would do with an
        event that appears at this naive UTC moment, in the owner's time. The state is judged in the order of `release`."""
        local = self.local(moment)
        if self.is_quiet(local):
            state = say("Тихие часы", "Quiet hours")
        elif self.is_workday(local):
            state = say("Рабочий день", "Work day")
        else:
            state = say("Выходной", "Day off")
        release, waited = self.release(moment)
        if not waited:
            when = say("сразу", "at once")
        else:
            out = self.local(release)
            days = (out.date() - local.date()).days
            at = format_time(out.time())
            if days <= 0:
                when = say(f"сводкой в {at}", f"in a summary at {at}")
            elif days == 1:
                when = say(f"сводкой завтра в {at}", f"in a summary tomorrow at {at}")
            else:
                day = format_weekday_date(out.date())
                when = say(f"сводкой в {day} в {at}", f"in a summary on {day} at {at}")
        sentence = say(f"{state}: новое придёт {when}", f"{state}: new events come {when}")
        return NowWords(f"{format_weekday_date(local.date())}, {format_time(local.time())}", sentence)

    def is_workday(self, local: datetime) -> bool:
        return local.weekday() in self.workdays

    def holds(self, moment: datetime) -> bool:
        """At this moment the bot is silent: events wait."""
        local = self.local(moment)
        return self.is_quiet(local) or (self.is_workday(local) and local.time() < self.summary_at)

    def _quiet_end(self, local: datetime) -> datetime:
        end = datetime.combine(local.date(), self.quiet_until)
        return end if end > local else end + timedelta(days=1)

    def release(self, queued_at: datetime) -> tuple[datetime, bool]:
        """When an event queued at this moment may go out, and whether it goes in a summary (it had to wait)."""
        local = self.local(queued_at)
        waited = False
        for _ in range(4):  # a quiet end that lands before the summary hour needs a second step; sane settings need two
            if self.is_quiet(local):
                local, waited = self._quiet_end(local), True
            elif self.is_workday(local) and local.time() < self.summary_at:
                local, waited = datetime.combine(local.date(), self.summary_at), True
            else:
                break
        else:
            if self.holds(self.utc(local)):  # rules stored before `check` existed: the summary hour is in the quiet hours
                logger.warning(
                    "delivery rules never open: summary hour %s, quiet hours %s–%s; the event waits at %s",
                    format_time(self.summary_at), format_time(self.quiet_from), format_time(self.quiet_until), local,
                )
        return (self.utc(local), True) if waited else (queued_at, False)

    def next_silence(self, moment: datetime) -> datetime | None:
        """The nearest start of silence strictly after this moment (naive UTC), or None when the bot is never silent.
        Silence starts with the quiet hours or at the midnight of a working day (until the summary hour it is silent),
        whichever comes first."""
        local = self.local(moment)
        starts: list[datetime] = []
        if self.quiet_from != self.quiet_until:
            start = datetime.combine(local.date(), self.quiet_from)
            starts.append(start if start > local else start + timedelta(days=1))
        if self.summary_at > time(0, 0):  # a summary hour at midnight leaves no working morning to be silent in
            for ahead in range(1, 8):
                midnight = datetime.combine(local.date() + timedelta(days=ahead), time(0, 0))
                if self.is_workday(midnight):
                    starts.append(midnight)
                    break
        return self.utc(min(starts)) if starts else None

    def due(self, queue: Sequence["Pending"], now: datetime) -> tuple[list["Pending"], list["Pending"]]:
        """(events to send one by one, events to send in one summary) among the queued ones at `now`.

        A login report is always in the first list, whatever the rules say (KI-73). Any other event that stands apart
        (`stands_apart`) goes there too once the rules let it out. The rest go in the summary when they had to wait by
        the rules, or when silence began after they were allowed to go and before now (their send failed and they
        outlived the quiet hours or a working morning). A plain retry inside the same open stretch of time is a message
        of its own."""
        single = [pending for pending in queue if is_report(pending)]
        if self.holds(now):
            return single, []
        summary: list[Pending] = []
        for pending in queue:
            if is_report(pending):
                continue
            release, waited = self.release(pending.queued_at)
            if release > now:
                continue
            if stands_apart(pending):
                single.append(pending)
                continue
            if not waited:
                silence = self.next_silence(release)
                waited = silence is not None and silence <= now  # it sat through silence: it joins the summary
            (summary if waited else single).append(pending)
        return single, summary


def format_event(event_type: str, payload: Mapping[str, Any]) -> str:
    """Text of the message the owner receives for an event of this type with this payload."""
    if event_type == "test":
        return f"🧪 {payload['text']}"
    return payload.get("text", event_type)


def expired(pending: Pending, now: datetime) -> bool:
    """The message is old: the moment it is about has come (a discount is over, spec 5.6 of part 6.2). Only the events
    of Steam have `expires_at`; it is ours, so it is read strictly."""
    expires_at = pending.data.get("expires_at")
    return expires_at is not None and parse_moment(expires_at) <= now


def one_line(text: str) -> str:
    return " · ".join(part for part in text.split("\n") if part)


def summary_messages(units: Sequence[Unit], moment: datetime, rules: DeliveryRules) -> list[tuple[str, list[Unit]]]:
    """The summary as one message, or several when it would not fit into Telegram. Each message comes with the
    units it holds, so only those are marked as delivered when it goes out."""
    header = f"{SUMMARY_ICON} {say('Сводка', 'Summary')} · {format_weekday_date(rules.local(moment).date())}"
    messages: list[tuple[str, list[Unit]]] = []
    lines: list[str] = []
    held: list[Unit] = []
    size = len(header)
    for unit in units:
        line = one_line(unit.text)
        if held and size + len(line) + 1 > MESSAGE_LIMIT:
            messages.append(("\n".join([header, *lines]), held))
            lines, held, size = [], [], len(header)
        lines.append(line)
        held.append(unit)
        size += len(line) + 1
    if held:
        messages.append(("\n".join([header, *lines]), held))
    return messages


def parse_time(value: str | time) -> time:
    """«15:00» or «7:30» (or a `time`) to a `time`; anything else is a ValueError: «16:5», «+16:05» and digits of other
    scripts («١٦:٠٥») are not times."""
    if isinstance(value, time):
        return value.replace(second=0, microsecond=0)
    if not isinstance(value, str) or not _CLOCK.fullmatch(value.strip()):
        raise ValueError(f"time must look like 15:00, got {value!r}")
    hours, minutes = value.strip().split(":")
    try:
        return time(int(hours), int(minutes))
    except ValueError as exc:  # «24:00», «15:60»
        raise ValueError(f"time must look like 15:00, got {value!r}") from exc


def format_time(value: time) -> str:
    return f"{value:%H:%M}"
