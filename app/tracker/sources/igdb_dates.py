"""The release dates in an answer of IGDB (pure): the date of a suggestion and the records of the platforms of a game.

`date_format` says how precise a date is (`ReleaseDate.from_igdb`). Read softly: garbage is no date.
"""

from typing import Any

from app.tracker.games import CANCELLED, EARLY, FULL, Release
from app.tracker.platforms import IGDB_LABELS, NO_REGION
from app.tracker.release_dates import NOT_ANNOUNCED, ReleaseDate
from app.tracker.sources.dates import response_day_of_timestamp

# `status` of a release: nothing or 6 the full release, 3 early access, 5 cancelled; the others (alpha, beta, a
# preorder with early entry, offline…) are not taken
_RELEASE_TYPES = {None: FULL, 6: FULL, 3: EARLY, 5: CANCELLED}


def _precision(released: ReleaseDate) -> int:
    """0 a year, 1 a quarter, 2 a month, 3 a day: the least precise of the records of one date wins."""
    if released.day is not None:
        return 3
    return 2 if released.month is not None else (1 if released.quarter is not None else 0)


def first_release(item: dict[str, Any]) -> ReleaseDate:
    """The date of a suggestion as precise as IGDB knows it (8.1 of 9.1d): the records of `release_dates` whose `date`
    is `first_release_date`, the least precise of them (one approximate platform never makes a day); none — the year of
    `first_release_date` alone, never a made-up day. Soft: garbage is «not announced»."""
    first = item.get("first_release_date")
    day = response_day_of_timestamp(first)
    if day is None:
        return NOT_ANNOUNCED
    records = [
        ReleaseDate.from_igdb(record) for record in item.get("release_dates") or []
        if isinstance(record, dict) and record.get("date") == first
    ]
    announced = [released for released in records if released.announced]
    return min(announced, key=_precision) if announced else ReleaseDate(year=day.year)


def _region(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else NO_REGION


def read_releases(raw: list[dict[str, Any]] | None) -> tuple[Release, ...]:
    """The `release_dates` of an answer: the records of the platforms the tracker knows whose status is a full release,
    an early access or a cancellation."""
    return tuple(
        Release(
            platform=entry["platform"],
            region=_region(entry.get("release_region")),
            type=_RELEASE_TYPES[entry.get("status")],
            date=ReleaseDate.from_igdb(entry),
        )
        for entry in raw or ()
        if entry.get("platform") in IGDB_LABELS and entry.get("status") in _RELEASE_TYPES
    )
