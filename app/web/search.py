"""The Поиск: the field with the segments of the kind under it, the rows of the suggestions as the owner types, «Добавить» that keeps the page, and «Убрать» within the hour.

The suggestions come as a fragment for HTMX, or with the whole page without it. A row says what it is (spec 9.2c · 5, section 3): the name, «<original> · <year>» or «… · выйдет …», the platforms of a
game and «✓ В списке · <status>» for a title in the list. Its main part leads to the card of a title in the list, else to
the look of the suggestion («Просмотр», `search_preview`, ticket 12). Its side is «+» («Добавить»), «×» («Убрать») for a title this
browser added from the Поиск less than an hour ago (`search_added` in the session, 5.2), «›» for any other title in the
list (the row is the link to its card), or «Это оно» when the search came from an item of «Входящие». The source is asked
only from the second letter on; HTMX waits for a pause in typing and drops a request that a newer one made stale; the
answer puts the address of the search in the browser's bar, so the card opened from a row says «‹ Поиск» back to it.

«Добавить» answers in place (5.1): the side of the row in its new state, and out of band its line «✓ В списке», its
link to the card (so a row added in place opens its card at once, and loses the link again by «Убрать»), the
notice (`#search-notice`) and, when an item of «Входящие» was deleted, the menu and an empty line of «Входящие». Without
HTMX, and from the look (`from=preview`), it is a 303 back to the search with the notice in the session; an add from the
look that fails goes back to the look with the notice. «Убрать» (5.3)
deletes only a title of `search_added`, without a question; anything else is refused in place of the button.

The search can come from «Входящие» (`inbox=<item id>`): the search card says that adding a title removes the item, the
forms carry the number, and a title added (new or already in the list) deletes the item. A number that is not an item of
ours is ignored."""

import logging
from enum import StrEnum
from typing import Any, NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import RedirectResponse

from app.tracker.cards import status_word
from app.tracker.core import (
    LIST_SIZE,
    BadExternalId,
    SourceFailed,
    SourceNotConfigured,
    TitleNotFound,
    Tracker,
    UnknownTitle,
)
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind, TitleStatus
from app.web import pages

MIN_QUERY = 2  # a shorter query does not reach the source
MAX_QUERY = 100  # a longer one is cut
MAX_SUGGESTIONS = 10
DEFAULT_KIND = TitleKind.MOVIE  # the kind of the very first search
# a source without its keys in `.env`: only games have one (IGDB)
NOT_CONNECTED = "Игры не подключены: в файле настроек запуска (.env) нет ключей IGDB — IGDB_CLIENT_ID и IGDB_CLIENT_SECRET"
KIND_KEY = "search_kind"  # the kind of the last search, in the session
ADDED_KEY = "search_added"  # the titles «Добавить» of the Поиск created in this browser: [[title id, Unix seconds], …]
ADDED_KEPT = 20  # at most this many, the newest first
ADDED_FOR = 3600  # seconds an entry lives: «Убрать» shows for an hour
FROM_PREVIEW = "preview"  # `from` of the form of the look (ticket 12): the answer is always a 303 to the search

START = "Наберите название по-русски или по-английски — подсказки появятся сами."
TYPE_MORE = "Наберите хотя бы две буквы"
ADDED = "Добавлено в список: «{name}»"
MARK_SEASONS = "Сезоны, которые уже посмотрели, отметьте в карточке"
ALREADY = "Этот тайтл уже в списке"
REMOVED = "Убрано из списка: «{name}»"
GONE = "Тайтла уже нет в списке"
NOT_REMOVABLE = "Убрать можно только что добавленный тайтл — удалите его в карточке"
FROM_INBOX = "Из «Входящих»: добавленный тайтл уберёт эту запись. Тайтл уже в списке — «Это оно» уберёт её."

router = APIRouter()


class Choice(NamedTuple):
    """A part of the segments of the kind."""

    value: str
    label: str
    checked: bool


class Side(StrEnum):
    """What stands at the right of a row (spec 3.2)."""

    ADD = "add"  # «+»: not in the list
    REMOVE = "remove"  # «×»: added by this browser from the Поиск within the hour
    OPEN = "open"  # «›»: in the list
    THIS_ONE = "this_one"  # «Это оно»: in the list, and the search came from an item of «Входящие»


