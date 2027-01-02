"""The Поиск: the field with the segments of the kind under it, the rows of the suggestions as the owner types, «Добавить» that keeps the page, and «Убрать» within the hour.

The suggestions come as a fragment for HTMX, or with the whole page without it. A row says what it is (spec 9.2c · 5, section 3): the name, «<original> · <year>» or «… · выйдет …», the platforms of a
game and «✓ В списке · <status>» for a title in the list. Its main part leads to the card of a title in the list, else to
the look of the suggestion («Просмотр», `search_preview`, ticket 12). Its side is «+» («Добавить»), «×» («Убрать») for a title this
browser added less than an hour ago (`recent_adds`, 5.2), «›» for any other title in the
list (the row is the link to its card), or «Это оно» when the search came from an item of «Входящие». The source is asked
only from the second letter on; HTMX waits for a pause in typing and drops a request that a newer one made stale; the
answer puts the address of the search in the browser's bar, so the card opened from a row says «‹ Поиск» back to it.

«Добавить» answers in place (5.1): the side of the row in its new state, and out of band its line «✓ В списке», its
link to the card (so a row added in place opens its card at once, and loses the link again by «Убрать»), the
notice (`#search-notice`) and, when an item of «Входящие» was closed, the menu and an empty line of «Входящие». Without
HTMX, and from the look (`from=preview`), it is a 303 back to the search with the notice in the session; an add from the
look that fails goes back to the look with the notice. A look opened from a card (`card=`, spec 9.2e · 1, 7.1) adds back
to that card. «Убрать» (5.3) deletes only a title of `recent_adds`, without a question; anything else is refused in place
of the button.

The search can come from «Входящие» (`inbox=<item id>`): the search card says that adding a title removes the item, the
forms carry the number, and a title added (new or already in the list) closes the item; the core is told which title and
which query did it. «×» after such an add brings the item back within the hour, with the menu and the line of «Входящие»
out of band (spec 9.2c · 6, 6.3). The line and «Это оно» are there only while the item is.

The search can be opened from a card (`card=<number>`, a film of its franchise; spec 9.2e · 1, 7.3): the back bar
«‹ <name>» leads to that card, and the number goes on as `inbox` does — the search form, the address of the search, the
looks and the forms of the rows — so it survives typing, a change of the kind, «+» and «×». With `inbox` beside it `card`
is dropped."""

import logging
from enum import StrEnum
from typing import Any, NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import RedirectResponse

from app.language import Phrase, say
from app.tracker.cards import TitleCard, status_word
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
from app.web import pages, recent_adds, way_back

MIN_QUERY = 2  # a shorter query does not reach the source
MAX_QUERY = 100  # a longer one is cut
MAX_SUGGESTIONS = 10
DEFAULT_KIND = TitleKind.MOVIE  # the kind of the very first search
# a source without its keys in `.env`: only games have one (IGDB)
NOT_CONNECTED = Phrase(
    "Игры не подключены: в файле настроек запуска (.env) нет ключей IGDB — IGDB_CLIENT_ID и IGDB_CLIENT_SECRET",
    "Games are not connected: the start settings file (.env) has no IGDB keys — IGDB_CLIENT_ID and IGDB_CLIENT_SECRET",
)
KIND_KEY = "search_kind"  # the kind of the last search, in the session
FROM_PREVIEW = "preview"  # `from` of the form of the look (ticket 12): the answer is always a 303 to the search

START = Phrase(
    "Наберите название по-русски или по-английски — подсказки появятся сами.",
    "Type a name in Russian or in English — suggestions appear by themselves.",
)
TYPE_MORE = Phrase("Наберите хотя бы две буквы", "Type at least two letters")
ADDED = Phrase("Добавлено в список: «{name}»", "Added to the list: “{name}”")
MARK_SEASONS = Phrase("Сезоны, которые уже посмотрели, отметьте в карточке", "Mark the seasons you have already watched on the card")
ALREADY = Phrase("Этот тайтл уже в списке", "This title is already in the list")
BACK_IN_INBOX = Phrase("{text}. Запись снова во «Входящих»", "{text}. The entry is back in “Inbox”")
FROM_INBOX = Phrase(
    "Из «Входящих»: добавленный тайтл уберёт эту запись. Тайтл уже в списке — «Это оно» уберёт её.",
    "From “Inbox”: an added title removes this entry. If the title is already in the list, “This is it” removes it.",
)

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
    card: int | None = None  # the card the search was opened from


