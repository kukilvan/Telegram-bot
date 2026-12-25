"""Movie events: what changed between two snapshots, how the message reads, how soon to look again.

Pure functions, no database and no network. Dates are whole days; `today` comes from the core's clock.

The four events: premiere date announced, premiere moved, released in cinemas, digital release. A date
counts as "released" once it is not later than `today`. A release is reported only when the previous
snapshot was taken before that day, so a movie added after its premiere never announces it as news.

The one rule of «Вышло» of a film (`is_out`: the card's status buttons and the Список's row «Выход») and the day of its
last release (`last_day`, «По выходу») live here too. The texts are in both languages (`event_words`).
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from app.language import Phrase, say
from app.tracker.moment_words import format_date, format_short_date
from app.tracker.dedup import moved_key
from app.tracker.event_words import DetectedEvent, found_in_both, sample
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.tracker.sources.dates import parse_date

_ICON = KINDS[TitleKind.MOVIE].icon

DATE_ANNOUNCED = "movie_date_announced"
DATE_MOVED = "movie_date_moved"
RELEASED = "movie_released"
DIGITAL = "movie_digital"

SOON = timedelta(days=2)
NEAR = timedelta(days=14)
INTERVAL_SOON = timedelta(hours=1)
INTERVAL_NEAR = timedelta(hours=6)
INTERVAL_WAITING = timedelta(hours=24)
INTERVAL_QUIET = timedelta(days=7)
RETRY_AFTER_FAILURE = timedelta(minutes=30)



def is_out(theatrical: date | None, digital: date | None, year: int | None, today: date) -> bool:
    """«Вышло» of a film: in the cinema or at home by the owner's `today`; an old film TMDb gives no date at all is out
    by its year (before this one), so it can still be marked watched. The card and the Список both ask this."""
    if theatrical is None and digital is None:
        return year is not None and year < today.year
    return any(day is not None and day <= today for day in (theatrical, digital))


def last_day(theatrical: date | None, digital: date | None, today: date) -> date | None:
    """The day of the film's last release by `today`: the later of its two days that have come; None — neither has."""
    come = [day for day in (theatrical, digital) if day is not None and day <= today]
    return max(come) if come else None

@dataclass(frozen=True)
class MovieDates:
    theatrical: date | None = None
    digital: date | None = None

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> "MovieDates":
        return cls(parse_date(state.get("theatrical_date")), parse_date(state.get("digital_date")))

    def to_state(self) -> dict[str, str | None]:
        return {
            "theatrical_date": self.theatrical.isoformat() if self.theatrical else None,
            "digital_date": self.digital.isoformat() if self.digital else None,
        }

    def keeping_known(self, previous: "MovieDates") -> "MovieDates":
        """A date the source stopped reporting is kept: a gap in the answer is not news, and when
        the date comes back it must not be announced a second time."""
        return MovieDates(self.theatrical or previous.theatrical, self.digital or previous.digital)


def day_start(day: date) -> datetime:
    """A day as a moment: its 00:00 UTC (TMDb counts a release out from the start of its day in UTC)."""
    return datetime.combine(day, time.min)


def _released_by(value: date | None, day: date) -> bool:
    return value is not None and value <= day


def message_announced(name: str, premiere: date) -> str:
    return say(
        f"{_ICON} {name} — объявлена дата премьеры\nПремьера в кино: {format_date(premiere)}",
        f"{_ICON} {name} — release date announced\nIn cinemas: {format_date(premiere)}",
    )


def message_moved(name: str, old: date, new: date) -> str:
    days = f"{format_short_date(old)} → {format_short_date(new)}"
    return say(f"{_ICON} {name} — премьера перенесена\n{days}", f"{_ICON} {name} — release moved\n{days}")


def message_released(name: str) -> str:
    return say(f"{_ICON} {name} — вышел в кино", f"{_ICON} {name} — out in cinemas")