class Row(NamedTuple):
    """A suggestion as the page shows it."""

    kind: str
    external_id: str
    name: str
    line: str  # «Dune · 2021», «Dune: Part Three · выйдет 18 дек 2026», «2025»; empty: none
    details: str  # the platforms of a game («ПК, PS5»); empty: none
    status: str  # the word of the status of the title in the list («Посмотрел»); empty: not in the list
    poster: str | None
    icon: str
    title_id: int | None
    link: str  # where the main part leads: the card of the title in the list, else the look of the suggestion
    side: Side


class Forms(NamedTuple):
    """What the forms of the rows send and where: the same for every row of one answer."""

    add: str
    remove: str
    inbox_remove: str | None  # «Это оно»: the route of «Убрать» of the item, only when the item is there
    query: str
    inbox: int | None


def kind_of(raw: str | None) -> TitleKind | None:
    try:
        return TitleKind(raw)
    except ValueError:
        return None


def remembered(request: Request) -> TitleKind:
    return kind_of(request.session.get(KIND_KEY)) or DEFAULT_KIND


def _nothing(query: str) -> str:
    return f"Ничего не нашлось по запросу «{query}». Попробуйте другое название или другой тип"


def number_of(raw: str | None) -> int | None:
    """A number of ours from a field or an address; anything that cannot be one is none."""
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    number = int(raw)
    return number if pages.is_id(number) else None


async def _from_inbox(request: Request, raw: str) -> int | None:
    """The item the search was opened for: its number when the item is there, none otherwise (garbage, or an item that
    is gone). A core that cannot say is the same as none, and the search stays usable."""
    number = number_of(raw)
    if number is None:
        return None
    try:
        return number if await pages.tracker_of(request).inbox_item(number) is not None else None
    except Exception as exc:
        logging.warning("web search: could not look at the item %s of «Входящие»: %r", number, exc)
        return None


async def _resolve(tracker: Tracker, number: int) -> None:
    """The title is in the list: the item of «Входящие» it was searched for goes. A failure here must not hide the title
    that was added, so it only goes to the log."""
    try:
        await tracker.resolve_inbox(number)
    except Exception as exc:
        logging.warning("web add: could not delete the item %s of «Входящие»: %r", number, exc)


def search_address(request: Request, kind: TitleKind, query: str = "", inbox: int | None = None) -> str:
    params = {"kind": kind.value, **({"q": query} if query else {}), **({"inbox": inbox} if inbox is not None else {})}
    return f"{request.app.url_path_for('search')}?{urlencode(params)}"


# --- the memory of the adds (spec 5.2) -------------------------------------------------------------------------------

def _now(request: Request) -> int:
    return int(pages.context_of(request).now().timestamp())


def _added(request: Request) -> list[list[int]]:
    """The entries of `search_added` younger than an hour; garbage and older ones are dropped from the session here."""
    now = _now(request)
    raw = request.session.get(ADDED_KEY)
    entries = [
        [entry[0], entry[1]] for entry in raw if _entry(entry) and 0 <= now - entry[1] <= ADDED_FOR
    ] if isinstance(raw, list) else []
    if raw is not None and entries != raw:
        _keep(request, entries)
    return entries[:ADDED_KEPT]


def _entry(entry: object) -> bool:
    return (
        isinstance(entry, list) and len(entry) == 2 and all(type(part) is int for part in entry) and pages.is_id(entry[0])
    )


def _keep(request: Request, entries: list[list[int]]) -> None:
    if entries:
        request.session[ADDED_KEY] = entries[:ADDED_KEPT]
    else:
        request.session.pop(ADDED_KEY, None)


def _remember(request: Request, title_id: int) -> None:
    """A title «Добавить» created: the newest entry first."""
    _keep(request, [[title_id, _now(request)]] + [e for e in _added(request) if e[0] != title_id])


def _forget(request: Request, title_id: int) -> None:
    _keep(request, [e for e in _added(request) if e[0] != title_id])


