"""The filters of the Архив counted from one asking of the core: the address, the rows Тип, Жанр and Статус with their counts, the chips of the chosen, the links of the strip of groupings.

The page asks the core once for every title of the archive its search finds; everything here compares the kinds, the
merged genres (`TitleSummary.genres`) and the statuses of those rows in Python (spec 9.2c · 7, section 3), by the rules of
the Список (`list_filters`): a link counts what a press would show with the other rows as they are chosen, a zero link is
hidden unless it is chosen or «Все», a chosen link leads back to «Все». A title counts under each of its genres. The
grouping stands in the address too, but is no filter: it has no chip and does not count in the badge. Pure: no request, no
core call; the page gives the addresses (`Addresses`)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import NamedTuple

from app.language import say
from app.tracker.cards import FILTER_WORDS
from app.tracker.core import TitleSummary
from app.tracker.genres import chosen_key, counts_as, key_of, label, merge
from app.tracker.kinds import KINDS
from app.tracker.models import ARCHIVE_STATUSES, TitleKind, TitleStatus
from app.web.archive_groups import ARCHIVE_ORDER, GROUPING_WORDS, Grouping
from app.web.filters import ALL_WORD, Addresses, Chip, FilterCard, FilterRow, counted_link, parse_choice, seen
from app.web.title_rows import Link, clean_query

SEEN_ON_A_PHONE = 3  # the chips of the strip a phone shows without scrolling


@dataclass(frozen=True)
class Filters:
    """What the address asks of the archive."""

    group: Grouping = Grouping.DATE
    kind: TitleKind | None = None
    genre: str | None = None  # as the address has it, until `settled` names it as the row of genres does
    status: TitleStatus | None = None
    query: str = ""

    @staticmethod
    def parse(group: str = "", kind: str = "", genre: str = "", status: str = "", q: str = "") -> "Filters":
        """The filters of an address; a value nobody knows counts as none."""
        return Filters(
            parse_choice(Grouping, group, default=Grouping.DATE), parse_choice(TitleKind, kind), genre.strip() or None,
            parse_choice(TitleStatus, status, allowed=ARCHIVE_STATUSES), clean_query(q),
        )

    def params(self, *, with_query: bool = True) -> dict[str, str]:
        """What stands in the address: only what differs from the default."""
        shown: dict[str, str] = {}
        if self.group != Grouping.DATE:
            shown["group"] = self.group.value
        if self.kind is not None:
            shown["kind"] = self.kind.value
        if self.genre is not None:
            shown["genre"] = self.genre
        if self.status is not None:
            shown["status"] = self.status.value
        if with_query and self.query:
            shown["q"] = self.query
        return shown

    def settled(self, found: Sequence[TitleSummary]) -> "Filters":
        """The same filters with the genre named as the row of genres names it: an old bookmark («Экшен», «экшен») is
        read through the table. A genre the archive no longer has is no filter; under a search, which may have left out
        the titles of the genre, it stays chosen."""
        if self.genre is None:
            return self
        wanted = chosen_key(self.genre)
        named = next((name for name in merge(t.genres for t in found) if key_of(name) == wanted), None)
        if named is None and self.query:
            named = label([counts_as(self.genre)[0]])
        return replace(self, genre=named)

    def keeps(self, title: TitleSummary) -> bool:
        """Whether the archive shows this title under these filters (the search has already chosen it)."""
        return (
            (self.kind is None or title.kind == self.kind)
            and (self.genre is None or key_of(self.genre) in {key_of(name) for name in title.genres})
            and (self.status is None or title.status == self.status)
        )


class GroupingChip(NamedTuple):
    """A chip of the strip of groupings; its `value` names its place on the page (`group-<value>`)."""

    value: str
    link: Link


@dataclass(frozen=True)
class FilterView(FilterCard):
    """What the search card shows and which rows the archive shows."""

    kinds: list[Link]
    genres: list[Link]
    statuses: list[Link]
    chips: list[Chip]  # in the order Тип, Жанр, Статус; empty: nothing chosen
    rows: list[TitleSummary]  # the found titles these filters keep, in the order of the core

    @property
    def panel(self) -> tuple[FilterRow, ...]:
        return (
            FilterRow(say("Тип", "Type"), self.kinds), FilterRow(say("Жанр", "Genre"), self.genres),
            FilterRow(say("Статус", "Status"), self.statuses),
        )


def view(filters: Filters, found: Sequence[TitleSummary], addresses: Addresses) -> FilterView:
    """The rows of links, the chips and the rows to show, from the titles of the archive the search found. `filters` are
    `settled`."""

    def row(words: Sequence[tuple[str, Filters]], cleared: Filters) -> list[Link]:
        """«Все» (`cleared`), then a link per word; the chosen one leads back to «Все»."""
        links = []
        for word, changed in ((str(ALL_WORD), cleared), *words):
            current = changed == filters
            count = sum(1 for title in found if changed.keeps(title))
            links.append(counted_link(addresses, word, cleared if current else changed, current, count))
        return seen(links)

    genres = merge(title.genres for title in found)
    if filters.genre is not None and filters.genre not in genres:
        genres = sorted([*genres, filters.genre], key=str.casefold)
    return FilterView(
        kinds=row([(str(KINDS[kind].plural), replace(filters, kind=kind)) for kind in TitleKind], replace(filters, kind=None)),
        genres=row([(name, replace(filters, genre=name)) for name in genres], replace(filters, genre=None)),
        statuses=row([(str(FILTER_WORDS[s]), replace(filters, status=s)) for s in ARCHIVE_ORDER], replace(filters, status=None)),
        chips=_chips(filters, addresses),
        rows=[title for title in found if filters.keeps(title)],
    )


def _chips(filters: Filters, addresses: Addresses) -> list[Chip]:
    chosen: list[tuple[str, Filters]] = []
    if filters.kind is not None:
        chosen.append((str(KINDS[filters.kind].plural), replace(filters, kind=None)))
    if filters.genre is not None:
        chosen.append((filters.genre, replace(filters, genre=None)))
    if filters.status is not None:
        chosen.append((str(FILTER_WORDS[filters.status]), replace(filters, status=None)))
    return [Chip(word, addresses.page(cleared), addresses.results(cleared)) for word, cleared in chosen]


def strip(filters: Filters, addresses: Addresses) -> list[GroupingChip]:
    """The chips of the groupings, with the filters and the search kept. A chosen one a phone would not show without
    scrolling stands first."""
    order = list(Grouping)
    if order.index(filters.group) >= SEEN_ON_A_PHONE:
        order.sort(key=lambda grouping: grouping != filters.group)
    return [
        GroupingChip(g.value, counted_link(addresses, str(GROUPING_WORDS[g]), replace(filters, group=g), g == filters.group))
        for g in order
    ]


def reset(filters: Filters) -> Filters:
    """«Сбросить фильтры»: every row at «Все», the search and the grouping kept."""
    return Filters(group=filters.group, query=filters.query)
