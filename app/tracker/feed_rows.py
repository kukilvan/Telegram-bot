"""The rows of the feed (`Tracker.feed()`): what comes out in the next days, what comes later, and what happened in the
last week. Pure functions, no database: `feed` reads what they need and hands it over.

What comes out is cut into pieces, one per thing on a day («Сезон 2, серии 5–8», «Премьера в кино»); the pieces of one
title on one day make its row, joined by «; ». The day and the hour of an episode follow the one rule of `cards`
(`episode_when`): the hour only for an exact moment of a kind with local times (anime), and the day of a day-only
moment is the source's date as it is.
Which pieces a title has is decided by the poller of its kind (`pollers/`); a game's are cut in `game_rows`. An
approximate date («4 квартал 2026») stands on the last day of its period and only ever in «Позже», whose rows are grouped
by what is known: a month, a quarter or a year (`later_groups`).

What happened is the log of events with the texts of the bot's messages; episodes of one season found on one day are
folded into one line by the rule of the summary (`delivery.fold`). A row shows one event line: the first line of the
message without the kind's icon and the title's name (`event_line`). What came out before the baseline of a title is not
in the log: its rows come from the schedule (`feed_released`) and follow the rows of the events in their day. Which
buttons a row of an event has is decided here, so the page compares neither kinds nor statuses.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

from app.language import say
from app.tracker import delivery
from app.tracker.actions import FOLLOW, WATCHED, event_actions
from app.tracker.season_words import season_label
from app.tracker.kinds import KINDS
from app.tracker.moment_words import episode_when, month_name
from app.tracker.models import TitleKind, TitleStatus
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Episode, Part, Season
from app.tracker.text import key as text_key

UPCOMING_DAYS = 14  # «Скоро»: today and the 13 days after it
RECENT_DAYS = 7  # «Недавно»: today and the 6 days before it

THEATRICAL = "Премьера в кино"
DIGITAL = "Цифровой релиз"
BOTH = "Премьера в кино и цифровой релиз"


@dataclass(frozen=True)
class FeedTitle:
    """The title a row is about: what the row shows of it and where it leads."""

    id: int
    kind: TitleKind
    name: str
    poster_path: str | None = None


@dataclass(frozen=True)
class UpcomingRow:
    """One title on one day: everything it has then, «Сезон 2, серия 8; Сезон 3 — премьера»."""

    title: FeedTitle
    day: date
    text: str
    at: time | None = None  # on the owner's clock, where the source gives the moment (anime); None: the day only
    rough: ReleaseDate | None = None  # an approximate date (`day` is the end of its period); None: the day is exact


@dataclass(frozen=True)
class LaterGroup:
    """The rows of «Позже» under one date line: of a month («Январь» «2027»), a quarter or a year («2027 год»)."""

    label: str
    year: str  # empty for a year
    rows: tuple[UpcomingRow, ...]


@dataclass(frozen=True)
class Followable:
    """What a «Следить» adds: a title by its kind and its id in the source (a sequel of a film, an expansion or a game)."""

    kind: TitleKind
    external_id: str


@dataclass(frozen=True)
class FollowOffer:
    """«Следить» under an announcement: what it adds, and the title when the list has it already («В списке»)."""

    target: Followable
    title_id: int | None


@dataclass(frozen=True)
class RecentRow:
    """One event of the log (or several episodes folded into one), with the text of the bot's message; or a row from
    the schedule (`feed_released`): what came out before the baseline of the title, with no hour and no buttons."""

    title: FeedTitle
    event: str  # the line under the name: what happened, without the title's name (`event_line`)
    # when it was found, on the owner's clock (naive); a folded row: the latest of its events; None: a row from the schedule
    at: datetime | None
    watched: bool = False  # «Посмотрел»: an event of a movie that is still «Хочу» and out
    follow: FollowOffer | None = None


@dataclass(frozen=True)
class FeedDay[Row]:
    """The rows of one day: `UpcomingRow` in «Скоро», `RecentRow` in «Недавно»."""

    day: date
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Feed:
    upcoming: tuple[FeedDay[UpcomingRow], ...]  # «Скоро»: from today on, only the days that have something
    later: tuple[LaterGroup, ...]  # «Позже»: the nearest date of each title that has nothing in «Скоро», by periods
    recent: tuple[FeedDay[RecentRow], ...]  # «Недавно»: from today back, only the days that have something
    has_titles: bool  # the list holds at least one title
    today: date  # the date on the owner's clock the days are counted from («Сегодня», «Завтра», «Вчера»)


@dataclass(frozen=True)
class Piece:
    """One thing that comes out on a day; the pieces of a title on a day make its row."""

    title: FeedTitle
    day: date
    at: time | None
    order: tuple[int, ...]  # where it stands in its row
    text: str
    rough: ReleaseDate | None = None  # an approximate date: `day` ends its period, the piece never goes to «Скоро»


@dataclass(frozen=True)
class FeedBasis:
    """What every kind cuts its pieces by, read once for the whole feed: the owner's time zone, the break that splits a
    season into parts and the date on the owner's clock."""

    tz: tzinfo
    gap: timedelta
    today: date