def _added_ids(request: Request) -> set[int]:
    return {entry[0] for entry in _added(request)}


# --- the suggestions -------------------------------------------------------------------------------------------------

def row_line(name: str, original: str, year: int | None, ahead: str) -> str:
    """«<original> · <year>» or «<original> · выйдет …»: the original name only when it differs from the name."""
    when = ahead or (str(year) if year else "")
    return " · ".join(part for part in (original if original and original != name else "", when) if part)


def _side(title_id: int | None, added: set[int], inbox: bool) -> Side:
    if title_id is None:
        return Side.ADD
    if title_id in added:
        return Side.REMOVE
    return Side.THIS_ONE if inbox else Side.OPEN


def _row(request: Request, kind: TitleKind, s: Any, added: set[int], forms: "Forms") -> Row:
    in_list = s.title_id is not None
    look = preview_address(request, kind, s.external_id, forms.query, forms.inbox)
    link = _card(request, s.title_id) if in_list else look
    return Row(
        kind.value, s.external_id, s.name, row_line(s.name, s.original_name, s.year, s.ahead), s.details or "",
        status_word(kind, s.status) if in_list and s.status is not None else "", s.poster_path, KINDS[kind].icon,
        s.title_id, link, _side(s.title_id, added, forms.inbox_remove is not None),
    )


def _card(request: Request, title_id: int) -> str:
    return str(request.app.url_path_for("card", title_id=title_id))


def preview_address(
    request: Request, kind: TitleKind, external_id: str, query: str = "", inbox: int | None = None
) -> str:
    """The look of a suggestion (`search_preview`); `q` and `inbox` go with it, so its «‹ Поиск» and its add come back
    to the same search."""
    params = {"kind": kind.value, "id": external_id, **({"q": query} if query else {})}
    params.update({"inbox": inbox} if inbox is not None else {})
    return f"{request.app.url_path_for('search_preview')}?{urlencode(params)}"


def _cleaned(raw_query: str) -> str:
    return raw_query.strip()[:MAX_QUERY].strip()


async def _found(request: Request, kind: TitleKind | None, query: str, forms: Forms) -> dict[str, object]:
    """What the place under the search card shows for the (cleaned) query: a hint card, the rows, or a line about what
    went wrong (the source is named; the exact cause goes to the log). `forms`: what the rows send and carry."""
    shown: dict[str, object] = {"query": query, "hint": "", "error": False, "rows": []}
    if kind is None:
        return {**shown, "hint": pages.NO_SUCH_KIND, "error": True}
    if not query:
        return {**shown, "hint": START}
    if len(query) < MIN_QUERY:
        return {**shown, "hint": TYPE_MORE}
    try:
        suggestions = await pages.tracker_of(request).search(kind, query)
    except KeyError:  # a kind the core has no source for
        logging.warning("web search: no source for %s", kind)
        return {**shown, "hint": pages.NO_SUCH_KIND, "error": True}
    except SourceNotConfigured:  # no mistake of a press: the launch settings lack the keys
        return {**shown, "hint": NOT_CONNECTED}
    except SourceFailed as exc:
        return {**shown, "hint": pages.report_source_failure(kind, exc, "search"), "error": True}
    if not suggestions:
        return {**shown, "hint": _nothing(query)}
    added = _added_ids(request)
    return {**shown, "rows": [_row(request, kind, s, added, forms) for s in suggestions[:MAX_SUGGESTIONS]]}


def _segments(chosen: TitleKind) -> list[Choice]:
    return [Choice(kind.value, KINDS[kind].plural, kind == chosen) for kind in TitleKind]


def _note(kind: TitleKind | None) -> str:
    return KINDS[kind].search_note if kind is not None else ""


def _forms(request: Request, query: str, inbox: int | None, item: int | None) -> Forms:
    """The forms of the rows: they carry `inbox`, the number of the item; «Это оно» only for an item that is there
    (`item`)."""
    return Forms(
        str(request.app.url_path_for("add_title")), str(request.app.url_path_for("search_remove")),
        None if item is None else str(request.app.url_path_for("inbox_remove", item_id=item)), query, inbox,
    )