def kind_of(raw: str | None) -> TitleKind | None:
    try:
        return TitleKind(raw)
    except ValueError:
        return None


def remembered(request: Request) -> TitleKind:
    return kind_of(request.session.get(KIND_KEY)) or DEFAULT_KIND


def _nothing(query: str) -> str:
    return say(
        f"Ничего не нашлось по запросу «{query}». Попробуйте другое название или другой тип",
        f"Nothing found for “{query}”. Try another name or another type",
    )


async def _from_inbox(request: Request, raw: str) -> int | None:
    """The item the search was opened for: its number when the item is there, none otherwise (garbage, or an item that
    is gone). A core that cannot say is the same as none, and the search stays usable."""
    number = pages.number_of(raw)
    if number is None:
        return None
    try:
        return number if await pages.tracker_of(request).inbox_item(number) is not None else None
    except Exception as exc:
        logging.warning("web search: could not look at the inbox item %s: %r", number, exc)
        return None


async def _resolve(tracker: Tracker, number: int, title_id: int, query: str) -> None:
    """The title is in the list: the item of «Входящие» it was searched for is closed. A failure here must not hide the
    title that was added, so it only goes to the log."""
    try:
        await tracker.resolve_inbox(number, title_id, cleaned(query))
    except Exception as exc:
        logging.warning("web add: could not close the inbox item %s: %r", number, exc)


async def _restore(tracker: Tracker, number: int) -> bool:
    """The title is out of the list again: the item it closed comes back. False: its hour is over, or it could not be
    brought back (the title is removed all the same, so that only goes to the log)."""
    try:
        return await tracker.restore_inbox_item(number)
    except Exception as exc:
        logging.warning("web remove: could not bring the inbox item %s back: %r", number, exc)
        return False


def search_address(
    request: Request, kind: TitleKind | None, query: str = "", inbox: int | None = None, card: int | None = None
) -> str:
    """`kind` None: the search keeps the kind of the last one (an item of «Входящие» without a kind). `card`: the search
    is opened from that card."""
    params: dict[str, object] = {} if kind is None else {"kind": kind.value}
    params.update({"q": query} if query else {})
    params.update({"inbox": inbox} if inbox is not None else {})
    params.update({"card": card} if card is not None else {})
    return f"{request.app.url_path_for('search')}?{urlencode(params)}"


# --- the suggestions -------------------------------------------------------------------------------------------------

def row_line(name: str, original: str, year: int | None, ahead: str) -> str:
    """«<original> · <year>» or «<original> · выйдет …»: the original name only when it differs from the name."""
    when = ahead or (str(year) if year else "")
    return " · ".join(part for part in (original if original and original != name else "", when) if part)


def side_of(title_id: int | None, added: set[int], inbox: bool = False) -> Side:
    if title_id is None:
        return Side.ADD
    if title_id in added:
        return Side.REMOVE
    return Side.THIS_ONE if inbox else Side.OPEN


def _row(request: Request, kind: TitleKind, s: Any, added: set[int], forms: "Forms") -> Row:
    in_list = s.title_id is not None
    look = preview_address(request, kind, s.external_id, forms.query, forms.inbox, card=forms.card)
    link = card_address(request, s.title_id) if in_list else look
    return Row(
        kind.value, s.external_id, s.name, row_line(s.name, s.original_name, s.year, s.ahead), s.details or "",
        status_word(kind, s.status) if in_list and s.status is not None else "", s.poster_path, KINDS[kind].icon,
        s.title_id, link, side_of(s.title_id, added, forms.inbox_remove is not None),
    )


def card_address(request: Request, title_id: int, card: int | None = None) -> str:
    """The card of a title; `card`: the card the link stands in, which «‹» there leads back to (`way_back`)."""
    address = str(request.app.url_path_for("card", title_id=title_id))
    return address if card is None else f"{address}?{urlencode({'card': card})}"


