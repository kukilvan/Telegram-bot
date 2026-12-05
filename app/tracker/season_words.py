"""The season lines in words, for the bot's card and the web card: a season's label, its progress, its announcement and the pieces of a web row.

Pure formatting, no database (spec 9.2c · 3, 2.4: `season_parts`). `cards` imports these names, so its readers keep
reading them there."""

import re
from dataclasses import dataclass
from datetime import tzinfo

from app.tracker.moment_words import NOT_ANNOUNCED, episode_when, format_date, format_day_month, format_episode_when
from app.tracker.seasons import RELEASED, Episode, SeasonAnnouncement, SeasonProgress, SeasonRow, SeasonsView


_DEFAULT_SEASON_NAME = re.compile(r"(сезон|season)\s*\d+", re.IGNORECASE)


def season_label(number: int, part: int | None = None, name: str = "") -> str:
    """«Сезон 3, часть 1»; with the season's own name when it is more than «Сезон N»: «Сезон 2 — Магическая битва»."""
    label = f"Сезон {number}" + (f", часть {part}" if part else "")
    own = name.strip()
    return label if not own or _DEFAULT_SEASON_NAME.fullmatch(own) else f"{label} — {own}"


def _progress_words(current: SeasonProgress, tz: tzinfo | None = None) -> str:
    """«вышло 7 из 12, следующая — пн, 12 окт»; a complete part with the next one dated: «вышло 12 из 12; часть 2 — с 9 января»."""
    words = f"вышло {current.released} из {current.total if current.total else '?'}"
    if current.status != RELEASED:
        coming = current.next_episode
        words += f", следующая — {format_episode_when(coming, tz) if coming else NOT_ANNOUNCED}"
    elif current.next_part_start is not None:
        words += f"; часть {current.next_part} — {premiere_words(current.next_part_start, tz)}"
    return words


def progress_line(current: SeasonProgress, tz: tzinfo | None = None, name: str = "") -> str:
    """How far the season (or its current part) has got: «Сезон 3, часть 1: вышло 7 из 12, следующая — пн, 12 окт»."""
    return f"{season_label(current.number, current.part, name)}: {_progress_words(current, tz)}"


def premiere_words(episode: Episode, tz: tzinfo | None = None) -> str:
    """When a part starts, as the card and the end of a part say it: «с 9 января» for a dated episode (by the rule of
    `episode_when`), «в январе 2027» or «в 2027» for an approximate premiere (spec 4.5 of 9.1d)."""
    if episode.rough is not None:
        return episode.rough.phrase
    return f"с {format_day_month(episode_when(episode, tz)[0])}"


def announced_line(announced: SeasonAnnouncement, tz: tzinfo | None = None, name: str = "") -> str:
    """«Сезон 4 анонсирован, премьера 3 апреля 2027», «… премьера в январе 2027» (or «дата не объявлена»)."""
    premiere = announced.premiere
    if premiere is None:
        when = "дата не объявлена"
    elif premiere.rough is not None:
        when = f"премьера {premiere.rough.phrase}"
    else:
        when = f"премьера {format_date(episode_when(premiere, tz)[0])}"
    return f"{season_label(announced.number, name=name)} анонсирован, {when}"


def season_row_text(row: SeasonRow, tz: tzinfo | None = None) -> str:
    """The line of a season on the web card, with the season's own name."""
    if row.progress is not None:
        return progress_line(row.progress, tz, row.name)
    return announced_line(row.announcement, tz, row.name)


@dataclass(frozen=True)
class SeasonParts:
    """A season row of the web card in its pieces: «Сезон 3, часть 1» in bold; under it the own name and the progress
    («Магическая битва · вышло 12 из 12») or «анонсирован»; the premiere of an announced season in a pill at the right
    («8 июля 2027», «январь 2027»; empty: none)."""

    label: str
    detail: str
    pill: str = ""


ANNOUNCED_WORD = "анонсирован"


def _own_name(name: str) -> str:
    """The season's own name when it is more than «Сезон N»; else empty."""
    own = name.strip()
    return "" if not own or _DEFAULT_SEASON_NAME.fullmatch(own) else own


def season_parts(row: SeasonRow, tz: tzinfo | None = None) -> SeasonParts:
    """The pieces of a season row (spec 9.2c · 3, 2.4), from the same pieces as `season_row_text`."""
    own = _own_name(row.name)
    pill = ""
    if row.progress is not None:
        label = season_label(row.progress.number, row.progress.part)
        state = _progress_words(row.progress, tz)
    else:
        label = season_label(row.announcement.number)
        premiere = row.announcement.premiere
        if premiere is None:
            state = f"{ANNOUNCED_WORD}, дата {NOT_ANNOUNCED}"
        else:
            state = ANNOUNCED_WORD
            pill = premiere.rough.label if premiere.rough is not None else format_date(episode_when(premiere, tz)[0])
    return SeasonParts(label, " · ".join(part for part in (own, state) if part), pill)


def season_lines(view: SeasonsView, tz: tzinfo | None = None) -> list[str]:
    lines = []
    if view.current is not None:
        lines.append(progress_line(view.current, tz))
    if view.announced is not None:
        lines.append(announced_line(view.announced, tz))
    if not lines:
        lines.append("Сезонов пока нет")
    if view.watched:
        lines.append(f"Просмотрены сезоны: {', '.join(str(n) for n in view.watched)}")
    return lines