@router.get("/search", name="search")
@pages.guarded
async def search_page(request: Request, kind: str = "", q: str = "", inbox: str = "") -> Response:
    """The page; with `q` it comes with the suggestions already (Enter without HTMX sends the form here). `?kind=` wins
    over the remembered kind, an unknown one counts as none. `inbox=` of an item that is there adds the line about it."""
    chosen = kind_of(kind) or remembered(request)
    if q.strip():
        request.session[KIND_KEY] = chosen.value
    item = await _from_inbox(request, inbox)
    forms = _forms(request, _cleaned(q), item, item)
    found = await _found(request, chosen, forms.query, forms)
    return await pages.page(
        request, "search.html", current=str(request.app.url_path_for("search")), choices=_segments(chosen),
        note=_note(chosen), oob=False, inbox=item, from_inbox=FROM_INBOX, size=LIST_SIZE,
        suggestions_address=str(request.app.url_path_for("search_suggestions")), forms=forms, **found,
    )


@router.get("/search/suggestions", name="search_suggestions")
@pages.guarded
async def suggestions(request: Request, kind: str = "", q: str = "", inbox: str = "") -> Response:
    """The place under the search card, for HTMX; the kind's note comes with it (out of band), since the kind may have
    changed. The answer puts the address of this search in the browser's bar (`HX-Replace-Url`), so «‹ Поиск» of a card
    opened from a row comes back to it. The number of the item goes on to the forms; «Это оно» only if the item is
    still there."""
    chosen = kind_of(kind)
    if chosen is not None:
        request.session[KIND_KEY] = chosen.value
    item = await _from_inbox(request, inbox)
    forms = _forms(request, _cleaned(q), number_of(inbox), item)
    found = await _found(request, chosen, forms.query, forms)
    response = pages.fragment(
        request, "suggestions.html", note=_note(chosen), oob=True, size=LIST_SIZE, forms=forms, **found,
    )
    if chosen is not None:
        response.headers["HX-Replace-Url"] = search_address(request, chosen, forms.query, forms.inbox)
    return response


@router.post("/titles", name="add_title")
@pages.guarded
async def add(
    request: Request, kind: str = Form(""), external_id: str = Form(""), q: str = Form(""), inbox: str = Form(""),
    source: str = Form("", alias="from"),
) -> Response:
    """«Добавить»: the owner stays on the Поиск. With HTMX the side of the row in its new state, and out of band its line
    «✓ В списке», the notice and, after an item of «Входящие» was deleted, the menu; without HTMX or from the look a 303
    back to the search with the notice. What went wrong is said in the place of the button (without HTMX: on the search
    page it came from). With the number of an item of «Входящие» the item is deleted once the title is in the list, new
    or not."""
    chosen = kind_of(kind)
    item = number_of(inbox)
    if chosen is None:
        return await _refused(request, search_address(request, remembered(request), q, item), pages.NO_SUCH_KIND)
    back = search_address(request, chosen, q, item)
    came = preview_address(request, chosen, external_id, q, item) if source == FROM_PREVIEW else back  # for a failure
    tracker = pages.tracker_of(request)
    try:
        result = await tracker.add_title(chosen, external_id)
    except KeyError:  # a kind the core has no source for
        return await _refused(request, came, pages.NO_SUCH_KIND)
    except BadExternalId:  # before `TitleNotFound`, which it is
        return await _refused(request, came, pages.NO_SUCH_NUMBER)
    except TitleNotFound:
        return await _refused(request, came, pages.not_found(chosen))
    except SourceNotConfigured:
        return await _refused(request, came, NOT_CONNECTED)
    except SourceFailed as exc:
        return await _refused(request, came, pages.report_source_failure(chosen, exc, "add"))
    if item is not None:
        await _resolve(tracker, item)
    if result.created:
        _remember(request, result.title_id)
        text = await _added_notice(tracker, result.title_id, result.name)
    else:
        text = ALREADY
    if not pages.is_htmx(request) or source == FROM_PREVIEW:
        pages.notify(request, text)
        return RedirectResponse(back, status_code=303)
    # the item, if any, is deleted now: no «Это оно» at the row
    if result.created:
        title_id, name, status = result.title_id, result.name, status_word(chosen, TitleStatus.WANT)
    else:
        title_id, name, status = await _listed(tracker, result.title_id)
    side = Side.REMOVE if result.created else Side.OPEN if title_id is not None else Side.ADD  # gone meanwhile: «+»
    forms = _forms(request, q, item, None)
    row = _answer_row(request, chosen, external_id, title_id, name, status, side, forms)
    return await _answer(request, row, forms, text, item is not None)