def message_digital(name: str) -> str:
    return say(f"{_ICON} {name} — вышел цифровой релиз", f"{_ICON} {name} — out on digital")


@found_in_both
def detect_events(
    title_id: int, name: str, old: MovieDates, new: MovieDates, observed_at: datetime, today: date
) -> list[DetectedEvent]:
    """Events between the previous snapshot (taken at `observed_at`) and the new one (taken `today`).

    `new` must already keep the dates the source dropped (`MovieDates.keeping_known`).
    """
    prefix = f"movie:{title_id}"
    events: list[DetectedEvent] = []
    observed_on = observed_at.date()

    was_in_cinemas = _released_by(old.theatrical, observed_on)
    if new.theatrical is not None and not was_in_cinemas:
        if new.theatrical <= today:
            events.append(
                DetectedEvent(
                    RELEASED,
                    f"{prefix}:released",
                    message_released(name),
                    {"date": new.theatrical.isoformat()},
                    happened_at=day_start(new.theatrical),
                )
            )
        elif old.theatrical is None:
            events.append(
                DetectedEvent(
                    DATE_ANNOUNCED,
                    f"{prefix}:date_announced",
                    message_announced(name, new.theatrical),
                    {"date": new.theatrical.isoformat()},
                )
            )
        elif new.theatrical != old.theatrical:
            earlier_key = f"{prefix}:date_moved:{new.theatrical.isoformat()}"
            events.append(
                DetectedEvent(
                    DATE_MOVED,
                    # the new date alone would hide a move back to a date reported before (15 Dec → 22 Jan → 15 Dec →
                    # 22 Jan); the look it is seen from tells a move found again after a failed save (the same stored
                    # look, the same key) from a new move (a later look)
                    moved_key(earlier_key, observed_at),
                    message_moved(name, old.theatrical, new.theatrical),
                    {"old": old.theatrical.isoformat(), "new": new.theatrical.isoformat()},
                    earlier_key,
                )
            )

    if new.digital is not None and new.digital <= today and not _released_by(old.digital, observed_on):
        events.append(
            DetectedEvent(
                DIGITAL,
                f"{prefix}:digital",
                message_digital(name),
                {"date": new.digital.isoformat()},
                happened_at=day_start(new.digital),
            )
        )
    return events


def check_interval(dates: MovieDates, today: date) -> timedelta:
    """How long to wait before looking at this movie again: often when a release is near."""
    upcoming = [d for d in (dates.theatrical, dates.digital) if d is not None and d >= today]
    if upcoming:
        distance = min(upcoming) - today
        if distance <= SOON:
            return INTERVAL_SOON
        if distance <= NEAR:
            return INTERVAL_NEAR
        return INTERVAL_WAITING
    if dates.theatrical is None or dates.digital is None:
        return INTERVAL_WAITING  # something is still to be announced
    return INTERVAL_QUIET  # both dates are behind us


def check_interval_for_state(state: dict[str, Any], today: date) -> timedelta:
    return check_interval(MovieDates.from_state(state), today)


_SAMPLE = Phrase("Дюна: Часть третья", "Dune: Part Three")

# (id, menu label, message text) of the sample events in «Тестовое событие»; the core turns them into menu entries
TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [
    (
        "movie-announced",
        Phrase("Фильм: объявлена дата", "Film: date announced"),
        sample(lambda: message_announced(str(_SAMPLE), date(2026, 12, 16))),
    ),
    (
        "movie-moved",
        Phrase("Фильм: премьера перенесена", "Film: release moved"),
        sample(lambda: message_moved(str(_SAMPLE), date(2026, 12, 15), date(2027, 1, 22))),
    ),
    ("movie-released", Phrase("Фильм: вышел в кино", "Film: out in cinemas"), sample(lambda: message_released(str(_SAMPLE)))),
    ("movie-digital", Phrase("Фильм: цифровой релиз", "Film: digital release"), sample(lambda: message_digital(str(_SAMPLE)))),
]
