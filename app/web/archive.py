"""The routes of the Архив: the page, the part under the search card, and a fold or an unfold of a group.

The Архив holds the titles with a final status («Посмотрел», «Прошёл», «Бросил»). The page asks the core once
(`list_titles` of those statuses, in the order of the grouping); the counts, the chips and the strip of groupings come
from those rows in `archive_filters`, the groups in `archive_groups` (spec 9.2c · 7). Everything lives in the address:
`group`, `kind`, `genre`, `status`, `q`, and `open` — the unfolded groups when they are not those of the rule. A group
folds by a hidden box and CSS; HTMX sends each change to `archive_fold`, which answers with the address of the page that
has these groups unfolded, so «‹ Архив» of a card opened from a row comes back to them (through the `Referer`). Every
answer of `/archive/results` also carries, out of band, the pieces of the search card and the links of the strip one by
one: the strip itself is never replaced, so it keeps its scroll."""

from collections.abc import Sequence
from dataclasses import replace
from typing import NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Query, Request, Response

from app.tracker.cards import titles_word
from app.tracker.core import LIST_SIZE
from app.tracker.models import ARCHIVE_STATUSES
from app.web import pages
from app.web.archive_filters import Filters, FilterView, reset, strip, view
from app.web.archive_groups import Group, Grouping, groups, open_values, order_of, unfolded
from app.web.filters import NOTHING_FITS, NOTHING_FOUND, Addresses, results_answer
from app.web.title_rows import Row, rows

ARCHIVE_EMPTY = "В архиве пока ничего нет. Сюда попадает просмотренное, пройденное и брошенное."

router = APIRouter()


class ShownGroup(NamedTuple):
    """A group as the page draws it: a card with its heading and, unfolded, its rows."""

    key: str
    name: str
    count: int
    word: str  # «тайтла»: after the count, for a screen reader
    open: bool
    rows: list[Row]


class Laid(NamedTuple):
    """The archive under the filters of an address: what the search found, counted, and its groups."""

    filters: Filters  # settled
    found: bool  # whether the search (or, without one, the archive) has a title at all
    counted: FilterView
    groups: list[Group]


def _address(request: Request, filters: Filters, *, route: str = "archive", opened: Sequence[str] = ()) -> str:
    params: list[tuple[str, str]] = [*filters.params().items(), *(("open", key) for key in opened)]
    base = str(request.app.url_path_for(route))
    return f"{base}?{urlencode(params)}" if params else base


def _addresses(request: Request) -> Addresses:
    """The addresses of the links of the panel, of the chips and of the strip: the page, and its results for HTMX. None
    keeps `open`: the groups are others after a press."""
    return Addresses(
        page=lambda changed: _address(request, changed),
        results=lambda changed: _address(request, changed, route="archive_results"),
    )


async def _laid(request: Request, filters: Filters) -> Laid:
    """The archive read once from the core and laid out."""
    found = await pages.tracker_of(request).list_titles(
        statuses=ARCHIVE_STATUSES, order=order_of(filters.group), query=filters.query or None
    )
    filters = filters.settled(found)
    counted = view(filters, found, _addresses(request))
    return Laid(filters, bool(found), counted, groups(counted.rows, filters.group, filters.genre))


def _shown_groups(request: Request, laid: Laid, asked: Sequence[str]) -> list[ShownGroup]:
    opened = unfolded(laid.groups, asked, searching=bool(laid.filters.query))
    # grouped by date the heading says the year; a title of several genres has one row, drawn in each of its groups
    drawn = {row.id: row for row in rows(request, laid.counted.rows, years=laid.filters.group != Grouping.DATE)}
    return [
        ShownGroup(
            group.key, group.name, len(group.titles), titles_word(len(group.titles)), group.key in opened,
            [drawn[title.id] for title in group.titles],
        )
        for group in laid.groups
    ]


async def _view(request: Request, filters: Filters, asked: Sequence[str] = ()) -> tuple[str, dict[str, object]]:
    """The address of the archive with this query and what the page and the part under the search card show: the pieces of
    the search card, the strip, the groups or the sentence that stands for them."""
    laid = await _laid(request, filters)
    filters = laid.filters
    empty = ""
    if not laid.groups:
        empty = NOTHING_FITS if laid.found else (NOTHING_FOUND if filters.query else ARCHIVE_EMPTY)
    return _address(request, filters), {
        "filters": laid.counted, "strip": strip(filters, _addresses(request)),
        "groups": _shown_groups(request, laid, asked), "size": LIST_SIZE, "query": filters.query,
        "fold_address": _address(request, filters, route="archive_fold"),
        "empty": empty, "searched": empty == NOTHING_FOUND, "archive_empty": empty == ARCHIVE_EMPTY,
        "reset_address": _address(request, reset(filters)),
        "reset_query_address": _address(request, replace(filters, query="")),
        "form_hidden": filters.params(with_query=False),
    }


@router.get("/archive", name="archive")
@pages.guarded
async def show_archive(
    request: Request, group: str = "", kind: str = "", genre: str = "", status: str = "", q: str = "",
    opened: list[str] = Query(default=[], alias="open"),
) -> Response:
    _, shown = await _view(request, Filters.parse(group, kind, genre, status, q), opened)
    return await pages.page(
        request, "archive.html", current=str(request.app.url_path_for("archive")),
        results_address=str(request.app.url_path_for("archive_results")),
        form_address=str(request.app.url_path_for("archive")), **shown,
    )


@router.get("/archive/results", name="archive_results")
@pages.guarded
async def results(
    request: Request, group: str = "", kind: str = "", genre: str = "", status: str = "", q: str = ""
) -> Response:
    """The part of the page under the strip, for the search as the letters come and for a press on a grouping, a filter or
    a chip: the groups unfolded by the rule, with the pieces of the search card and the links of the strip out of band
    (`oob`)."""
    filters = Filters.parse(group, kind, genre, status, q)

    async def with_pieces() -> tuple[str, dict[str, object]]:
        address, shown = await _view(request, filters)
        return address, {**shown, "oob": True}

    return await results_answer(request, "archive_results.html", _address(request, filters), with_pieces)


@router.post("/archive/fold", name="archive_fold")
@pages.guarded
async def fold(
    request: Request, group: str = "", kind: str = "", genre: str = "", status: str = "", q: str = "",
    ticked: list[str] = Form(default=[], alias="open"),
) -> Response:
    """A fold or an unfold of a group: `open` are the groups unfolded now. Nothing is stored and nothing drawn: the
    answer tells the browser the address of the page. A `200`: HTMX reads no header of a `204`."""
    laid = await _laid(request, Filters.parse(group, kind, genre, status, q))
    opened = open_values(laid.groups, ticked, searching=bool(laid.filters.query))
    return Response(status_code=200, headers={"HX-Replace-Url": _address(request, laid.filters, opened=opened)})