def preview_address(
    request: Request, kind: TitleKind, external_id: str, query: str = "", inbox: int | None = None,
    variant: int | None = None, card: int | None = None,
) -> str:
    """The look of a suggestion (`search_preview`); `q`, `inbox` and `card` go with it, so its «‹ Поиск» and its add
    come back to the same search. `variant`: it is that variant of the item `inbox`, and the look comes back to
    «Входящие». `card` without `q`: the look is opened from that card and comes back to it."""
    params = {"kind": kind.value, "id": external_id, **({"q": query} if query else {})}
    params.update({"inbox": inbox} if inbox is not None else {})
    params.update({"variant": variant} if variant is not None else {})
    params.update({"card": card} if card is not None else {})
    return f"{request.app.url_path_for('search_preview')}?{urlencode(params)}"


def cleaned(raw_query: str) -> str:
    return raw_query.strip()[:MAX_QUERY].strip()


async def _found(request: Request, kind: TitleKind | None, query: str, forms: Forms) -> dict[str, object]:
    """What the place under the search card shows for the (cleaned) query: a hint card, the rows, or a line about what
    went wrong (the source is named; the exact cause goes to the log). `forms`: what the rows send and carry."""
    shown: dict[str, object] = {"query": query, "hint": "", "error": False, "rows": []}
    if kind is None:
        return {**shown, "hint": str(pages.NO_SUCH_KIND), "error": True}
    if not query:
        return {**shown, "hint": str(START)}
    if len(query) < MIN_QUERY:
        return {**shown, "hint": str(TYPE_MORE)}
    try:
        suggestions = await pages.tracker_of(request).search(kind, query)
    except KeyError:  # a kind the core has no source for
        logging.warning("web search: no source for %s", kind)
        return {**shown, "hint": str(pages.NO_SUCH_KIND), "error": True}
    except SourceNotConfigured:  # no mistake of a press: the launch settings lack the keys
        return {**shown, "hint": str(NOT_CONNECTED)}
    except SourceFailed as exc:
        return {**shown, "hint": pages.report_source_failure(kind, exc, "search"), "error": True}
    if not suggestions:
        return {**shown, "hint": _nothing(query)}
    added = recent_adds.ids(request)
    return {**shown, "rows": [_row(request, kind, s, added, forms) for s in suggestions[:MAX_SUGGESTIONS]]}


def _segments(chosen: TitleKind) -> list[Choice]:
    return [Choice(kind.value, str(KINDS[kind].plural), kind == chosen) for kind in TitleKind]


def _note(kind: TitleKind | None) -> str:
    return str(KINDS[kind].search_note) if kind is not None else ""


def _forms(request: Request, query: str, inbox: int | None, item: int | None, card: int | None) -> Forms:
    """The forms of the rows: they carry `inbox`, the number of the item, or `card`, the card the search was opened from;
    «Это оно» only for an item that is there (`item`)."""
    return Forms(
        str(request.app.url_path_for("add_title")), str(request.app.url_path_for("search_remove")),
        None if item is None else str(request.app.url_path_for("inbox_remove", item_id=item)), query, inbox, card,
    )


def card_passed(raw: str, inbox: int | None) -> int | None:
    """The number of `card=` that goes on with a search; none with an item of «Входящие» beside it (no link of ours has
    both: `inbox` wins)."""
    return None if inbox is not None else pages.number_of(raw)


@router.get("/search", name="search")
@pages.guarded
async def search_page(
    request: Request, kind: str = "", q: str = "", inbox: str = "", card: str = ""
) -> Response:
    """The page; with `q` it comes with the suggestions already (Enter without HTMX sends the form here). `?kind=` wins
    over the remembered kind, an unknown one counts as none. `inbox=` of an item that is there adds the line about it;
    the number goes on to the forms even when the item was just closed, so «×» can bring it back. `card=` of a title in
    the list adds the back bar to its card; any other is dropped."""
    chosen = kind_of(kind) or remembered(request)
    if q.strip():
        request.session[KIND_KEY] = chosen.value
    item = await _from_inbox(request, inbox)
    number = pages.number_of(inbox)
    opener = await way_back.card_of(request, card) if card_passed(card, number) is not None else None
    forms = _forms(request, cleaned(q), number, item, None if opener is None else opener.id)
    found = await _found(request, chosen, forms.query, forms)
    return await pages.page(
        request, "search.html", current=str(request.app.url_path_for("search")), choices=_segments(chosen),
        back=None if opener is None else way_back.to_card(request, opener),
        note=_note(chosen), oob=False, inbox=item, from_inbox=str(FROM_INBOX), size=LIST_SIZE,
        suggestions_address=str(request.app.url_path_for("search_suggestions")), forms=forms, **found,
    )