@dataclass(frozen=True)
class FeedEvent:
    """An event of the log as the feed reads it: with its title and the title's status now."""

    id: int
    type: str
    title: FeedTitle
    status: TitleStatus
    text: str
    data: Mapping[str, Any]
    at: datetime  # found, on the owner's clock (naive)
    released: bool = False  # the title is out now, whatever the event says («Вышло»)


# --- what comes out ---------------------------------------------------------------------------------


def day_of(episode: Episode, tz: tzinfo | None) -> tuple[date, time | None]:
    """The day of a dated episode and its hour, by where its moment comes from (`moment_words.episode_when`): an exact moment
    at 00:00 UTC has its hour too (KI-28), a moment found by a check has none (KI-32). `tz`: None for a kind whose source
    gives the day."""
    return episode_when(episode, tz)


def _numbers(numbers: Sequence[int]) -> str:
    return f"серии {delivery.episode_ranges(numbers)}" if len(numbers) > 1 else f"серия {numbers[0]}"


def part_text(season: int, part: Part, first_of_season: int, numbers: list[int]) -> str:
    """«Сезон 2, серия 5», «Сезон 3 — премьера, серии 1–8», «Сезон 3, часть 2 — премьера»."""
    if numbers[0] == first_of_season:
        premiere = f"{season_label(season)} — премьера"
    elif part.split and part.number > 1 and numbers[0] == min(part.numbers):
        premiere = f"{season_label(season, part.number)} — премьера"
    else:
        return f"{season_label(season)}, {_numbers(numbers)}"
    return premiere if len(numbers) == 1 else f"{premiere}, {_numbers(numbers)}"


def season_pieces(
    title: FeedTitle, seasons: Iterable[Season], gap: timedelta, tz: tzinfo | None, today: date
) -> list[Piece]:
    """The dated episodes of a series or an anime from today on: one piece per part of a season and day. The parts are
    the card's: given entries of an anime, cuts by the owner's break for a series. The approximate premiere of an anime
    part stands on the last day of its period with that period (January 2027), while that day is today or later."""
    pieces = []
    for season in seasons:
        if not season.episodes:
            continue
        first = min(e.number for e in season.episodes)
        for part in season.parts(gap):
            days: dict[date, list[tuple[int, time | None]]] = {}
            for episode in part.episodes:
                if episode.rough is not None and episode.rough.end >= today:  # an approximate premiere: «Позже» only
                    text = part_text(season.number, part, first, [episode.number])
                    order = (season.number, episode.number)
                    pieces.append(Piece(title, episode.rough.end, None, order, text, episode.rough))
                if episode.air_at is None:
                    continue
                day, at = day_of(episode, tz)
                if day >= today:
                    days.setdefault(day, []).append((episode.number, at))
            for day, episodes in days.items():
                numbers = sorted(number for number, _ in episodes)
                hours = [at for _, at in episodes if at is not None]
                text = part_text(season.number, part, first, numbers)
                pieces.append(Piece(title, day, min(hours) if hours else None, (season.number, numbers[0]), text))
    return pieces


def movie_pieces(title: FeedTitle, theatrical: date | None, digital: date | None, today: date) -> list[Piece]:
    """The two dates of a film from today on; one piece when they fall on one day."""
    if theatrical is not None and theatrical == digital and theatrical >= today:
        return [Piece(title, theatrical, None, (0, 0), BOTH)]
    dates = ((theatrical, THEATRICAL), (digital, DIGITAL))
    return [Piece(title, day, None, (0, index), text) for index, (day, text) in enumerate(dates) if day and day >= today]


