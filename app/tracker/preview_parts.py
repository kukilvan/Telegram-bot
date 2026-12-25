"""What the look («Просмотр») of a suggestion shows by kind, in words (pure): «Выход» of a film, a series and an anime, «Платформы» of a game.

The poller of each kind reads its snapshot and asks one of these (spec 9.2c · 5, 4.2); the day words are the card's
(`format_date`), the platform rows of a game the card's own (`game_rows.platform_rows`), so a look reads as the card
of the title will. No database, no network.
"""

from collections.abc import Sequence
from datetime import date, datetime, tzinfo

from app.language import Phrase, say
from app.tracker.cards import PlatformRow
from app.tracker.moment_words import episode_when, format_date, format_month_year
from app.tracker.results import PreviewPart
from app.tracker.seasons import Episode, Season

RELEASE = Phrase("Выход", "Release")
PLATFORMS = Phrase("Платформы", "Platforms")
FILM_ROWS = (Phrase("В кино", "In cinemas"), Phrase("Дома", "At home"))  # the two dates of a film, in this order
NO_FILM_DATES = Phrase("Даты выхода пока нет", "No release date yet")
SHOW_STATES = {  # TMDb's `status` of a show → its word after the count of the seasons; another or none: no word
    "Returning Series": Phrase("продолжается", "ongoing"),
    "Ended": Phrase("закончен", "ended"),
    "Canceled": Phrase("закрыт", "canceled"),
    "In Production": Phrase("готовится", "in production"),
    "Planned": Phrase("готовится", "in production"),
}


def film_part(theatrical: date | None, digital: date | None) -> PreviewPart:
    """«В кино — 16 сентября 2021», «Дома — 22 октября 2021»: a date not known is left out; neither: «Даты выхода пока
    нет»."""
    labels = [str(label) for label in FILM_ROWS]
    lines = tuple(f"{label} — {format_date(day)}" for label, day in zip(labels, (theatrical, digital)) if day)
    return PreviewPart(str(RELEASE), lines or (str(NO_FILM_DATES),))


def series_head(seasons: Sequence[Season], show_status: str | None) -> str:
    """«Сезонов: 2 · продолжается»: the count, then TMDb's state in a word where there is one."""
    count = say(f"Сезонов: {len(seasons)}", f"Seasons: {len(seasons)}") if seasons else ""
    return _joined([count, str(SHOW_STATES.get(show_status or "", ""))])


def anime_head(seasons: Sequence[Season], films: int) -> str:
    """«Сезонов: 3 · фильмов: 1»: a count of 0 is left out."""
    return _joined([
        say(f"Сезонов: {len(seasons)}", f"Seasons: {len(seasons)}") if seasons else "",
        say(f"фильмов: {films}", f"films: {films}") if films else "",
    ])


def seasonal_part(
    head: str, seasons: Sequence[Season], now: datetime, tz: tzinfo | None, next_first: bool
) -> PreviewPart:
    """«Выход» of a series or an anime: `head`, then — with `next_first` (an anime's schedule) — the next episode
    («Серия 5 — 12 декабря 2026»), else the start of the last season («Сезон 2 — с 17 ноября 2026», «— с 2027» when
    only the year is known, nothing without a date). `tz`: the owner's zone where the source gives the moment (anime);
    `now` naive UTC. Nothing at all: no card."""
    line = (_next_episode(seasons, now, tz) if next_first else "") or _last_start(seasons, tz)
    lines = tuple(part for part in (head, line) if part)
    return PreviewPart(str(RELEASE), lines) if lines else PreviewPart()


def platforms_part(rows: Sequence[PlatformRow]) -> PreviewPart:
    """«Платформы» of a game: the card's rows of every platform of the tracker it is on; none: no card."""
    return PreviewPart(str(PLATFORMS), platforms=tuple((row.label, row.detail) for row in rows)) if rows else PreviewPart()


def _joined(parts: list[str]) -> str:
    text = " · ".join(part for part in parts if part)
    return text[:1].upper() + text[1:]


def _next_episode(seasons: Sequence[Season], now: datetime, tz: tzinfo | None) -> str:
    coming = [e for s in seasons for e in s.episodes if e.air_at is not None and e.air_at > now]
    if not coming:
        return ""
    episode = min(coming, key=lambda e: e.air_at)
    day = format_date(episode_when(episode, tz)[0])
    return say(f"Серия {episode.number} — {day}", f"Episode {episode.number} — {day}")


def _last_start(seasons: Sequence[Season], tz: tzinfo | None) -> str:
    if not seasons:
        return ""
    last = max(seasons, key=lambda s: s.number)
    since = next((words for words in (_since(e, tz) for e in last.episodes) if words), "")
    return say(f"Сезон {last.number} — с {since}", f"Season {last.number} — from {since}") if since else ""


def _since(episode: Episode, tz: tzinfo | None) -> str:
    """The first day of a season by its first episode with a date: the day, or the month or the year of an approximate
    premiere; empty: the episode has no date."""
    if episode.air_at is not None:
        return format_date(episode_when(episode, tz)[0])
    rough = episode.rough
    if rough is None or rough.year is None:
        return ""
    return format_month_year(rough.month, rough.year) if rough.month is not None else str(rough.year)
