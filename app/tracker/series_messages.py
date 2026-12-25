"""The texts of the series events and their samples (pure): the message of each event, the `Flavor` that makes an anime
read as itself, and the samples of «Тестовое событие».

The detection, the keys and the check interval are `series_events`; an anime goes through the same texts with its own
`Flavor` (its icon, its key prefix, the owner's time zone). A moment reads by the one rule of `moment_words.episode_when`.
Everything is in the language of now; the detectors run in both (`event_words`), and « — вышла серия » / “ — episode ” is
the mark `folding` folds the episodes by.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from app.language import Phrase, say
from app.tracker.event_words import sample
from app.tracker.season_words import premiere_words
from app.tracker.kinds import KINDS
from app.tracker.models import EpisodeTiming, TitleKind
from app.tracker.moment_words import (
    NOT_ANNOUNCED,
    episode_when,
    format_date,
    format_episode_when,
    format_short_date,
)
from app.tracker.seasons import Episode, Part, Season

# TMDb's status of the show, as the state keeps it, and what the owner is told
ENDED_STATUS = "Ended"
CANCELED_STATUS = "Canceled"


@dataclass(frozen=True)
class Flavor:
    """What differs between the kinds of title that share these events: the icon, the prefix of the dedup keys and
    whether the hour is told (and in which time zone)."""

    icon: str = KINDS[TitleKind.SERIES].icon
    key_prefix: str = TitleKind.SERIES.value  # the keys already stored start with the kind's value
    tz: tzinfo | None = None  # None: the source knows only the day, so no hour is shown

    def day(self, episode: Episode) -> date:
        return episode_when(episode, self.tz)[0]


SERIES = Flavor()


def _total_text(season: Season | Part) -> str:
    total = season.total()
    return str(total) if total else "?"


def next_episode_line(season: Season | Part, now: datetime, flavor: Flavor = SERIES) -> str:
    coming = season.next_episode(now)
    when = format_episode_when(coming, flavor.tz) if coming else str(NOT_ANNOUNCED)
    return say(f"следующая: {when}", f"next: {when}")


def message_announced(name: str, season: int, premiere: Episode, part: int | None = None, flavor: Flavor = SERIES) -> str:
    if part is None:
        what = say(f"сезона {season}", f"season {season}")
    else:
        what = say(f"части {part} сезона {season}", f"season {season}, part {part}")
    day = format_date(flavor.day(premiere))
    return say(
        f"{flavor.icon} {name} — объявлена дата {what}\nПремьера: {day}",
        f"{flavor.icon} {name} — date announced for {what}\nPremiere: {day}",
    )


def message_started(name: str, season: Season, episode: int, next_line: str | None, flavor: Flavor = SERIES) -> str:
    tail = f" · {next_line}" if next_line else ""
    total = _total_text(season)
    return say(
        f"{flavor.icon} {name} — начался сезон {season.number}\nВышла серия {episode} из {total}{tail}",
        f"{flavor.icon} {name} — season {season.number} has started\nEpisode {episode} of {total} is out{tail}",
    )


def message_episode(name: str, season: Season, episode: int, next_line: str | None, flavor: Flavor = SERIES) -> str:
    tail = f" · {next_line}" if next_line else ""
    total = _total_text(season)
    return say(
        f"{flavor.icon} {name} — вышла серия {episode} из {total}\nСезон {season.number}{tail}",
        f"{flavor.icon} {name} — episode {episode} of {total} is out\nSeason {season.number}{tail}",
    )


def message_ended(name: str, season: Season, episode: int, flavor: Flavor = SERIES) -> str:
    total = _total_text(season)
    return say(
        f"{flavor.icon} {name} — сезон {season.number} закончился\nВышла последняя серия — {episode} из {total}",
        f"{flavor.icon} {name} — season {season.number} has ended\nThe last episode is out: {episode} of {total}",
    )


def message_part_started(name: str, part: Part, episode: int, next_line: str | None, flavor: Flavor = SERIES) -> str:
    tail = f" · {next_line}" if next_line else ""
    return say(
        f"{flavor.icon} {name} — началась часть {part.number} сезона {part.season}\nВышла серия {episode}{tail}",
        f"{flavor.icon} {name} — season {part.season}, part {part.number} has started\nEpisode {episode} is out{tail}",
    )


def message_part_episode(
    name: str, part: Part, episode: int, now: datetime, next_line: str | None, flavor: Flavor = SERIES
) -> str:
    tail = f" · {next_line}" if next_line else ""
    came, total = part.released_through(episode, now), _total_text(part)
    return say(
        f"{flavor.icon} {name} — вышла серия {episode}\n"
        f"Сезон {part.season}, часть {part.number}: вышло {came} из {total}{tail}",
        f"{flavor.icon} {name} — episode {episode} is out\n"
        f"Season {part.season}, part {part.number}: {came} of {total} out{tail}",
    )


def message_part_ended(name: str, part: Part, episode: int, following: Part | None, flavor: Flavor = SERIES) -> str:
    head = say(
        f"{flavor.icon} {name} — закончилась часть {part.number} сезона {part.season}\n",
        f"{flavor.icon} {name} — season {part.season}, part {part.number} has ended\n",
    )
    if following is None:
        return head + say(f"Вышла последняя серия — {episode}", f"The last episode is out: {episode}")
    start = following.premiere()
    when = premiere_words(start, flavor.tz) if start else str(NOT_ANNOUNCED)
    return head + say(
        f"Вышла последняя серия части — {episode}; часть {following.number} — {when}",
        f"The last episode of the part is out: {episode}; part {following.number} — {when}",
    )


def message_moved(
    name: str,
    season: int,
    episode: int,
    old: Episode,
    new: Episode,
    premiere: bool,
    part: int | None = None,
    flavor: Flavor = SERIES,
) -> str:
    if flavor.day(old) == flavor.day(new):  # moved by hours within the day (KI-84): each side with its hour
        days = f"{_short_when(old, flavor)} → {_short_when(new, flavor)}"
    else:
        days = f"{format_short_date(flavor.day(old))} → {format_short_date(flavor.day(new))}"
    if premiere and part:
        return say(
            f"{flavor.icon} {name} — премьера части {part} сезона {season} перенесена\n{days}",
            f"{flavor.icon} {name} — season {season}, part {part} has a new date\n{days}",
        )
    if premiere:
        return say(
            f"{flavor.icon} {name} — премьера сезона {season} перенесена\n{days}",
            f"{flavor.icon} {name} — season {season} has a new date\n{days}",
        )
    move = f"{format_episode_when(old, flavor.tz)} → {format_episode_when(new, flavor.tz)}"
    return say(
        f"{flavor.icon} {name} — дата серии {episode} сдвинулась\nСезон {season} · {move}",
        f"{flavor.icon} {name} — episode {episode} has a new date\nSeason {season} · {move}",
    )


def _short_when(episode: Episode, flavor: Flavor) -> str:
    """«9 янв 2027, 18:00»: the short date with the hour on the owner's clock where the moment has one."""
    day, hour = episode_when(episode, flavor.tz)
    return format_short_date(day) + (f", {hour:%H:%M}" if hour is not None else "")