def franchise_pieces(title: FeedTitle, movies: Iterable[tuple[str, ReleaseDate]], today: date) -> list[Piece]:
    """The films of an anime franchise that are not out yet, by their dates from today on: «Фильм «Магическая битва 0»».
    A film known by its month or year stands on the last day of its period with that period (March 2027), «Позже» only,
    while that day is today or later (KI-85)."""
    return [
        Piece(title, aired.end, None, (0, 0), f"Фильм «{name}»", None if aired.exact else aired)
        for name, aired in movies
        if aired.end is not None and aired.end >= today
    ]


def _rows(pieces: Iterable[Piece]) -> list[UpcomingRow]:
    """One row per title and day (and approximate date), its pieces in order."""
    grouped: dict[tuple[int, date, ReleaseDate | None], list[Piece]] = {}
    for piece in pieces:
        grouped.setdefault((piece.title.id, piece.day, piece.rough), []).append(piece)
    rows = []
    for members in grouped.values():
        members.sort(key=lambda p: p.order)
        hours = [p.at for p in members if p.at is not None]
        first = members[0]
        text = "; ".join(p.text for p in members)
        rows.append(UpcomingRow(first.title, first.day, text, min(hours) if hours else None, first.rough))
    return rows


def _in_day(row: UpcomingRow) -> tuple[Any, ...]:
    """Rows without an hour first, by name (as «По названию» of the list), then the ones with an hour, by the hour."""
    return (row.at is not None, row.at or time(0), text_key(row.title.name), row.title.id)


def later_groups(rows: Iterable[UpcomingRow]) -> tuple[LaterGroup, ...]:
    """«Позже» by what is known (spec 3.3 of 9.2c · 2): one group per period, an exact day in the group of its month. The
    groups by the last day of their period, a month before a quarter before a year; the rows of a group by day, an exact
    date before an approximate one of that day, then by name."""
    groups: dict[ReleaseDate, list[UpcomingRow]] = {}
    for row in sorted(rows, key=lambda r: (r.day, r.rough is not None, text_key(r.title.name), r.title.id)):
        groups.setdefault(row.rough or ReleaseDate(row.day.year, row.day.month), []).append(row)
    result = []
    for period in sorted(groups, key=lambda p: (p.end, p.month is None, p.quarter is None)):
        if period.month is not None:
            label, year = month_name(period.month).capitalize(), str(period.year)
        elif period.quarter is not None:
            label, year = say(f"{period.quarter} квартал", f"Q{period.quarter}"), str(period.year)
        else:
            label, year = say(f"{period.year} год", f"{period.year}"), ""
        result.append(LaterGroup(label, year, tuple(groups[period])))
    return tuple(result)


def upcoming(pieces: Iterable[Piece], today: date) -> tuple[tuple[FeedDay[UpcomingRow], ...], tuple[LaterGroup, ...]]:
    """(«Скоро», «Позже»). «Скоро» holds the days from today to today + 13 that have something, exact days only; «Позже»
    the nearest row after them (or of an approximate date, however near the end of its period) of each title that has
    nothing in «Скоро», in groups (`later_groups`)."""
    last = today + timedelta(days=UPCOMING_DAYS - 1)
    rows = _rows(pieces)
    soon = [row for row in rows if row.day <= last and row.rough is None]
    days: dict[date, list[UpcomingRow]] = {}
    for row in soon:
        days.setdefault(row.day, []).append(row)
    near = {row.title.id for row in soon}
    later: dict[int, UpcomingRow] = {}
    for row in rows:
        if (row.day > last or row.rough is not None) and row.title.id not in near:
            if row.title.id not in later or row.day < later[row.title.id].day:
                later[row.title.id] = row
    return tuple(FeedDay(day, tuple(sorted(days[day], key=_in_day))) for day in sorted(days)), later_groups(later.values())


# --- what happened ----------------------------------------------------------------------------------


def followable_of(data: Mapping[str, Any]) -> Followable | None:
    """The title a «Следить» names: its kind and id in the source (the keys `kind` and `sequel_id` of an announcement).
    None: an announcement of the old format (or one of a kind the core does not know), which offers no button."""
    kind, external_id = data.get("kind"), data.get("sequel_id")
    if not kind or not external_id:
        return None
    try:
        return Followable(TitleKind(kind), str(external_id))
    except ValueError:
        return None


