"""The groupings of the Архив (pure): the groups of a list of titles by date, score, genre, kind, status, year or alphabet, and which of them are unfolded.

The core gives the titles in the order the grouping asks for (`order_of`), so a group keeps the order of its titles as they
come; here they are only laid out (spec 9.2c · 7, 4.2 and 4.3). A group has a key that stands in the address (`open`),
unique within its grouping, and the name of its heading; a group without titles is not made. The last group of a grouping
is the one of the titles it cannot place («Без оценки», «Без жанра», «Год неизвестен», «#»), with the key `NONE`."""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.language import Phrase, say
from app.tracker import scores
from app.tracker.cards import FILTER_WORDS
from app.tracker.core import ListOrder, TitleSummary
from app.tracker.genres import key_of, merge
from app.tracker.kinds import KINDS
from app.tracker.models import ARCHIVE_STATUSES, TitleKind, TitleStatus
from app.tracker.moment_words import month_name
from app.tracker.text import key as text_key

NONE = "none"  # the key of the group of the titles a grouping cannot place
ALL_FOLDED = "-"  # the value of `open` when no group is unfolded
FIRST_OWN_YEAR = 2020  # the years before it stand by decades
DIGITS, DIGITS_NAME = "0-9", "0–9"
ARCHIVE_ORDER = tuple(status for status in TitleStatus if status in ARCHIVE_STATUSES)  # Посмотрел, Прошёл, Бросил


class Grouping(StrEnum):
    """How the Архив lays its titles out; the value stands in the address (`group`)."""

    DATE = "date"
    SCORE = "score"
    GENRE = "genre"
    KIND = "kind"
    STATUS = "status"
    YEAR = "year"
    NAME = "name"


# the words of the strip, in its order; the first grouping is the one the Архив opens with
GROUPING_WORDS = {
    Grouping.DATE: Phrase("По дате", "By date"),
    Grouping.SCORE: Phrase("По оценке", "By score"),
    Grouping.GENRE: Phrase("По жанру", "By genre"),
    Grouping.KIND: Phrase("По типу", "By type"),
    Grouping.STATUS: Phrase("По статусу", "By status"),
    Grouping.YEAR: Phrase("По году", "By year"),
    Grouping.NAME: Phrase("По алфавиту", "A–Z"),
}


@dataclass(frozen=True)
class Group:
    """The titles under one heading."""

    key: str
    name: str
    titles: list[TitleSummary]


def order_of(grouping: Grouping) -> ListOrder:
    """The order of the core that puts the titles of every group of this grouping in their places."""
    return {Grouping.DATE: ListOrder.ARCHIVED, Grouping.NAME: ListOrder.NAME}.get(grouping, ListOrder.SCORE)


def groups(titles: Sequence[TitleSummary], grouping: Grouping, genre: str | None = None) -> list[Group]:
    """The groups of these titles (in the order `order_of`), top to bottom. `genre`: the genre chosen in the filter, the
    only group then shown by genre."""
    return _GROUPERS[grouping](titles) if grouping != Grouping.GENRE else _by_genre(titles, genre)


def unfolded(shown: Sequence[Group], asked: Iterable[str] = (), *, searching: bool = False) -> frozenset[str]:
    """The keys of the unfolded groups among `shown`: those of `asked` (the values of `open` in the address); without any
    that is a group now, the rule — the first group, with a search every one. `ALL_FOLDED` alone: none."""
    wanted = set(asked)
    known = frozenset(group.key for group in shown if group.key in wanted)
    if known or wanted == {ALL_FOLDED}:
        return known
    return frozenset(group.key for group in (shown if searching else shown[:1]))


def open_values(shown: Sequence[Group], ticked: Iterable[str], *, searching: bool = False) -> list[str]:
    """What `open` says in the address when the groups `ticked` are unfolded, in the order of the page: nothing when the
    rule gives the same ones, `ALL_FOLDED` when there are none."""
    wanted = set(ticked)
    keys = [group.key for group in shown if group.key in wanted]
    if frozenset(keys) == unfolded(shown, searching=searching):
        return []
    return keys or [ALL_FOLDED]