def message_closed(name: str, status: str | None, last_season: int | None, flavor: Flavor = SERIES) -> str:
    if status == CANCELED_STATUS:
        what = say("сериал отменён", "the series is canceled")
    else:
        what = say("сериал закрыт", "the series has ended")
    tail = say(f"\nПоследний сезон — {last_season}", f"\nThe last season: {last_season}") if last_season else ""
    return f"{flavor.icon} {name} — {what}{tail}"


_SAMPLE = Phrase("Укрытие", "Silo")
_SAMPLE_NEXT = Phrase("следующая: пн, 12 окт", "next: Mon, 12 Oct")


def _day_only(day: datetime) -> Episode:
    return Episode(1, day, EpisodeTiming.DAY)


_SAMPLE_SEASON = Season(2, "", 10)
_SAMPLE_DATE = datetime(2027, 7, 8)
# season 3 in two parts of eight episodes: part 1 in autumn, part 2 after the break
_SAMPLE_PARTS = Season(
    3,
    "",
    16,
    tuple(Episode(n, datetime(2026, 9, 7) + timedelta(weeks=n - 1)) for n in range(1, 9))
    + tuple(Episode(n, datetime(2027, 3, 29) + timedelta(weeks=n - 9)) for n in range(9, 17)),
).parts()

