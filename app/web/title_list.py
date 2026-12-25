"""The routes of the Список: the page, the part under the search field, the mode of choosing, the question and the deletion of several titles.

The page asks the core once (`list_titles(query=…, order=…)`); the rows, the counts of the filters, the chips of the
chosen and the badge come from those rows in `list_filters` (spec 9.2c · 4, section 3). The filters live in the address
(`kind`, `status`, `out`, `wishlist`, `order`, and `q` for the search); a value nobody knows counts as none. The mode of choosing is
`select=1`, reached from the menu «⋯». Every answer of `/list/results` also carries, out of band, the pieces of the search
card that follow the rows: the chips of the chosen, the panel, the filter icon, the hidden fields of the search and «⋯»
(3.5). The deletion comes after a question on the page."""

import logging
from collections.abc import Awaitable, Sequence
from dataclasses import replace
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request, Response

from app.language import Phrase, counted, say
from app.tracker.cards import titles_word
from app.tracker.core import LIST_SIZE, UnknownTitle
from app.web import pages
from app.web.filters import NOTHING_FITS, NOTHING_FOUND, Addresses, results_answer
from app.web.list_filters import Filters, reset, view
from app.web.title_rows import rows

MAX_NAMES = 10  # the names a question or a line names; the rest is «и ещё N»
SELECT = "1"  # the value of `select`

EMPTY_LIST = Phrase("В списке пока ничего нет.", "The list is empty so far.")
ALL_GONE = Phrase("Этих тайтлов уже нет в списке", "These titles are not in the list anymore")

router = APIRouter()


def _address(request: Request, filters: Filters, *, select: bool = False, route: str = "list") -> str:
    params = filters.params()
    if select:
        params["select"] = SELECT
    base = str(request.app.url_path_for(route))
    return f"{base}?{urlencode(params)}" if params else base


def _addresses(request: Request) -> Addresses:
    """The addresses of the links of the panel and of the chips: the page, and its results for HTMX. A press leaves the
    mode of choosing (what was ticked would not fit the new rows)."""
    return Addresses(
        page=lambda changed: _address(request, changed), results=lambda changed: _address(request, changed, route="list_results")
    )


def _ids(raw: Sequence[str]) -> list[int]:
    """The numbers of a request, each once, in the order given; whatever is not a number of ours is left out."""
    found: list[int] = []
    for text in raw:
        text = text.strip()
        if text.isascii() and text.isdigit() and len(text) <= pages.MAX_ID_DIGITS and int(text) not in found:
            found.append(int(text))
    return found


def _quoted(names: Sequence[str], room: int | None = None) -> str:
    """«Дюна», «Пацаны» и ещё 2: up to `MAX_NAMES` names and, when a `room` (in letters) is given, as many as fit."""
    shown: list[str] = []
    used = 0
    for name in names[:MAX_NAMES]:
        if room is not None and len(name) > room - 2:
            name = name[: max(room - 3, 1)] + "…"
        piece = say(f"«{name}»", f"“{name}”")
        if room is not None and shown and used + len(piece) + 2 > room:
            break
        shown.append(piece)
        used += len(piece) + 2
    text = ", ".join(shown)
    rest = len(names) - len(shown)
    return say(f"{text} и ещё {rest}", f"{text} and {rest} more") if rest else text


def _bar(request: Request, filters: Filters, count: int, *, initial: bool = False) -> dict[str, object]:
    """The strip under the rows in the mode of choosing: the button with the number, and «Отмена»."""
    return {
        "count": count,
        "initial": initial,
        "confirm_address": str(request.app.url_path_for("list_confirm")),
        "cancel_address": _address(request, filters),
    }


async def _view(
    request: Request, filters: Filters, selecting: bool, ticked: frozenset[int] = frozenset()
) -> tuple[str, dict[str, object]]:
    """The address of the list with this query and what the page and the part under the search field show: the search
    card's pieces, the rows or the sentence that stands for them. `ticked` are the rows ticked before the search changed
    the rows: those still among the rows stay ticked."""
    found = await pages.tracker_of(request).list_titles(order=filters.order, query=filters.query or None)
    chosen = view(filters, found, _addresses(request))
    titles = chosen.rows
    empty, searched, empty_is_list = "", False, False
    if not titles:
        if filters.query and not found:
            empty, searched = str(NOTHING_FOUND), True
        elif found:
            empty = str(NOTHING_FITS)
        else:
            empty, empty_is_list = str(EMPTY_LIST), True
    address = _address(request, filters, select=selecting)  # the mode is kept even when this search finds nothing
    hidden_of_form = {**filters.params(with_query=False), **({"select": SELECT} if selecting else {})}
    selecting = selecting and bool(titles)
    shown_ticked = frozenset(t.id for t in titles if t.id in ticked)  # a row the search took away loses its tick
    return address, {
        "filters": chosen, "rows": rows(request, titles), "size": LIST_SIZE,
        "empty": empty, "empty_is_list": empty_is_list, "searched": searched, "query": filters.query,
        "search_address": str(request.app.url_path_for("search")),
        "reset_address": _address(request, reset(filters, found)),
        "reset_query_address": _address(request, replace(filters, query="")),
        "selecting": selecting, "select_address": _address(request, filters, select=True),
        "selection_address": str(request.app.url_path_for("list_selection")), "hidden": filters.params(),
        "form_hidden": hidden_of_form, "ticked": shown_ticked,
        "bar": _bar(request, filters, len(shown_ticked), initial=True),
    }