def _gathered(titles: Iterable[TitleSummary], place: Callable[[TitleSummary], tuple[str, str]]) -> list[Group]:
    """The titles under the (key, name) `place` gives each, the groups in the order their first title comes."""
    found: dict[str, Group] = {}
    for title in titles:
        key, name = place(title)
        found.setdefault(key, Group(key, name, [])).titles.append(title)
    return list(found.values())


def _none_last(made: list[Group]) -> list[Group]:
    return sorted(made, key=lambda group: group.key == NONE)


def _by_date(titles: Sequence[TitleSummary]) -> list[Group]:
    def place(title: TitleSummary) -> tuple[str, str]:
        day = title.since
        return f"{day:%Y-%m}", f"{month_name(day.month).capitalize()} {day.year}"

    return _gathered(titles, place)  # the latest day comes first


def _by_score(titles: Sequence[TitleSummary]) -> list[Group]:
    def place(title: TitleSummary) -> tuple[str, str]:
        if title.score is None:
            return NONE, say("Без оценки", "No score")
        point = scores.point(title.score)
        return str(point), say(f"Оценка {point}", f"Score {point}")

    return _gathered(titles, place)  # the highest score comes first, those without one last


def _by_genre(titles: Sequence[TitleSummary], genre: str | None = None) -> list[Group]:
    """A title stands in every one of its genres."""
    names = merge(title.genres for title in titles)
    if genre is not None:
        names = [name for name in names if key_of(name) == key_of(genre)]
    made = [Group(key_of(name), name, []) for name in names]
    by_key = {group.key: group for group in made}
    bare: list[TitleSummary] = []
    for title in titles:
        if not title.genres:
            bare.append(title)
        for name in title.genres:
            if group := by_key.get(key_of(name)):
                group.titles.append(title)
    return made + ([Group(NONE, say("Без жанра", "No genre"), bare)] if bare and genre is None else [])


def _by_kind(titles: Sequence[TitleSummary]) -> list[Group]:
    order = [kind.value for kind in TitleKind]
    made = _gathered(titles, lambda title: (title.kind.value, str(KINDS[title.kind].plural)))
    return sorted(made, key=lambda group: order.index(group.key))


def _by_status(titles: Sequence[TitleSummary]) -> list[Group]:
    order = [status.value for status in ARCHIVE_ORDER]
    made = _gathered(titles, lambda title: (title.status.value, str(FILTER_WORDS[title.status])))
    return sorted(made, key=lambda group: order.index(group.key))


def _by_year(titles: Sequence[TitleSummary]) -> list[Group]:
    def place(title: TitleSummary) -> tuple[str, str]:
        if not title.year:
            return NONE, say("Год неизвестен", "Year unknown")
        if title.year >= FIRST_OWN_YEAR:
            return str(title.year), str(title.year)
        decade = title.year // 10 * 10
        return f"{decade}s", say(f"{decade}-е", f"{decade}s")

    made = _gathered(titles, place)
    return _none_last(sorted(made, key=lambda group: -int(group.key.rstrip("s")) if group.key != NONE else 0))


def _by_letter(titles: Sequence[TitleSummary]) -> list[Group]:
    """By the first letter or digit of the name: the signs before it are passed over, «Ё» is «Е»."""

    def place(title: TitleSummary) -> tuple[str, str]:
        first = next((sign for sign in title.name if sign.isalnum()), "")
        if not first:
            return NONE, "#"
        if not first.isalpha():
            return DIGITS, DIGITS_NAME
        letter = text_key(first)[:1]
        return letter.upper(), letter.upper()

    # by the code point: the digits, Latin, Cyrillic
    return _none_last(sorted(_gathered(titles, place), key=lambda group: text_key(group.key)))


_GROUPERS: dict[Grouping, Callable[[Sequence[TitleSummary]], list[Group]]] = {
    Grouping.DATE: _by_date,
    Grouping.SCORE: _by_score,
    Grouping.KIND: _by_kind,
    Grouping.STATUS: _by_status,
    Grouping.YEAR: _by_year,
    Grouping.NAME: _by_letter,
}