@router.get("/search/suggestions", name="search_suggestions")
@pages.guarded
async def suggestions(
    request: Request, kind: str = "", q: str = "", inbox: str = "", card: str = ""
) -> Response:
    """The place under the search card, for HTMX; the kind's note comes with it (out of band), since the kind may have
    changed. The answer puts the address of this search in the browser's bar (`HX-Replace-Url`), so «‹ Поиск» of a card
    opened from a row comes back to it. The numbers of the item and of the card go on to the forms; «Это оно» only if the
    item is still there, and the back bar of the card is the page's, which this answer leaves as it is."""
    chosen = kind_of(kind)
    if chosen is not None:
        request.session[KIND_KEY] = chosen.value
    item = await _from_inbox(request, inbox)
    number = pages.number_of(inbox)
    forms = _forms(request, cleaned(q), number, item, card_passed(card, number))
    found = await _found(request, chosen, forms.query, forms)
    response = pages.fragment(
        request, "suggestions.html", note=_note(chosen), oob=True, size=LIST_SIZE, forms=forms, **found,
    )
    if chosen is not None:
        response.headers["HX-Replace-Url"] = search_address(request, chosen, forms.query, forms.inbox, forms.card)
    return response


@router.post("/titles", name="add_title")
@pages.guarded
async def add(
    request: Request, kind: str = Form(""), external_id: str = Form(""), q: str = Form(""), inbox: str = Form(""),
    source: str = Form("", alias="from"), card: str = Form(""),
) -> Response:
    """«Добавить»: the owner stays on the Поиск. With HTMX the side of the row in its new state, and out of band its line
    «✓ В списке», the notice and, after an item of «Входящие» was closed, the menu; without HTMX or from the look a 303
    back to the search with the notice. What went wrong is said in the place of the button (without HTMX: on the search
    page it came from). With the number of an item of «Входящие» the item is closed once the title is in the list, new
    or not. From a look opened from a card (`card` without `q`, `opener`) the 303 leads back to that card; `card` beside
    `q` is the card the search itself was opened from and stays in its address."""
    chosen = kind_of(kind)
    item = pages.number_of(inbox)
    number = card_passed(card, item)
    if chosen is None:
        back = search_address(request, remembered(request), q, item, number)
        return await _refused(request, back, "no such kind", str(pages.NO_SUCH_KIND))
    title = None  # the card a look was opened from
    if source == FROM_PREVIEW and not q:
        title = await opener(request, card, q, item)
        number = None if title is None else title.id
    back = search_address(request, chosen, q, item, number)
    came = back  # for a failure
    if source == FROM_PREVIEW:
        came = preview_address(request, chosen, external_id, q, item, card=number)
        back = back if title is None else way_back.to_card(request, title).address
    tracker = pages.tracker_of(request)
    try:
        result = await tracker.add_title(chosen, external_id)
    except KeyError:  # a kind the core has no source for
        return await _refused(request, came, "no such kind", str(pages.NO_SUCH_KIND))
    except BadExternalId:  # before `TitleNotFound`, which it is
        return await _refused(request, came, "no such number", str(pages.NO_SUCH_NUMBER))
    except TitleNotFound:
        return await _refused(request, came, "the source has no such title", pages.not_found(chosen))
    except SourceNotConfigured:
        return await _refused(request, came, "the source is not connected", str(NOT_CONNECTED))
    except SourceFailed as exc:
        return await _refused(request, came, "the source failed", pages.report_source_failure(chosen, exc, "add"))
    if item is not None:
        await _resolve(tracker, item, result.title_id, q)
    if result.created:
        recent_adds.remember(request, result.title_id)
        text = await added_notice(tracker, result.title_id, result.name)
    else:
        text = str(ALREADY)
    if not pages.is_htmx(request) or source == FROM_PREVIEW:
        pages.notify(request, text)
        return RedirectResponse(back, status_code=303)
    # the item, if any, is closed now: no «Это оно» at the row
    if result.created:
        title_id, name, status = result.title_id, result.name, status_word(chosen, TitleStatus.WANT)
    else:
        title_id, name, status = await _listed(tracker, result.title_id)
    side = Side.REMOVE if result.created else Side.OPEN if title_id is not None else Side.ADD  # gone meanwhile: «+»
    forms = _forms(request, q, item, None, number)
    row = _answer_row(request, chosen, external_id, title_id, name, status, side, forms)
    return await _answer(request, row, forms, text, inbox_changed=item is not None)


