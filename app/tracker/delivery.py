"""Delivery rules: when a queued event may reach the owner, and how a summary reads.

Pure functions, no database and no network. Moments are naive UTC, like everywhere in the tracker; the rules
turn them into the owner's wall clock (`DeliveryRules.tz`) to decide.

An event is judged by the moment it was queued:
  - in the quiet hours (21:00–07:30 by default) it waits for their end;
  - on a working day (Sunday to Thursday by default) before the summary hour (15:00) it waits for that hour;
  - otherwise it goes out at once.
What waited goes out as one message: after the quiet hours of a day off, the message of that morning; on a working
day, the summary of 15:00 (a night's events join it). At any moment inside the quiet hours or on a working morning
nothing goes out, a retry of a failed send included. An event that should have gone at once, but whose send failed
and which outlived the quiet hours or a working morning, joins that summary too; a retry inside the same open
stretch of time goes out alone.

Several episodes of one season of one title are folded into a single line («вышли серии 5–6») — in a summary only.
Failures of several titles of one source for one reason in one pass are folded into one message, and events of one
game of one type on several platforms into one line («вышла на ПК и PS5»), in a summary and in a message of their own
alike. Two discounts in Steam or more that go out at once in messages of their own become one message, a line a game
(«🎮 Скидки в Steam:»); in a summary each keeps its line. An event whose `expires_at` has come (a discount that is over)
goes out no more (`expired`).

A login report (`login_events.TYPES`) is outside all of this: it goes out as a message of its own at the first pass
after it is queued, in the quiet hours and on a working morning too, never joins a summary and never expires (KI-73).

A game added from the Steam wishlist (`wishlist_events.ADDED`) keeps the hours above but never joins a summary either: it
goes out as a message of its own, on a working day right before the summary. Those waiting together make one message, at
most `wishlist_events.MAX_NAMES` games, the rest in the next ones.
"""

import logging
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone, tzinfo
from typing import Any

from app.tracker import failures, game_events, login_events, price_events, wishlist_events
from app.tracker.moment_words import format_weekday_date, local_moment
from app.tracker.sources.dates import parse_moment
from app.tracker.series_events import EPISODE_OUT

logger = logging.getLogger(__name__)

DEFAULT_WORKDAYS = frozenset({6, 0, 1, 2, 3})  # Sunday to Thursday; Monday is 0, as in `date.weekday()`
DEFAULT_SUMMARY_AT = time(15, 0)
DEFAULT_QUIET_FROM = time(21, 0)
DEFAULT_QUIET_UNTIL = time(7, 30)

_CLOCK = re.compile(r"[0-9]{1,2}:[0-9]{2}")  # «7:30» or «07:30», ASCII digits only
SUMMARY_ICON = "📋"
MESSAGE_LIMIT = 3500  # Telegram refuses more than 4096 characters; a longer summary goes in several messages
_EPISODE_MARK = " — вышла серия "  # where a series message names the title: «📺 Укрытие — вышла серия 5 из 10»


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
            raise ValueError(
                f"час сводки {format_time(self.summary_at)} попадает в тихие часы "
                f"{format_time(self.quiet_from)}–{format_time(self.quiet_until)}"
            )

    def now_words(self, moment: datetime) -> NowWords:
        """«чт, 29 окт, 22:10» and «Тихие часы: новое придёт сводкой завтра в 07:30»: what the rules would do with an
        event that appears at this naive UTC moment, in the owner's time. The state is judged in the order of `release`."""
        local = self.local(moment)
        if self.is_quiet(local):
            state = "Тихие часы"
        elif self.is_workday(local):
            state = "Рабочий день"
        else:
            state = "Выходной"
        release, waited = self.release(moment)
        if not waited:
            when = "сразу"
        else:
            out = self.local(release)
            days = (out.date() - local.date()).days
            at = format_time(out.time())
            if days <= 0:
                when = f"сводкой в {at}"
            elif days == 1:
                when = f"сводкой завтра в {at}"
            else:
                when = f"сводкой в {format_weekday_date(out.date())} в {at}"
        return NowWords(f"{format_weekday_date(local.date())}, {format_time(local.time())}", f"{state}: новое придёт {when}")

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


@dataclass(frozen=True)
class Pending:
    """An event waiting in the delivery queue, with its text as the owner would read it."""

    item_id: int
    event_id: int
    type: str
    title_id: int | None
    text: str
    data: dict[str, Any]
    queued_at: datetime


@dataclass(frozen=True)
class Unit:
    """One thing to say: a single event or several folded into one. It settles all its members together."""

    members: tuple[Pending, ...]
    text: str
    # the event whose buttons the unit shows: the single one; of a folded game, its first (all are of one title, the
    # buttons are its card); folded failures and episodes have none
    lead: Pending | None = None
    discounts: bool = False  # folded discounts in Steam: a link to Steam a game instead of the buttons of a lead
    new_games: bool = False  # folded games of the Steam wishlist: a row of buttons a game

    @property
    def single(self) -> Pending | None:
        return self.members[0] if len(self.members) == 1 else None