# (id, menu label, message text) of the sample events in «Тестовое событие»; the core turns them into menu entries
TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [
    (
        "series-announced",
        Phrase("Сериал: объявлена дата сезона", "Series: season date announced"),
        sample(lambda: message_announced(str(_SAMPLE), 4, _day_only(_SAMPLE_DATE))),
    ),
    (
        "series-started",
        Phrase("Сериал: сезон начался", "Series: season started"),
        sample(lambda: message_started(str(_SAMPLE), _SAMPLE_SEASON, 1, str(_SAMPLE_NEXT))),
    ),
    (
        "series-episode",
        Phrase("Сериал: вышла серия", "Series: episode out"),
        sample(lambda: message_episode(str(_SAMPLE), _SAMPLE_SEASON, 6, str(_SAMPLE_NEXT))),
    ),
    (
        "series-ended",
        Phrase("Сериал: сезон закончился", "Series: season ended"),
        sample(lambda: message_ended(str(_SAMPLE), _SAMPLE_SEASON, 10)),
    ),
    (
        "series-moved",
        Phrase("Сериал: дата серии сдвинулась", "Series: episode moved"),
        sample(lambda: message_moved(
            str(_SAMPLE), 2, 7, _day_only(datetime(2026, 10, 12)), _day_only(datetime(2026, 10, 19)), premiere=False
        )),
    ),
    (
        "series-part-announced",
        Phrase("Сериал: объявлена дата части", "Series: part date announced"),
        sample(lambda: message_announced(str(_SAMPLE), 3, _day_only(datetime(2027, 3, 29)), part=2)),
    ),
    (
        "series-part-started",
        Phrase("Сериал: началась часть сезона", "Series: part of a season started"),
        sample(lambda: message_part_started(
            str(_SAMPLE), _SAMPLE_PARTS[1], 9, say("следующая: пн, 5 апр", "next: Mon, 5 Apr")
        )),
    ),
    (
        "series-part-ended",
        Phrase("Сериал: закончилась часть сезона", "Series: part of a season ended"),
        sample(lambda: message_part_ended(str(_SAMPLE), _SAMPLE_PARTS[0], 8, _SAMPLE_PARTS[1])),
    ),
    ("series-closed", Phrase("Сериал: закрыт", "Series: ended"), sample(lambda: message_closed(str(_SAMPLE), ENDED_STATUS, 4))),
    (
        "series-canceled",
        Phrase("Сериал: отменён", "Series: canceled"),
        sample(lambda: message_closed(str(_SAMPLE), CANCELED_STATUS, 4)),
    ),
]

SAMPLE_EPISODES_ID = "series-two-episodes"
SAMPLE_EPISODES_LABEL = Phrase("Сериал: две серии подряд", "Series: two episodes in a row")


def sample_episode_payloads() -> list[dict[str, Any]]:
    """The payloads of two episodes of one season in the language of now, as real «вышла серия» events carry them (the
    type is `series_events.EPISODE_OUT`): a summary folds them into one line."""
    name = str(_SAMPLE)
    return [
        {"text": message_episode(name, _SAMPLE_SEASON, 5, None), "season": 2, "episode": 5},
        {"text": message_episode(name, _SAMPLE_SEASON, 6, str(_SAMPLE_NEXT)), "season": 2, "episode": 6},
    ]