@router.get("/list", name="list")
@pages.guarded
async def show_list(
    request: Request, kind: str = "", status: str = "", order: str = "", q: str = "", out: str = "", select: str = "",
    wishlist: str = "",
) -> Response:
    filters = Filters.parse(kind, status, order, q, out, wishlist)
    selecting = select == SELECT
    _, shown = await _view(request, filters, selecting)
    return await pages.page(
        request, "title_list.html", current=str(request.app.url_path_for("list")),
        results_address=str(request.app.url_path_for("list_results")), form_address=str(request.app.url_path_for("list")),
        **shown,
    )


@router.get("/list/results", name="list_results")
@pages.guarded
async def results(
    request: Request, kind: str = "", status: str = "", order: str = "", q: str = "", out: str = "", select: str = "",
    wishlist: str = "",
) -> Response:
    """The part of the page under the search card, for the search as the letters come and for a press on a filter or a
    chip; the pieces of the search card come with it out of band (`oob`). In the mode of choosing the request carries the
    numbers of the ticked rows (`id`, only those): the ones still among the rows found stay ticked, and the strip counts
    them (KI-31)."""
    filters = Filters.parse(kind, status, order, q, out, wishlist)
    selecting = select == SELECT
    ticked = frozenset(_ids(request.query_params.getlist("id"))) if selecting else frozenset()
    return await results_answer(
        request, "title_list_results.html", _address(request, filters, select=selecting),
        lambda: _with_pieces(_view(request, filters, selecting, ticked)),
    )


async def _with_pieces(shown: Awaitable[tuple[str, dict[str, object]]]) -> tuple[str, dict[str, object]]:
    """The view of the results with the pieces of the search card out of band (spec 3.5)."""
    address, values = await shown
    return address, {**values, "oob": True}


@router.get("/list/selection", name="list_selection")
@pages.guarded
async def selection(
    request: Request, kind: str = "", status: str = "", order: str = "", q: str = "", out: str = "", wishlist: str = ""
) -> Response:
    """The strip with the number of the ticked rows (HTMX asks for it at every tick)."""
    filters = Filters.parse(kind, status, order, q, out, wishlist)
    count = len(_ids(request.query_params.getlist("id")))
    return pages.fragment(request, "delete_bar.html", bar=_bar(request, filters, count))


@router.get("/list/confirm", name="list_confirm")
@pages.guarded
async def confirm(
    request: Request, kind: str = "", status: str = "", order: str = "", q: str = "", out: str = "", wishlist: str = ""
) -> Response:
    """The question before deleting the ticked titles, with their names. The strip turns into it; without HTMX it is a
    page of its own."""
    filters = Filters.parse(kind, status, order, q, out, wishlist)
    names = await _names(request, _ids(request.query_params.getlist("id")))
    if not names:  # nothing ticked, or what was ticked is gone
        if pages.is_htmx(request):
            return pages.fragment(request, "delete_bar.html", bar=_bar(request, filters, 0))
        return pages.go(request, _address(request, filters))
    count = len(names)
    question = {
        "text": say(
            f"Удалить {count} {titles_word(count)} со всеми сезонами и событиями? {_quoted(list(names.values()))}",
            f"Delete {counted(count, 'title', 'titles')} with all seasons and events? {_quoted(list(names.values()))}",
        ),
        "ids": list(names),
        "hidden": filters.params(),
        "delete_address": str(request.app.url_path_for("list_delete")),
        "selection_address": str(request.app.url_path_for("list_selection")),
        "back_address": _address(request, filters, select=True),
    }
    if pages.is_htmx(request):
        return pages.fragment(request, "delete_question.html", question=question)
    return await pages.page(
        request, "delete_confirm.html", current=str(request.app.url_path_for("list")), question=question
    )


async def _names(request: Request, ids: Sequence[int]) -> dict[int, str]:
    """The names of the titles of these numbers that are in the list, in the order of the numbers."""
    named = {t.id: t.name for t in await pages.tracker_of(request).list_titles()}
    return {i: named[i] for i in ids if i in named}


@router.post("/list/delete", name="list_delete")
@pages.guarded
async def delete(
    request: Request,
    ids: list[str] = Form(default=[], alias="id"),
    kind: str = Form(""),
    status: str = Form(""),
    order: str = Form(""),
    q: str = Form(""),
    out: str = Form(""),
    wishlist: str = Form(""),
) -> Response:
    """«Да, удалить»: the titles asked about go one by one, as in the bot — one that is gone already is skipped, one that
    fails does not stop the others. Back to the list with the same filters and a line about what happened."""
    filters = Filters.parse(kind, status, order, q, out, wishlist)
    asked = _ids(ids)
    tracker = pages.tracker_of(request)
    names = await _names(request, asked)
    deleted: list[str] = []
    failed: list[str] = []
    for title_id in asked:
        try:
            await tracker.delete_title(title_id)
        except UnknownTitle:
            continue
        except Exception:
            logging.exception("web list: title %s was not deleted", title_id)
            failed.append(names.get(title_id, say(f"№{title_id}", f"#{title_id}")))
        else:
            deleted.append(names.get(title_id, say(f"№{title_id}", f"#{title_id}")))
    if asked:
        pages.notify(request, _report(deleted, failed))
    return pages.go(request, _address(request, filters))


def _report(deleted: list[str], failed: list[str]) -> str:
    """The line the list opens with after the deleting; it must fit the notice (a cookie), so the names are cut."""
    if not deleted and not failed:
        return str(ALL_GONE)
    parts = []
    if deleted:
        names = _quoted(deleted, 120 if failed else 250)
        parts.append(say(f"Удалено: {names}", f"Deleted: {names}"))
    if failed:
        names = _quoted(failed, 100)
        parts.append(say(f"Не удалось удалить: {names}. Попробуйте ещё раз", f"Could not delete: {names}. Try again"))
    return ". ".join(parts)
