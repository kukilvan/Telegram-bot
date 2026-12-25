"""The status note of the web card: the line under the status pill, made of a progress part and the release part the poller of the kind gave.

Pure: no database, no network (spec 9.2c · 3, 4.3). `note` joins the two parts with « · »; the progress part depends on
the status alone (the seasons the owner has seen, the day the status was set, on the owner's clock), the release part is
`TitleCard.release_note`. The pollers build that part with the functions here: `film_release` (a film's two dates),
`seasonal_release` (where the seasons have got); a game's is `game_rows.release_note`, which joins its platforms with
`platforms_words`.
"""

from collections.abc import Sequence
from datetime import date, tzinfo

from app.language import Phrase, and_list, counted, say
from app.tracker.cards import TitleCard, plural
from app.tracker.kinds import KINDS
from app.tracker.models import ARCHIVE_STATUSES, TitleStatus
from app.tracker.moment_words import NOT_ANNOUNCED, episode_when, format_date, local_moment
from app.tracker.seasons import RELEASED, Episode, SeasonsView

JOIN = " · "
ALL_SEEN = Phrase("Все вышедшие посмотрены", "All released seasons watched")
CLOSED = Phrase("Сериал закончен", "The series has ended")
NO_DATE = Phrase("Дата выхода не объявлена", "Release date not announced")
NO_SEASONS = Phrase("Сезонов пока нет", "No seasons yet")
NEXT_NOT_ANNOUNCED = Phrase("следующий сезон не анонсирован", "next season not announced")
NONE_OF_MINE = Phrase("Нет на ваших платформах", "Not on your platforms")
# The word before the day the status was set (`status_since`)
SINCE_WORDS = {
    TitleStatus.IN_PROGRESS: Phrase("Начал", "Started"),  # a game; a series in «Смотрю» counts its seasons instead
    TitleStatus.WATCHED: Phrase("Посмотрел", "Watched"),
    TitleStatus.COMPLETED: Phrase("Прошёл", "Completed"),
    TitleStatus.DROPPED: Phrase("Бросил", "Dropped"),
}


def note(card: TitleCard, tz: tzinfo | None) -> str:
    """The line under the status of the card; `tz` the owner's zone, read where the card is shown (rule 2). Empty: no
    line."""
    return JOIN.join(part for part in (_progress(card, tz), card.release_note) if part)


def _progress(card: TitleCard, tz: tzinfo | None) -> str:
    """The progress part (table of 4.3): the same for every kind. A status the kind's table lacks (a hand-edited base)
    keeps only the day of an archive status."""
    status, info = card.status, KINDS[card.kind]
    if status not in info.status_words:
        return _since(card, tz) if status in ARCHIVE_STATUSES else ""
    if status == TitleStatus.IN_PROGRESS and info.seasonal:
        out, seen = _seasons_seen(card)
        return say(f"Посмотрено {seen} из {out} {seasons_word(out)}", f"{seen} of {out} {seasons_word(out)} watched") if out else ""
    if status == TitleStatus.WAITING:
        return str(ALL_SEEN)
    if status == TitleStatus.TO_FINISH:
        out, seen = _seasons_seen(card)
        if not out:
            return str(CLOSED)
        left = say(
            f"осталось посмотреть {out - seen} из {out} {seasons_word(out)}",
            f"{out - seen} of {out} {seasons_word(out)} left to watch",
        )
        return f"{CLOSED}{JOIN}{left}"
    return _since(card, tz) if status in SINCE_WORDS else ""


def _since(card: TitleCard, tz: tzinfo | None) -> str:
    """«Посмотрел 12 марта 2026»: the word of the status and its day on the owner's clock; no day stored: empty."""
    if card.status_since is None:
        return ""
    return f"{SINCE_WORDS[card.status]} {format_date(local_moment(card.status_since, tz).date())}"


def _seasons_seen(card: TitleCard) -> tuple[int, int]:
    """The seasons with something out, and how many of them the owner has marked."""
    out = [row for row in card.season_rows if row.can_mark]
    return len(out), sum(row.watched for row in out)


def seasons_word(count: int) -> str:
    """«сезона» after 1, 21, 31 … (not 11), else «сезонов»: the genitive after «из N»."""
    return say(plural(count, "сезона", "сезонов", "сезонов"), "season" if count == 1 else "seasons")