async def opener(request: Request, raw: str, query: str, item: int | None) -> TitleCard | None:
    """The card a look was opened from (`card=` in its address and its form). A search (`q`) or an item of «Входящие»
    beside it is where the look comes back to, so there it is none."""
    return None if query or item is not None else await way_back.card_of(request, raw)


async def added_notice(tracker: Tracker, title_id: int, name: str) -> str:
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
    link = card_address(request, title_id) if title_id is not None else (
        preview_address(request, kind, external_id, forms.query, forms.inbox, card=forms.card)
    )
    return Row(kind.value, external_id, name, "", "", status, None, KINDS[kind].icon, title_id, link, side)


async def _answer(
    request: Request, row: Row, forms: Forms, text: str, *, inbox_changed: bool, from_inbox: str = ""
) -> Response:
    """The side of the row, and out of band its line, the notice and — after an item of «Входящие» was closed or came
    back — the menu with the new number and the line of «Входящие» (`from_inbox`: empty for a closed one)."""
    sections = pages.menu_of(request, await pages.inbox_count(request)) if inbox_changed else ()
    return pages.fragment(
        request, "search_answer.html", row=row, forms=forms, text=text, inbox_changed=inbox_changed,
        from_inbox=from_inbox, oob=True, sections=sections, current=str(request.app.url_path_for("search")),
    )


@router.post("/search/remove", name="search_remove")
@pages.guarded
async def remove(
    request: Request, title_id: str = Form(""), kind: str = Form(""), external_id: str = Form(""), q: str = Form(""),
    inbox: str = Form(""), card: str = Form(""),
) -> Response:
    """«Убрать» (spec 5.3): deletes a title «Добавить» of the Поиск created in this browser within the hour, without a
    question, and the row gets «+» again. Anything else is refused in place of the button; nothing is deleted. With
    the number of an item of «Входящие» the item the add closed comes back (spec 9.2c · 6, 6.3)."""
    chosen = kind_of(kind)
    item = pages.number_of(inbox)
    number = card_passed(card, item)
    if chosen is None:
        back = search_address(request, remembered(request), q, item, number)
        return await _refused(request, back, "no such kind", str(pages.NO_SUCH_KIND))
    back = search_address(request, chosen, q, item, number)
    taken = await recent_adds.take_back(request, pages.number_of(title_id))
    if taken is None:
        return await _refused(request, back, "the title cannot be taken back", str(recent_adds.NOT_REMOVABLE))
    restored = item is not None and await _restore(pages.tracker_of(request), item)
    text = BACK_IN_INBOX.format(text=taken.text) if restored else taken.text
    if not pages.is_htmx(request):
        pages.notify(request, text)
        return RedirectResponse(back, status_code=303)
    forms = _forms(request, q, item, None, number)
    row = _answer_row(request, chosen, external_id, None, taken.name, "", Side.ADD, forms)
    return await _answer(request, row, forms, text, inbox_changed=restored, from_inbox=str(FROM_INBOX) if restored else "")


async def _refused(request: Request, back: str, why: str, text: str) -> Response:
    """The refusal `text` for the owner; `why` is its line in the log."""
    logging.info("web search: %s", why)
    if not pages.is_htmx(request):
        pages.notify(request, text)
    return await pages.answer(request, back, lambda: _refusal(request, text))


async def _refusal(request: Request, text: str) -> Response:
    return pages.fragment(request, "refused.html", text=text)
