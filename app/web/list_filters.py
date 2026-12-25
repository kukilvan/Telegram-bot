"""The filters of the Список counted from one asking of the core: the address, the rows of links with their counts, the chips of the chosen, the badge and the rows to show.

The page asks the core once for every title its search finds, of every kind and status (`list_titles(query=…,
order=…)`); everything here compares the kinds, the statuses and «Вышло» (`TitleSummary.released`) of those rows in
Python (spec 9.2c · 4, section 3). A link of the rows Тип, Статус, Выход and «Вишлист Steam» counts the titles the list
would show if it were pressed, with the other rows as they are chosen; a link with 0 is not shown, unless it is chosen or it is the
«Все» of its row. A chosen link leads back to «Все» of its row (the order to «Сначала новые»). The row «Вишлист Steam»
(«Все» and «Нет в вишлисте Steam», `wishlist=no`; spec 7 of stage 6.6) is shown only while its second link would be:
without a profile nothing can be wished and there is no row. Pure: no request, no core call; the page gives the addresses (`Addresses`). What the Архив does the same way is in `filters`."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.language import Phrase, say
from app.tracker.cards import FILTER_WORDS
from app.tracker.core import ListOrder, TitleSummary
from app.tracker.kinds import KINDS
from app.tracker.models import ARCHIVE_STATUSES, TitleKind, TitleStatus
from app.web.filters import (
    ALL_WORD, Addresses, Chip, FilterCard, FilterRow, counted_link, parse_choice, seen,
)
from app.web.title_rows import Link, clean_query

ALL_STATUSES = "all"  # the value of `status` for the whole list, the archive included
WHOLE_LIST = Phrase("Весь список", "Whole list")
OUT_VALUES = {"yes": True, "no": False}  # the value of `out` in the address: «Вышло», «Не вышло»
OUT_WORDS = {True: Phrase("Вышло", "Released"), False: Phrase("Не вышло", "Not released")}
NOT_WISHED = "no"  # the value of `wishlist` in the address: the games that can be wished (`TitleSummary.can_wish`)
NOT_WISHED_WORD = Phrase("Нет в вишлисте Steam", "Not on the Steam wishlist")
ORDERS = (ListOrder.ADDED, ListOrder.NAME, ListOrder.RELEASE)  # the orders of the list; the first is the default
ORDER_WORDS = {
    ListOrder.ADDED: Phrase("Сначала новые", "Newest first"), ListOrder.NAME: Phrase("По названию", "By name"),
    ListOrder.RELEASE: Phrase("По выходу", "By release"),
}


@dataclass(frozen=True)
class Filters:
    """What the address asks of the list. `status` is None (no archive), `ALL_STATUSES` or the value of a status; `out`
    None (either), True («Вышло») or False («Не вышло»); `not_wished` — only the games that can be wished in Steam."""

    kind: TitleKind | None = None
    status: str | None = None
    order: ListOrder = ListOrder.ADDED
    query: str = ""
    out: bool | None = None
    not_wished: bool = False

    @staticmethod
    def parse(
        kind: str = "", status: str = "", order: str = "", q: str = "", out: str = "", wishlist: str = ""
    ) -> "Filters":
        """The filters of an address; a value nobody knows counts as none."""
        chosen = parse_choice(TitleStatus, status)
        chosen_status = ALL_STATUSES if status == ALL_STATUSES else (None if chosen is None else chosen.value)
        # the order of the archive («По оценке», «Сначала недавние») is no order of the list: it counts as none
        chosen_order = parse_choice(ListOrder, order, allowed=ORDERS, default=ListOrder.ADDED)
        return Filters(
            parse_choice(TitleKind, kind), chosen_status, chosen_order, clean_query(q), OUT_VALUES.get(out),
            wishlist == NOT_WISHED,
        )

    def params(self, *, with_query: bool = True) -> dict[str, str]:
        """What stands in the address: only what differs from the default."""
        shown: dict[str, str] = {}
        if self.kind is not None:
            shown["kind"] = self.kind.value
        if self.status is not None:
            shown["status"] = self.status
        if self.out is not None:
            shown["out"] = next(value for value, out in OUT_VALUES.items() if out == self.out)
        if self.not_wished:
            shown["wishlist"] = NOT_WISHED
        if self.order != ListOrder.ADDED:
            shown["order"] = self.order.value
        if with_query and self.query:
            shown["q"] = self.query
        return shown

    def keeps(self, title: TitleSummary) -> bool:
        """Whether the list shows this title under these filters (the search has already chosen it)."""
        return (
            _kind_fits(self.kind, title) and _status_fits(self.status, title) and _out_fits(self.out, title)
            and (title.can_wish or not self.not_wished)
        )


def _kind_fits(kind: TitleKind | None, title: TitleSummary) -> bool:
    return kind is None or title.kind == kind


def _out_fits(out: bool | None, title: TitleSummary) -> bool:
    return out is None or title.released == out


def _status_fits(status: str | None, title: TitleSummary) -> bool:
    if status is None:
        return title.status not in ARCHIVE_STATUSES
    return status == ALL_STATUSES or title.status.value == status


@dataclass(frozen=True)
class FilterView(FilterCard):
    """What the search card shows and which rows the list shows."""

    kinds: list[Link]
    statuses: list[Link]
    outs: list[Link]
    wishlists: list[Link]  # «Вишлист Steam»; empty: no such row
    orders: list[Link]
    chips: list[Chip]  # in the order Тип, Статус, Выход, Вишлист Steam, the order; empty: nothing chosen
    rows: list[TitleSummary]  # the found titles these filters keep, in the order of the core

    @property
    def panel(self) -> tuple[FilterRow, ...]:
        wishlist = (FilterRow(say("Вишлист Steam", "Steam wishlist"), self.wishlists),) if self.wishlists else ()
        return (
            FilterRow(say("Тип", "Type"), self.kinds), FilterRow(say("Статус", "Status"), self.statuses),
            FilterRow(say("Выход", "Release"), self.outs), *wishlist,
            FilterRow(say("Порядок", "Order"), self.orders, say("Сортировка", "Sort")),
        )


def view(filters: Filters, found: Sequence[TitleSummary], addresses: Addresses) -> FilterView:
    """The rows of links, the chips and the rows to show, from the titles the search found (`found`: every kind and
    status, in the chosen order)."""

    def link(label: str, changed: Filters, current: bool, reset: Filters, count: int | None = None) -> Link:
        return counted_link(addresses, label, reset if current else changed, current, count)

    no_kind, no_status, first_order = replace(filters, kind=None), replace(filters, status=None), replace(filters, order=ORDERS[0])
    no_out, any_wish = replace(filters, out=None), replace(filters, not_wished=False)
    only_unwished = replace(filters, not_wished=True)

    def count(changed: Filters) -> int:
        return sum(1 for t in found if changed.keeps(t))

    def kind_count(kind: TitleKind | None) -> int:
        return count(replace(filters, kind=kind))

    def status_count(status: str | None) -> int:
        return count(replace(filters, status=status))

    kinds = [link(str(ALL_WORD), no_kind, filters.kind is None, no_kind, kind_count(None))]
    kinds += [
        link(str(KINDS[k].plural), replace(filters, kind=k), filters.kind == k, no_kind, kind_count(k)) for k in TitleKind
    ]
    statuses = [link(str(ALL_WORD), no_status, filters.status is None, no_status, status_count(None))]
    statuses += [
        link(str(FILTER_WORDS[s]), replace(filters, status=s.value), filters.status == s.value, no_status, status_count(s.value))
        for s in TitleStatus
    ]
    statuses.append(link(
        str(WHOLE_LIST), replace(filters, status=ALL_STATUSES), filters.status == ALL_STATUSES, no_status,
        status_count(ALL_STATUSES),
    ))
    outs = [link(str(ALL_WORD), no_out, filters.out is None, no_out, count(no_out))]
    outs += [
        link(str(word), replace(filters, out=out), filters.out == out, no_out, count(replace(filters, out=out)))
        for out, word in OUT_WORDS.items()
    ]
    wishlists = []
    if filters.not_wished or count(only_unwished):  # without a profile, or with every game in the wishlist: no row
        wishlists = [
            link(str(ALL_WORD), any_wish, not filters.not_wished, any_wish, count(any_wish)),
            link(str(NOT_WISHED_WORD), only_unwished, filters.not_wished, any_wish, count(only_unwished)),
        ]
    orders = [
        link(str(ORDER_WORDS[order]), replace(filters, order=order), filters.order == order, first_order)
        for order in ORDERS
    ]
    return FilterView(
        seen(kinds), seen(statuses), seen(outs), wishlists, orders, _chips(filters, addresses),
        [t for t in found if filters.keeps(t)],
    )


def _chips(filters: Filters, addresses: Addresses) -> list[Chip]:
    def chip(label: str, reset: Filters) -> Chip:
        return Chip(label, addresses.page(reset), addresses.results(reset))

    chips = []
    if filters.kind is not None:
        chips.append(chip(str(KINDS[filters.kind].plural), replace(filters, kind=None)))
    if filters.status is not None:
        label = str(WHOLE_LIST) if filters.status == ALL_STATUSES else str(FILTER_WORDS[TitleStatus(filters.status)])
        chips.append(chip(label, replace(filters, status=None)))
    if filters.out is not None:
        chips.append(chip(str(OUT_WORDS[filters.out]), replace(filters, out=None)))
    if filters.not_wished:
        chips.append(chip(str(NOT_WISHED_WORD), replace(filters, not_wished=False)))
    if filters.order != ORDERS[0]:
        chips.append(chip(str(ORDER_WORDS[filters.order]), replace(filters, order=ORDERS[0])))
    return chips


def reset(filters: Filters, found: Sequence[TitleSummary]) -> Filters:
    """«Сбросить фильтры»: every row at «Все», the search and the order kept. When the search found only titles in the
    archive, «Все» would show nothing again: then «Весь список»."""
    cleared = Filters(order=filters.order, query=filters.query)
    if any(cleared.keeps(t) for t in found):
        return cleared
    return replace(cleared, status=ALL_STATUSES)