def out_words(count: int) -> str:
    """«Вышел 1 сезон», «Вышло 3 сезона», «Вышло 5 сезонов»; «3 seasons out»."""
    return say(
        f"{plural(count, 'Вышел', 'Вышло', 'Вышло')} {count} {plural(count, 'сезон', 'сезона', 'сезонов')}",
        f"{counted(count, 'season', 'seasons')} out",
    )


def platforms_words(labels: Sequence[str]) -> str:
    """«ПК», «ПК и PS5», «ПК, PS5 и Switch»: in the order given."""
    if len(labels) == 1:
        return labels[0]
    return say(f"{', '.join(labels[:-1])} и {labels[-1]}", and_list(labels))


# --- the release part of each kind (`CardPart.release_note`) --------------------------------------------------------


def film_release(theatrical: date | None, digital: date | None, today: date) -> str:
    """Where a film's release has got against the owner's `today` (spec 4.3, the film list)."""
    if theatrical is not None and theatrical > today:
        return say(f"Выйдет в кино {format_date(theatrical)}", f"Coming to cinemas {format_date(theatrical)}")
    if digital is not None and digital > today:
        if theatrical is None:
            return say(f"Цифровой релиз {format_date(digital)}", f"Digital release {format_date(digital)}")
        cinema = _in_cinemas(theatrical)
        return say(f"{cinema}{JOIN}цифровой релиз {format_date(digital)}", f"{cinema}{JOIN}digital release {format_date(digital)}")
    if digital is not None:
        return say(f"Можно смотреть дома с {format_date(digital)}", f"Available at home since {format_date(digital)}")
    if theatrical is not None:
        cinema = _in_cinemas(theatrical)
        return say(f"{cinema}{JOIN}цифровой релиз не объявлен", f"{cinema}{JOIN}digital release not announced")
    return str(NO_DATE)


def _in_cinemas(day: date) -> str:
    return say(f"В кино с {format_date(day)}", f"In cinemas since {format_date(day)}")


def _when(episode: Episode, tz: tzinfo | None) -> str:
    """«8 июля 2027» for a dated premiere, «в январе 2027» for an approximate one."""
    return episode.rough.phrase if episode.rough is not None else format_date(episode_when(episode, tz)[0])


def seasonal_release(status: TitleStatus, view: SeasonsView, out: int, tz: tzinfo | None) -> str:
    """Where the seasons of a series or an anime have got (spec 4.3, the seasonal list); `out` the seasons with
    something out, `tz` the owner's zone for a kind with local times. Only «Хочу посмотреть» (which begins with «Вышло N
    сезонов»), «Смотрю» and «Жду новый сезон» have one."""
    if status not in (TitleStatus.WANT, TitleStatus.IN_PROGRESS, TitleStatus.WAITING):
        return ""
    parts = [out_words(out)] if status == TitleStatus.WANT and out else []
    current, announced = view.current, view.announced
    if current is not None and current.status != RELEASED:
        part = current.part
        season = say(f"{current.number} сезон", f"Season {current.number}") + (say(f", часть {part}", f", part {part}") if part else "")
        total = current.total if current.total else "?"
        parts.append(say(f"{season} выходит: вышло {current.released} из {total}", f"{season} is airing: {current.released} of {total} out"))
    elif current is not None and current.next_part_start is not None:  # a part complete, the next one has its date
        when = _when(current.next_part_start, tz)
        parts.append(say(f"{current.number} сезон, часть {current.next_part} — {when}", f"Season {current.number}, part {current.next_part} — {when}"))
    elif announced is not None:
        premiere = announced.premiere
        if premiere is None:
            parts.append(say(f"{announced.number} сезон анонсирован, дата {NOT_ANNOUNCED}", f"Season {announced.number} announced, date {NOT_ANNOUNCED}"))
        else:
            when = _when(premiere, tz)
            parts.append(say(f"{announced.number} сезон — {when}", f"Season {announced.number} — {when}"))
    elif current is None:
        parts.append(str(NO_SEASONS))
    elif status == TitleStatus.WAITING:
        parts.append(str(NEXT_NOT_ANNOUNCED))
    return JOIN.join(parts)
