"""The releases of the rows of the Список (pure): what is out (`Released`), the next release, the key of «По выходу» and the words of the date pill.

`Released` holds «Вышло» and the day of the last release of a title; both come from the poller of each kind
(`Poller.list_releases`, by the one rule its card follows). The next release is the first piece the Лента has of the title (`Poller.feed`): the earliest day, an
exact day before an approximate one ending that day, then the earlier hour — so a row of the Список shows the same date
the Лента shows first (spec 9.2c · 4, 4.1–4.5). No database: `listing` reads and hands over.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, time
from typing import Any

from app.tracker.feed_rows import Piece
from app.tracker.moment_words import format_near_day, format_short_month, format_short_quarter
from app.tracker.text import by_name


@dataclass(frozen=True)
class Released:
    """What a poller says of a title for the Список: whether it is out (`out`, the card's `released`) and the day of its
    last release by the owner's today (`last_day`; None — nothing dated has come)."""

    out: bool = False
    last_day: date | None = None


NOT_RELEASED = Released()


def _first(piece: Piece) -> tuple[Any, ...]:
    """The order of the pieces of a title: by day, an exact day before an approximate one ending that day, then a piece
    without an hour before one with an hour (as a day of the Лента), then the earlier hour."""
    return piece.day, piece.rough is not None, piece.at is not None, piece.at or time(0)


def next_releases(pieces: Iterable[Piece]) -> dict[int, Piece]:
    """The next release of every title that has a piece: title → its first piece."""
    first: dict[int, Piece] = {}
    for piece in pieces:
        held = first.get(piece.title.id)
        if held is None or _first(piece) < _first(held):
            first[piece.title.id] = piece
    return first


def release_key(upcoming: Piece | None, last_day: date | None, name: str, number: int) -> tuple[Any, ...]:
    """The sort key of «По выходу» (spec 4.4): the titles with a next release, by it, the same moment by name; then the
    titles with a last release day, the latest first, the same day by name; then the rest by name."""
    if upcoming is not None:
        return 0, _first(upcoming), by_name(name, number)
    if last_day is not None:
        return 1, -last_day.toordinal(), by_name(name, number)
    return 2, by_name(name, number)


def pill(upcoming: Piece | None, today: date) -> tuple[str, bool]:
    """The words of the date pill and whether the date is approximate (spec 4.5): «сегодня», «завтра», «18 дек»,
    «12 мар 2027»; «янв 2027», «1 кв. 2027», «2028» approximate; no next release — no pill (empty). `today` is the
    owner's. The hour is not shown."""
    if upcoming is None:
        return "", False
    rough = upcoming.rough
    if rough is None:
        return format_near_day(upcoming.day, today), False
    if rough.month is not None:
        return format_short_month(rough.month, rough.year), True
    if rough.quarter is not None:
        return format_short_quarter(rough.quarter, rough.year), True
    return str(rough.year), True
