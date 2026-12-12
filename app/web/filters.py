"""What the Список and the Архив share about their filters: a value read from the address, the search card with its counted links and chips, the answer under the search.

Both pages have the same search card (spec 9.2c · 4, 2.3–2.5; `search_card.html`): the filter icon with its badge, the
line of the chosen, the panel of rows of links. Each page has its own `Filters` (the fields are not the same), counts
them in a module of its own (`list_filters`, `archive_filters`) and gives the card a `FilterCard`."""

from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple, TypeVar

from fastapi import Request, Response
from fastapi.responses import RedirectResponse

from app.tracker.core import ListOrder
from app.web import pages
from app.web.title_rows import Link

NOTHING_FITS = "Под этот фильтр ничего не подходит"
NOTHING_FOUND = "Ничего не нашлось по запросу"
ALL_WORD = "Все"  # the first link of a row of filters: the row lets every title through
ICON_WORD = "Фильтры"  # the accessible name of the filter icon

Choice = TypeVar("Choice", bound=Enum)
Filters = TypeVar("Filters")  # the filters of a page: each page has its own class


def parse_choice(
    choices: type[Choice], raw: str, *, allowed: Collection[Choice] | None = None, default: Choice | None = None
) -> Choice | None:
    """The member of `choices` the address names. A value nobody knows, an empty one and one outside `allowed` count as
    none: `default` (nothing, if none is given)."""
    try:
        chosen = choices(raw)
    except ValueError:
        return default
    return chosen if allowed is None or chosen in allowed else default


def order_choices(orders: Sequence[tuple[str, ListOrder]]) -> tuple[ListOrder, ...]:
    """The orders a page's row of order links offers (`(label, order)`): what its address may name."""
    return tuple(order for _, order in orders)


@dataclass(frozen=True)
class Addresses:
    """How a page writes its addresses: `page` — the page with these filters, `results` — the part HTMX asks for."""

    page: Callable[[Filters], str]
    results: Callable[[Filters], str]


@dataclass(frozen=True)
class Chip:
    """A chip of the line of the chosen: the label of the chosen link and the page with that row reset."""

    label: str
    address: str
    fetch: str  # the same for HTMX: the results


class FilterRow(NamedTuple):
    """A row of links of the panel: its name for a screen reader, the links, the small heading over it."""

    label: str
    links: list[Link]
    heading: str = ""  # empty: the label


class FilterCard:
    """What the search card reads from the counted filters of a page: the chips and the rows of the panel, which the
    page's own class holds, the badge and the name of the filter icon."""

    chips: list[Chip]  # in the order of the rows; empty: nothing chosen

    @property
    def panel(self) -> tuple[FilterRow, ...]:
        """The rows of links of the panel, top to bottom."""
        raise NotImplementedError

    @property
    def badge(self) -> int:
        """The number of the chosen rows, on the filter icon."""
        return len(self.chips)

    @property
    def icon_label(self) -> str:
        """«Фильтры», «Фильтры, выбрано 2»."""
        return f"{ICON_WORD}, выбрано {self.badge}" if self.badge else ICON_WORD


def counted_link(addresses: Addresses, label: str, target: Filters, current: bool, count: int | None = None) -> Link:
    """A link of the panel to the page with the filters `target`: a plain address and the one HTMX asks for."""
    return Link(label, addresses.page(target), current, count, addresses.results(target))


def seen(links: list[Link]) -> list[Link]:
    """The links of a row that are shown: the «Все» (the first), the chosen one and those with titles behind them."""
    return [link for number, link in enumerate(links) if number == 0 or link.current or link.count]


async def results_answer(
    request: Request, template: str, page_address: str, view: Callable[[], Awaitable[tuple[str, Mapping[str, object]]]]
) -> Response:
    """The part of the page under the search field, for the search as the letters come. Without HTMX it is the page
    (`page_address`: 303). The view gives the address of the page with this query and what the template shows; the
    address goes to the browser (`HX-Push-Url`), so «Назад» and a bookmark keep the query."""
    if not pages.is_htmx(request):
        return RedirectResponse(page_address, status_code=303)
    address, shown = await view()
    response = pages.fragment(request, template, **shown)
    response.headers["HX-Push-Url"] = address
    return response