async def _added_notice(tracker: Tracker, title_id: int, name: str) -> str:
    """«Добавлено в список: «…»», and the request to mark the seasons when the title has any that can be marked."""
    try:
        seasons = await tracker.watchable_seasons(title_id)
    except UnknownTitle:  # deleted at once somewhere else: the notice names it all the same
        seasons = []
    text = ADDED.format(name=name)
    return f"{text}. {MARK_SEASONS}" if seasons else text


async def _listed(tracker: Tracker, title_id: int) -> tuple[int | None, str, str]:
    """The number, the name and the word of the status of a title that was in the list already (one read of its card);
    a title gone meanwhile is none of them."""
    card = await tracker.title_card(title_id)
    return (None, "", "") if card is None else (title_id, card.name, status_word(card.kind, card.status))


def _answer_row(
    request: Request, kind: TitleKind, external_id: str, title_id: int | None, name: str, status: str, side: Side,
    forms: Forms,
) -> Row:
    """What the answer of a press needs of a row: its place, its line «✓ В списке», its link — to the card of a title in
    the list, else to the look (the name is the link's words) — and its side."""
    link = preview_address(request, kind, external_id, forms.query, forms.inbox) if title_id is None else _card(
        request, title_id
    )
    return Row(kind.value, external_id, name, "", "", status, None, KINDS[kind].icon, title_id, link, side)


async def _answer(request: Request, row: Row, forms: Forms, text: str, inbox_gone: bool) -> Response:
    """The side of the row, and out of band its line, the notice and — after an item of «Входящие» was deleted — the
    menu with the new number and an empty line of «Входящие»."""
    sections = pages.menu_of(request, await pages.inbox_count(request)) if inbox_gone else ()
    return pages.fragment(
        request, "search_answer.html", row=row, forms=forms, text=text, inbox_gone=inbox_gone, oob=True,
        sections=sections, current=str(request.app.url_path_for("search")),
    )


@router.post("/search/remove", name="search_remove")
@pages.guarded
async def remove(
    request: Request, title_id: str = Form(""), kind: str = Form(""), external_id: str = Form(""), q: str = Form(""),
    inbox: str = Form(""),
) -> Response:
    """«Убрать» (spec 5.3): deletes a title «Добавить» of the Поиск created in this browser within the hour, without a
    question, and the row gets «+» again. Anything else is refused in place of the button; nothing is deleted. The item
    of «Входящие» an add deleted does not come back."""
    chosen = kind_of(kind)
    item = number_of(inbox)
    if chosen is None:
        return await _refused(request, search_address(request, remembered(request), q, item), pages.NO_SUCH_KIND)
    back = search_address(request, chosen, q, item)
    number = number_of(title_id)
    if number is None or number not in _added_ids(request):
        return await _refused(request, back, NOT_REMOVABLE)
    _forget(request, number)
    try:
        name = (await pages.tracker_of(request).delete_title(number)).name
        text = REMOVED.format(name=name)
    except UnknownTitle:  # deleted elsewhere already
        name, text = "", GONE
    if not pages.is_htmx(request):
        pages.notify(request, text)
        return RedirectResponse(back, status_code=303)
    forms = _forms(request, q, item, None)
    row = _answer_row(request, chosen, external_id, None, name, "", Side.ADD, forms)
    return await _answer(request, row, forms, text, False)


async def _refused(request: Request, back: str, text: str) -> Response:
    logging.info("web search: %s", text)
    if not pages.is_htmx(request):
        pages.notify(request, text)
    return await pages.answer(request, back, lambda: _refusal(request, text))


async def _refusal(request: Request, text: str) -> Response:
    return pages.fragment(request, "refused.html", text=text)