_ICONS = tuple(kind.icon for kind in KINDS.values())
_QUOTED = ("В «", "Для «")  # the Russian of a game names it in quotes: «В «Stray» появился…», «Для «…» вышла…»


def _after_name(line: str, name: str) -> str | None:
    """What follows `name` in the line, by the forms of spec 4.3; None: the line does not start with the name in any of
    them. A space and a capital letter after the name is a longer name («Fable» in «Fable II вышла…»), not the name."""
    if line.startswith(name):
        rest = line[len(name):]
        if rest.startswith(" (") and ")" in rest:  # an anime names its original too: «Фрирен (Sousou no Frieren) — …»
            rest = rest[rest.index(")") + 1:]
        for joint in (" — ", ": "):
            if rest.startswith(joint):
                return rest[len(joint):]
        if rest.startswith(" ") and rest[1:2].islower():
            return rest[1:]
    for opening in _QUOTED:
        if line.startswith(f"{opening}{name}» "):
            return line[len(opening) + len(name) + 2:]
    return None


def event_line(text: str, names: Iterable[str]) -> str:
    """The line under the name in «Недавно»: the first line of the message without the kind's icon and without the title's
    name with what joins it, from a capital letter («📺 Укрытие — вышла серия 5 из 10» → «Вышла серия 5 из 10»). `names`
    are tried in order (the name the event was found under, then the title's now); none fits — the line without the icon,
    as it is (an announcement names the new title first; a title renamed since its event)."""
    line = text.split("\n", 1)[0].strip()
    for icon in _ICONS:
        if line.startswith(icon):
            line = line[len(icon):].lstrip()
            break
    for name in names:
        rest = _after_name(line, name) if name else None
        if rest:
            return rest[0].upper() + rest[1:]
    return line


def _recent_row(unit: delivery.Unit, events: Mapping[int, FeedEvent], listed: Mapping[Followable, int]) -> RecentRow:
    latest = events[unit.members[0].event_id]  # the events come latest first, and a folded unit stands at its first one
    found_as = latest.data.get("name")  # games, prices and Russian keep the name they were found under
    tried = (found_as, latest.title.name) if isinstance(found_as, str) and found_as else (latest.title.name,)
    event = event_line(unit.text, tried)
    watched, follow = False, None
    lead = unit.lead
    if lead is not None:
        names = {action.name for action in event_actions(
            lead.type, lead.event_id, lead.title_id, lead.data, released=latest.released)}
        watched = WATCHED in names and latest.status == TitleStatus.WANT
        target = followable_of(lead.data) if FOLLOW in names else None
        follow = FollowOffer(target, listed.get(target)) if target else None
    return RecentRow(latest.title, event, latest.at, watched, follow)


def recent(
    events: Iterable[FeedEvent], today: date, listed: Mapping[Followable, int],
    released: Iterable[tuple[date, RecentRow]] = (),
) -> tuple[FeedDay[RecentRow], ...]:
    """«Недавно»: the days from today back to today − 6 that have something, the latest first; in a day the latest event
    first. Episodes of one season of a title found on one day are one row, as in the summary. `listed` gives the title
    of an announced title the list has already. `released`: the rows from the schedule with their days, in their order
    (`feed_released.released_rows`); in a day they follow the rows of the events."""
    first = today - timedelta(days=RECENT_DAYS - 1)
    days: dict[date, list[FeedEvent]] = {}
    for event in events:
        if first <= event.at.date() <= today:
            days.setdefault(event.at.date(), []).append(event)
    scheduled: dict[date, list[RecentRow]] = {}
    for day, row in released:
        if first <= day <= today:
            scheduled.setdefault(day, []).append(row)
    result = []
    for day in sorted(days.keys() | scheduled.keys(), reverse=True):
        members = sorted(days.get(day, ()), key=lambda e: (e.at, e.id), reverse=True)
        by_id = {e.id: e for e in members}
        pending = [delivery.Pending(e.id, e.id, e.type, e.title.id, e.text, dict(e.data), e.at) for e in members]
        rows = tuple(_recent_row(unit, by_id, listed) for unit in delivery.fold(pending, episodes=True))
        result.append(FeedDay(day, rows + tuple(scheduled.get(day, ()))))
    return tuple(result)
