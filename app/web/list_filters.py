"""The filters of the Список counted from one asking of the core: the address, the rows of links with their counts, the chips of the chosen, the badge and the rows to show.

The page asks the core once for every title its search finds, of every kind and status (`list_titles(query=…,
order=…)`); everything here compares the kinds, the statuses and «Вышло» (`TitleSummary.released`) of those rows in
Python (spec 9.2c · 4, section 3). A link of the rows Тип, Статус and Выход counts the titles the list would show if it
were pressed, with the other two rows as they are chosen; a link with 0 is not shown, unless it is chosen or it is the
«Все» of its row. A chosen link leads back to «Все» of its
row (the order to «Сначала новые»). Pure: no request, no core call; the page gives the addresses (`Addresses`)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from app.tracker.cards import FILTER_WORDS
from app.tracker.core import ListOrder, TitleSummary
from app.tracker.kinds import KINDS
from app.tracker.models import ARCHIVE_STATUSES, TitleKind, TitleStatus
from app.web.filters import order_choices, parse_choice
from app.web.title_rows import Link, clean_query

ALL_STATUSES = "all"  # the value of `status` for the whole list, the archive included
ALL_WORD = "Все"  # the first link of the rows Тип, Статус and Выход: any kind, every status out of the archive, out or not
WHOLE_LIST = "Весь список"
OUT_VALUES = {"yes": True, "no": False}  # the value of `out` in the address: «Вышло», «Не вышло»
OUT_WORDS = {True: "Вышло", False: "Не вышло"}
# the order of the list; the first is the default
ORDERS = (("Сначала новые", ListOrder.ADDED), ("По названию", ListOrder.NAME), ("По выходу", ListOrder.RELEASE))
ICON_WORD = "Фильтры"  # the accessible name of the filter icon


@dataclass(frozen=True)
class Filters:
    """What the address asks of the list. `status` is None (no archive), `ALL_STATUSES` or the value of a status; `out`
    None (either), True («Вышло») or False («Не вышло»)."""

    kind: TitleKind | None = None
    status: str | None = None
    order: ListOrder = ListOrder.ADDED
    query: str = ""
    out: bool | None = None

    @staticmethod
    def parse(kind: str = "", status: str = "", order: str = "", q: str = "", out: str = "") -> "Filters":
        """The filters of an address; a value nobody knows counts as none."""
        chosen = parse_choice(TitleStatus, status)
        chosen_status = ALL_STATUSES if status == ALL_STATUSES else (None if chosen is None else chosen.value)
        # the order of the archive («По оценке», «Сначала недавние») is no order of the list: it counts as none
        chosen_order = parse_choice(ListOrder, order, allowed=order_choices(ORDERS), default=ListOrder.ADDED)
        return Filters(parse_choice(TitleKind, kind), chosen_status, chosen_order, clean_query(q), OUT_VALUES.get(out))

    def params(self, *, with_query: bool = True) -> dict[str, str]:
        """What stands in the address: only what differs from the default."""
        shown: dict[str, str] = {}
        if self.kind is not None:
            shown["kind"] = self.kind.value
        if self.status is not None:
            shown["status"] = self.status
        if self.out is not None:
            shown["out"] = next(value for value, out in OUT_VALUES.items() if out == self.out)
        if self.order != ListOrder.ADDED:
            shown["order"] = self.order.value
        if with_query and self.query:
            shown["q"] = self.query
        return shown

    def keeps(self, title: TitleSummary) -> bool:
        """Whether the list shows this title under these filters (the search has already chosen it)."""
        return _kind_fits(self.kind, title) and _status_fits(self.status, title) and _out_fits(self.out, title)


def _kind_fits(kind: TitleKind | None, title: TitleSummary) -> bool:
    return kind is None or title.kind == kind


def _out_fits(out: bool | None, title: TitleSummary) -> bool:
    return out is None or title.released == out


def _status_fits(status: str | None, title: TitleSummary) -> bool:
    if status is None:
        return title.status not in ARCHIVE_STATUSES
    return status == ALL_STATUSES or title.status.value == status


@dataclass(frozen=True)
class Addresses:
    """How the page writes its addresses: `page` — the list with these filters, `results` — the part HTMX asks for."""

    page: Callable[[Filters], str]
    results: Callable[[Filters], str]


@dataclass(frozen=True)
class Chip:
    """A chip of the line of the chosen: the label of the chosen link and the list with that row reset."""

    label: str
    address: str
    fetch: str  # the same for HTMX: the results


@dataclass(frozen=True)
class FilterView:
    """What the search card shows and which rows the list shows."""

    kinds: list[Link]
    statuses: list[Link]
    outs: list[Link]
    orders: list[Link]
    chips: list[Chip]  # in the order Тип, Статус, Выход, the order; empty: nothing chosen
    rows: list[TitleSummary]  # the found titles these filters keep, in the order of the core

    @property
    def badge(self) -> int:
        """The number of the chosen rows, on the filter icon."""
        return len(self.chips)

    @property
    def icon_label(self) -> str:
        """«Фильтры», «Фильтры, выбрано 2»."""
        return f"{ICON_WORD}, выбрано {self.badge}" if self.badge else ICON_WORD


def view(filters: Filters, found: Sequence[TitleSummary], addresses: Addresses) -> FilterView:
    """The rows of links, the chips and the rows to show, from the titles the search found (`found`: every kind and
    status, in the chosen order)."""

    def link(label: str, changed: Filters, current: bool, reset: Filters, count: int | None = None) -> Link:
        target = reset if current else changed
        return Link(label, addresses.page(target), current, count, addresses.results(target))

    no_kind, no_status, first_order = replace(filters, kind=None), replace(filters, status=None), replace(filters, order=ORDERS[0][1])
    no_out = replace(filters, out=None)

    def count(changed: Filters) -> int:
        return sum(1 for t in found if changed.keeps(t))

    def kind_count(kind: TitleKind | None) -> int:
        return count(replace(filters, kind=kind))

    def status_count(status: str | None) -> int:
        return count(replace(filters, status=status))

    kinds = [link(ALL_WORD, no_kind, filters.kind is None, no_kind, kind_count(None))]
    kinds += [
        link(KINDS[k].plural, replace(filters, kind=k), filters.kind == k, no_kind, kind_count(k)) for k in TitleKind
    ]
    statuses = [link(ALL_WORD, no_status, filters.status is None, no_status, status_count(None))]
    statuses += [
        link(FILTER_WORDS[s], replace(filters, status=s.value), filters.status == s.value, no_status, status_count(s.value))
        for s in TitleStatus
    ]
    statuses.append(link(
        WHOLE_LIST, replace(filters, status=ALL_STATUSES), filters.status == ALL_STATUSES, no_status,
        status_count(ALL_STATUSES),
    ))
    outs = [link(ALL_WORD, no_out, filters.out is None, no_out, count(no_out))]
    outs += [
        link(word, replace(filters, out=out), filters.out == out, no_out, count(replace(filters, out=out)))
        for out, word in OUT_WORDS.items()
    ]
    orders = [link(label, replace(filters, order=order), filters.order == order, first_order) for label, order in ORDERS]
    return FilterView(
        _seen(kinds), _seen(statuses), _seen(outs), orders, _chips(filters, addresses),
        [t for t in found if filters.keeps(t)],
    )


def _seen(links: list[Link]) -> list[Link]:
    """The links of a row that are shown: the «Все» (the first), the chosen one and those with titles behind them."""
    return [link for number, link in enumerate(links) if number == 0 or link.current or link.count]


def _chips(filters: Filters, addresses: Addresses) -> list[Chip]:
    def chip(label: str, reset: Filters) -> Chip:
        return Chip(label, addresses.page(reset), addresses.results(reset))

    chips = []
    if filters.kind is not None:
        chips.append(chip(KINDS[filters.kind].plural, replace(filters, kind=None)))
    if filters.status is not None:
        label = WHOLE_LIST if filters.status == ALL_STATUSES else FILTER_WORDS[TitleStatus(filters.status)]
        chips.append(chip(label, replace(filters, status=None)))
    if filters.out is not None:
        chips.append(chip(OUT_WORDS[filters.out], replace(filters, out=None)))
    if filters.order != ORDERS[0][1]:
        label = next(word for word, order in ORDERS if order == filters.order)
        chips.append(chip(label, replace(filters, order=ORDERS[0][1])))
    return chips


def reset(filters: Filters, found: Sequence[TitleSummary]) -> Filters:
    """«Сбросить фильтры»: every row at «Все», the search and the order kept. When the search found only titles in the
    archive, «Все» would show nothing again: then «Весь список»."""
    cleared = Filters(order=filters.order, query=filters.query)
    if any(cleared.keeps(t) for t in found):
        return cleared
    return replace(cleared, status=ALL_STATUSES)
