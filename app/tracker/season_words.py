"""The season lines in words, for the bot's card and the web card: a season's label, its progress, its announcement and the pieces of a web row.

Pure formatting, no database (spec 9.2c · 3, 2.4: `season_parts`), in the language of now. `cards` imports these names,
so its readers keep reading them there."""

from dataclasses import dataclass
from datetime import tzinfo

from app.language import Phrase, say
from app.tracker.moment_words import NOT_ANNOUNCED, episode_when, format_date, format_day_month, format_episode_when
from app.tracker.seasons import RELEASED, Episode, SeasonAnnouncement, SeasonProgress, SeasonRow, SeasonsView
from app.tracker.text import own_season_name


def season_label(number: int, part: int | None = None, name: str = "") -> str:
    """«Сезон 3, часть 1»; with the season's own name when it is more than «Сезон N»: «Сезон 2 — Магическая битва»."""
    label = say(f"Сезон {number}", f"Season {number}") + (say(f", часть {part}", f", part {part}") if part else "")
    own = own_season_name(name)
    return f"{label} — {own}" if own else label


def _progress_words(current: SeasonProgress, tz: tzinfo | None = None) -> str:
    """«вышло 7 из 12, следующая — пн, 12 окт»; a complete part with the next one dated: «вышло 12 из 12; часть 2 — с 9 января»."""
    total = current.total if current.total else "?"
    words = say(f"вышло {current.released} из {total}", f"{current.released} of {total} out")
    if current.status != RELEASED:
        coming = current.next_episode
        when = format_episode_when(coming, tz) if coming else str(NOT_ANNOUNCED)
        words += say(f", следующая — {when}", f", next: {when}")
    elif current.next_part_start is not None:
        start = premiere_words(current.next_part_start, tz)
        words += say(f"; часть {current.next_part} — {start}", f"; part {current.next_part} — {start}")
    return words


def progress_line(current: SeasonProgress, tz: tzinfo | None = None, name: str = "") -> str:
    """How far the season (or its current part) has got: «Сезон 3, часть 1: вышло 7 из 12, следующая — пн, 12 окт»."""
    return f"{season_label(current.number, current.part, name)}: {_progress_words(current, tz)}"


def premiere_words(episode: Episode, tz: tzinfo | None = None) -> str:
    """When a part starts, as the card and the end of a part say it: «с 9 января» for a dated episode (by the rule of
    `episode_when`), «в январе 2027» or «в 2027» for an approximate premiere (spec 4.5 of 9.1d)."""
    if episode.rough is not None:
        return episode.rough.phrase
    day = format_day_month(episode_when(episode, tz)[0])
    return say(f"с {day}", f"from {day}")


def announced_line(announced: SeasonAnnouncement, tz: tzinfo | None = None, name: str = "") -> str:
    """«Сезон 4 анонсирован, премьера 3 апреля 2027», «… премьера в январе 2027» (or «дата не объявлена»)."""
    premiere = announced.premiere
    if premiere is None:
        when = say("дата не объявлена", "date not announced")
    elif premiere.rough is not None:
        when = say(f"премьера {premiere.rough.phrase}", f"premiere {premiere.rough.phrase}")
    else:
        day = format_date(episode_when(premiere, tz)[0])
        when = say(f"премьера {day}", f"premiere on {day}")
    label = season_label(announced.number, name=name)
    return say(f"{label} анонсирован, {when}", f"{label} announced, {when}")


@dataclass(frozen=True)
class SeasonParts:
    """A season row of the web card in its pieces: «Сезон 3, часть 1» in bold; under it the own name and the progress
    («Магическая битва · вышло 12 из 12») or «анонсирован»; the premiere of an announced season in a pill at the right
    («8 июля 2027», «январь 2027»; empty: none)."""

    label: str
    detail: str
    pill: str = ""


ANNOUNCED_WORD = Phrase("анонсирован", "announced")


def season_parts(row: SeasonRow, tz: tzinfo | None = None) -> SeasonParts:
    """The pieces of a season row (spec 9.2c · 3, 2.4), in the words of the bot's lines."""
    own = own_season_name(row.name)
    pill = ""
    if row.progress is not None:
        label = season_label(row.progress.number, row.progress.part)
        state = _progress_words(row.progress, tz)
    else:
        label = season_label(row.announcement.number)
        premiere = row.announcement.premiere
        if premiere is None:
            state = say(f"{ANNOUNCED_WORD}, дата {NOT_ANNOUNCED}", f"{ANNOUNCED_WORD}, date {NOT_ANNOUNCED}")
        else:
            state = str(ANNOUNCED_WORD)
            pill = premiere.rough.label if premiere.rough is not None else format_date(episode_when(premiere, tz)[0])
    return SeasonParts(label, " · ".join(part for part in (own, state) if part), pill)


def season_lines(view: SeasonsView, tz: tzinfo | None = None) -> list[str]:
    lines = []
    if view.current is not None:
        lines.append(progress_line(view.current, tz))
    if view.announced is not None:
        lines.append(announced_line(view.announced, tz))
    if not lines:
        lines.append(say("Сезонов пока нет", "No seasons yet"))
    if view.watched:
        watched = ", ".join(str(n) for n in view.watched)
        lines.append(say(f"Просмотрены сезоны: {watched}", f"Seasons watched: {watched}"))
    return lines