def is_report(pending: Pending) -> bool:
    """The queued event is a login report: it is outside the delivery rules (KI-73)."""
    return pending.type in login_events.TYPES


def stands_apart(pending: Pending) -> bool:
    """A message of its own, never a line of a summary: a login report and a game added from the Steam wishlist. Only
    the report ignores the hours too (`is_report`)."""
    return is_report(pending) or pending.type == wishlist_events.ADDED


def _episode_key(pending: Pending) -> tuple[Any, ...] | None:
    season, episode = pending.data.get("season"), pending.data.get("episode")
    if pending.type != EPISODE_OUT or season is None or episode is None or _EPISODE_MARK not in pending.text:
        return None
    return pending.title_id, pending.text.split(_EPISODE_MARK, 1)[0], season, pending.data.get("part")


def episode_ranges(numbers: Iterable[int]) -> str:
    """«5–6», «3, 5–6, 9»: runs of consecutive episodes become ranges."""
    runs: list[list[int]] = []
    for number in sorted(set(numbers)):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return ", ".join(str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs)


def _failure_key(pending: Pending) -> tuple[Any, ...] | None:
    if pending.type != failures.SOURCE_FAILED:
        return None
    key = failures.foldable(pending.data)
    return ("failure", *key) if key is not None else None


def fold(queue: Sequence[Pending], *, episodes: bool, discounts: bool = False) -> list[Unit]:
    """Units in queue order. Two or more failures with the same source, reason and pass become one unit with a common
    text and no buttons; two or more events of one game with the same type and dates, one unit with the list of their
    platforms and the buttons of the first; with `episodes`, episodes of one season of one title (two or more) become one
    unit too; with `discounts`, all the discounts in Steam (two or more) become one, or several when the text would not
    fit into Telegram; the games added from the Steam wishlist (two or more) always become one, by
    `wishlist_events.MAX_NAMES`. A folded unit stands at the place of its first member. The folded episodes keep the second line
    of the latest one."""
    def key_of(pending: Pending) -> tuple[Any, ...] | None:
        if (key := _failure_key(pending)) is not None:
            return key
        if pending.type == wishlist_events.ADDED:
            return ("wishlist",)
        if discounts and price_events.foldable(pending.type, pending.data):
            return ("discounts",)
        if (key := game_events.fold_key(pending.type, pending.title_id, pending.data)) is not None:
            return ("platforms", *key)
        if episodes and (key := _episode_key(pending)) is not None:
            return ("episodes", *key)
        return None

    groups: dict[tuple[Any, ...], list[Pending]] = {}
    for pending in queue:
        key = key_of(pending)
        if key is not None:
            groups.setdefault(key, []).append(pending)
    folded = {
        key: members
        for key, members in groups.items()
        if len(members) > 1 and (key[0] != "episodes" or len({m.data["episode"] for m in members}) > 1)
    }

    units: list[Unit] = []
    done: set[tuple[Any, ...]] = set()
    for pending in queue:
        key = key_of(pending)
        members = folded.get(key) if key is not None else None
        if members is None:
            units.append(Unit((pending,), pending.text, pending))
        elif key not in done:
            done.add(key)
            if key[0] == "failure":
                units.append(Unit(tuple(members), _failures_text(key, members)))
            elif key[0] == "platforms":
                units.append(Unit(tuple(members), game_events.folded_text(key[1], [m.data for m in members]), members[0]))
            elif key[0] == "wishlist":
                units.extend(_new_games_units(members))
            elif key[0] == "discounts":
                for text, held in price_events.folded_messages([m.data for m in members], MESSAGE_LIMIT):
                    units.append(Unit(tuple(members[i] for i in held), text, discounts=True))
            else:
                units.append(Unit(tuple(members), _episodes_text(key, members)))
    return units


def _new_games_units(members: Sequence[Pending]) -> Iterable[Unit]:
    """One unit for every `wishlist_events.MAX_NAMES` games; a game left alone reads as it was queued."""
    for start in range(0, len(members), wishlist_events.MAX_NAMES):
        pack = tuple(members[start:start + wishlist_events.MAX_NAMES])
        if len(pack) == 1:
            yield Unit(pack, pack[0].text, pack[0])
        else:
            text = wishlist_events.added_many_text([m.data["name"] for m in pack])
            yield Unit(pack, text, new_games=True)


def _failures_text(key: tuple[Any, ...], members: Sequence[Pending]) -> str:
    _, source, reason, _ = key
    prefix = members[0].data.get("prefix", "")  # a test sample says so in front of its text
    return prefix + failures.message_many(source, reason, [m.data["title_name"] for m in members])


def _episodes_text(key: tuple[Any, ...], members: Sequence[Pending]) -> str:
    latest = max(members, key=lambda m: m.data["episode"])
    head = f"{key[2]} — вышли серии {episode_ranges(m.data['episode'] for m in members)}"
    tail = latest.text.split("\n", 1)[1] if "\n" in latest.text else ""
    return f"{head}\n{tail}" if tail else head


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
    header = f"{SUMMARY_ICON} Сводка · {format_weekday_date(rules.local(moment).date())}"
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
