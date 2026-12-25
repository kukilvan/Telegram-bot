"""The tab «Входящие»: the items the bot could not resolve under the date lines of their days, each folded to one row, with their variants and names.

An item (spec 9.2c · 6) is one row — the beginning of the post, its kind, what was found, the hour — until a press
unfolds it: the text with «Ещё», the variants as the rows of the Поиск, the names its text looks like it names (each a
link to the search), «Найти», «Убрать» and «Пост ↗». The fold is a hidden box and CSS; HTMX sends each change to
`inbox_fold`, which answers with the address of the page that has this item unfolded (`?open=<id>`), so «‹ Входящие» of a
card or of a look comes back to it (`item_address`, `way_back.place_of`).

A variant leads to its look, or to the card of its title; its side is «+» (`inbox_add`), «×» (`inbox_take_back`) for a
title this browser added less than an hour ago (`recent_adds`), or «›». Both presses draw the item alone again
(`inbox_item.html`), unfolded, with the notice out of band; a failure is a red line under its variant. The item stays
until «Убрать», which reads «Готово» while a title added from the item is in the list. «Это оно» of the Поиск comes here
too, with its title. Adding a title in the search with `inbox=<id>` closes the item: that is `search`.

«Убрать» leaves «Запись убрана» with «Вернуть» (`inbox_restore`) in the place of the item; it goes by itself after 30
seconds, as the notice goes (`inbox_removed.html`). The server takes «Вернуть» for the whole hour the core keeps the item.
A day with neither an item nor such a place hides its date line, and the card of the empty page shows itself: both CSS.

The picture of a post is the thumbnail of the folded item and stands whole under the text of the unfolded one; a frame of
a video opens the post in Telegram. Both ask `inbox_picture`, behind the sign-in as every page: it is a private post.
"""

from datetime import datetime, timezone
from itertools import groupby
from typing import NamedTuple

from fastapi import APIRouter, Form, Request, Response

from app.language import Phrase, counted, say
from app.tracker.cards import plural, status_word
from app.tracker.core import (
    INBOX_REASONS, LIST_SIZE, MEDIA_WORDS, InboxEnding, InboxEntry, InboxOutcome, InboxReply, UnknownInboxItem, VariantRow,
)
from app.tracker.kinds import KINDS
from app.tracker.moment_words import past_day_words
from app.web import pages, recent_adds, search

EMPTY = Phrase(
    "Здесь пусто: всё, что вы присылали боту, разобрано.", "Nothing here: everything you sent to the bot is sorted out."
)
ITEM_GONE = Phrase("Эта запись уже разобрана", "This entry is already sorted out")
REMOVED = Phrase("Запись убрана", "The entry is removed")
TOO_LATE = Phrase("Запись уже не вернуть: прошло больше часа", "The entry cannot be brought back: more than an hour has passed")
NO_KIND = Phrase("Тип не выбран", "No type chosen")
EXPANSION = Phrase("дополнение", "expansion")
NAMES = Phrase("Похоже на название", "Looks like a name")
MORE_NAMES = Phrase("Ещё похоже на название", "Also looks like a name")  # under variants
BEGINNING = 200  # characters of the post a folded item holds: more than its two lines can show
TEXT_LINES = 3  # a text of more lines, or of more than `TEXT_CHARS` characters, is folded under «Ещё»
TEXT_CHARS = 140
# what an add of a variant that gave no title says under it; `{source}` is the source of the variant's kind
ADD_FAILURES = {
    InboxOutcome.ADD_FAILED: Phrase(
        "Не удалось получить данные из {source}. Попробуйте ещё раз чуть позже.",
        "Could not get the data from {source}. Try a little later.",
    ),
    InboxOutcome.ADD_NOT_CONNECTED: Phrase("Игры не подключены: нет ключей IGDB в .env.", "Games are not connected: no IGDB keys in .env."),
    InboxOutcome.GONE_FROM_SOURCE: Phrase("{source} больше не знает этот тайтл.", "{source} does not know this title anymore."),
}

router = APIRouter()


class Variant(NamedTuple):
    """A variant of an item: a row of the Поиск and what its side sends."""

    row: search.Row
    press: str  # the address «+» or «×» is sent to; empty: «›»
    failure: str  # why the press just made gave nothing; empty otherwise


class Name(NamedTuple):
    """A name the text of an item looks like it names."""

    label: str
    search: str  # the address of the search by it


class Picture(NamedTuple):
    """The picture of the post of an item."""

    address: str
    width: int
    height: int
    video: bool  # a frame of a video: «▶» on it
    post: str  # the post a press on the frame opens; empty: a photo, or a post without a public address


class Row(NamedTuple):
    """An item as the page shows it, folded and unfolded."""

    id: int
    open: bool
    fold: str  # the address a fold or an unfold is sent to
    icon: str  # of the kind; empty: no kind is chosen
    kind: str  # «Игра», or «Тип не выбран»
    state: str  # what was found, in the line of the folded item: «3 варианта»
    badge: str  # beside the kind of the unfolded one: «добавлено 1», or the reason («не нашёл»)
    clock: str  # «15:55»
    beginning: str  # of the text, or «(картинка без подписи)»
    text: str  # its empty lines left out; «(картинка без подписи)» for an item without text
    has_text: bool
    picture: Picture | None
    text_folds: bool
    heading: str  # of the variants: «Нашёл в посте»
    variants: list[Variant]
    names_heading: str
    names: list[Name]
    find: str | None  # the address of the search, none for an item without text and without a kind
    post_url: str | None
    remove: str  # the address of «Убрать» and «Готово»
    added: bool  # a title added from the item is in the list: «Готово»


class Day(NamedTuple):
    """The items that arrived on one day, under its date line."""

    big: str  # «Сегодня», «Среда», «3 ноября»
    small: str  # «пт, 11 декабря», «9 декабря», «вт»
    rows: list[Row]


class Pressed(NamedTuple):
    """What a press at a variant gave: the red line under it (`failure`), or the words of the notice (`notice`)."""

    number: int = -1
    failure: str = ""
    notice: str = ""


# --- the addresses ----------------------------------------------------------------------------------------------------

def _page(request: Request) -> str:
    return str(request.app.url_path_for("inbox"))


def _open_address(request: Request, item_id: int) -> str:
    return f"{_page(request)}?open={item_id}"


def item_address(request: Request, item_id: int) -> str:
    """The page with the item unfolded and scrolled to."""
    return f"{_open_address(request, item_id)}#inbox-{item_id}"


# --- an item ----------------------------------------------------------------------------------------------------------

def _lines(text: str) -> list[str]:
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def text_folds(text: str) -> bool:
    """Whether the text can be longer than the three lines shown of it."""
    return len(text) > TEXT_CHARS or text.count("\n") >= TEXT_LINES


def _state(entry: InboxEntry, added: int, reason: str) -> str:
    """What the line of a folded item says: the first that fits (3.1)."""
    if added:
        return _added_words(added)
    if count := len(entry.variants):
        return say(f"{count} {plural(count, 'вариант', 'варианта', 'вариантов')}", counted(count, "variant", "variants"))
    if entry.kind is None and (count := len(entry.names)):
        return say(f"{count} {plural(count, 'название', 'названия', 'названий')}", counted(count, "name", "names"))
    return reason


def _added_words(count: int) -> str:
    return say(f"добавлено {count}", f"{count} added")


def _variant(request: Request, item_id: int, variant: VariantRow, recent: set[int], failure: str) -> Variant:
    """A row of the Поиск (4.1): it leads to the card of a title in the list, else to its look."""
    parts = (str(EXPANSION) if variant.expansion else "", variant.original_name, variant.when)
    side = search.side_of(variant.title_id, recent)
    row = search.Row(
        variant.kind.value, variant.external_id, variant.button, " · ".join(part for part in parts if part), variant.details,
        status_word(variant.kind, variant.status) if variant.status is not None else "", variant.poster,
        KINDS[variant.kind].icon, variant.title_id,
        search.preview_address(request, variant.kind, variant.external_id, inbox=item_id, variant=variant.number)
        if variant.title_id is None else search.card_address(request, variant.title_id),
        side,
    )
    route = {search.Side.ADD: "inbox_add", search.Side.REMOVE: "inbox_take_back"}.get(side)
    press = "" if route is None else str(request.app.url_path_for(route, item_id=item_id, number=variant.number))
    return Variant(row, press, failure)


def _picture(request: Request, entry: InboxEntry) -> Picture | None:
    if (kept := entry.picture) is None:
        return None
    address = str(request.app.url_path_for("inbox_picture", item_id=entry.id))
    return Picture(address, kept.width, kept.height, kept.video, (entry.post_url or "") if kept.video else "")


def _row(request: Request, entry: InboxEntry, *, unfolded: bool, pressed: Pressed = Pressed()) -> Row:
    recent = recent_adds.ids(request)
    reason = str(INBOX_REASONS[entry.reason]) if entry.reason is not None else ""
    added = sum(row.added and row.in_list for row in entry.variants)  # one taken back or deleted is added no more
    lines = _lines(entry.text)
    media = entry.media if entry.media in MEDIA_WORDS else "message"
    text = "\n".join(lines) or say(f"({MEDIA_WORDS[media]} без подписи)", f"({MEDIA_WORDS[media]} without a caption)")
    to_search = search.search_address(request, entry.kind, entry.query, entry.id)
    return Row(
        id=entry.id,
        open=unfolded,
        fold=str(request.app.url_path_for("inbox_fold", item_id=entry.id)),
        icon=KINDS[entry.kind].icon if entry.kind is not None else "",
        kind=str(KINDS[entry.kind].label) if entry.kind is not None else str(NO_KIND),
        state=_state(entry, added, reason),
        badge=_added_words(added) if added else reason,
        clock=f"{_arrival(entry):%H:%M}",
        beginning=" ".join(text.split())[:BEGINNING],
        text=text,
        has_text=bool(lines),
        picture=_picture(request, entry),
        text_folds=text_folds(text),
        heading=entry.heading.rstrip(":"),
        variants=[
            _variant(request, entry.id, row, recent, pressed.failure if row.number == pressed.number else "")
            for row in entry.variants
        ],
        names_heading=str(MORE_NAMES if entry.variants else NAMES),
        names=[Name(name, search.search_address(request, entry.kind, name, entry.id)) for name in entry.names],
        find=to_search if lines or entry.kind is not None else None,
        post_url=entry.post_url,
        remove=str(request.app.url_path_for("inbox_remove", item_id=entry.id)),
        added=bool(added),
    )


def _arrival(entry: InboxEntry) -> datetime:
    """When the item came, on the owner's clock."""
    return entry.received_at.replace(tzinfo=timezone.utc).astimezone(entry.tz or timezone.utc)


def _days(request: Request, entries: list[InboxEntry], opened: int | None) -> list[Day]:
    """The items (the newest first) under the date lines of the days they came; a day after today (the zone of Settings
    changed) reads as today."""
    now = pages.context_of(request).now()

    def dates(entry: InboxEntry):
        today = now.astimezone(entry.tz or timezone.utc).date()
        return min(_arrival(entry).date(), today), today

    return [
        Day(*past_day_words(day, today), [_row(request, entry, unfolded=entry.id == opened) for entry in group])
        for (day, today), group in groupby(entries, dates)
    ]


# --- the page and its presses -----------------------------------------------------------------------------------------

@router.get("/inbox", name="inbox")
@pages.guarded_with_refresh("inbox")
async def show_inbox(request: Request, open: str = "") -> Response:
    """The page, every item folded but `open` (a number that is no item of the page counts as none); a core that does not
    answer is the common «Не получилось» with a link to reload."""
    opened = pages.number_of(open)
    days = _days(request, await pages.tracker_of(request).inbox_items(), opened)
    return await pages.page(
        request, "inbox.html", current=_page(request), days=days, empty=str(EMPTY), size=LIST_SIZE,
        opens_at_place=opened is not None,  # the browser scrolls to the item: its notice must outlive that
    )


@router.get("/inbox/{item_id}/picture", name="inbox_picture")
async def picture(request: Request, item_id: int) -> Response:
    """The JPEG of the post of an item; without one a bare 404. It renews no session cookie: many pictures load beside a
    press, and a late one would put back the session as it was before it (the notice, the titles «×» stands at)."""
    content = await pages.tracker_of(request).inbox_picture(item_id) if pages.is_id(item_id) else None
    request.session.modified = False
    return Response(status_code=404) if content is None else Response(content, media_type="image/jpeg")


@router.post("/inbox/{item_id}/fold", name="inbox_fold")
async def fold(request: Request, item_id: int, checked: str = Form("", alias="open")) -> Response:
    """A fold or an unfold of an item: `open` comes when it is unfolded now. Nothing is stored and nothing drawn: the
    browser gets the address of the page as it stands. A `200`: HTMX renews no address after a `204`."""
    unfolded = bool(checked) and pages.is_id(item_id)
    address = _open_address(request, item_id) if unfolded else _page(request)
    return Response(status_code=200, headers={"HX-Replace-Url": address})


async def _item_gone(
    request: Request, notice: str = "", *, item_id: int | None = None, place: str = "", restore: str = ""
) -> Response:
    """Nothing in the place of the item, or the words `place` with «Вернуть» (its address is `restore`; empty: no
    button); out of band the menu with the new number and the notice."""
    return pages.fragment(
        request, "inbox_removed.html", item_id=item_id, place=place, restore=restore, text=notice,
        **await _menu(request),
    )


async def _menu(request: Request) -> dict[str, object]:
    """What `menu.html` needs to come out of band with the number of now."""
    sections = pages.menu_of(request, await pages.inbox_count(request))
    return {"oob": True, "current": _page(request), "sections": sections}


async def _answer(request: Request, item_id: int, pressed: Pressed) -> Response:
    """The answer to «+» and «×»: HTMX gets the item drawn again, unfolded, with the notice out of band, or the empty
    place of an item that is gone; a plain form goes back to the unfolded item, with the notice or the failure as one."""
    if not pages.is_htmx(request) and (text := pressed.notice or pressed.failure):
        pages.notify(request, text)

    async def item_again() -> Response:
        entry = await pages.tracker_of(request).inbox_item(item_id) if pages.is_id(item_id) else None
        if entry is None:
            return await _item_gone(request, pressed.notice)
        row = _row(request, entry, unfolded=True, pressed=pressed)
        return pages.fragment(request, "inbox_item.html", row=row, size=LIST_SIZE, text=pressed.notice, answer=True)

    back = item_address(request, item_id) if pages.is_id(item_id) else _page(request)
    return await pages.answer(request, back, item_again)


async def _added(request: Request, number: int, reply: InboxReply) -> Pressed:
    """What the add of the variant `number` says; a title it created is remembered, so «×» stands at it."""
    if (failure := ADD_FAILURES.get(reply.outcome)) is not None:
        return Pressed(number, failure=failure.format(source=KINDS[reply.kind].source_name))
    if reply.title_id is None:  # a number the item does not have: nothing was pressed
        return Pressed()
    if reply.outcome != InboxOutcome.ADDED:
        return Pressed(number, notice=str(search.ALREADY))
    recent_adds.remember(request, reply.title_id)
    return Pressed(number, notice=await search.added_notice(pages.tracker_of(request), reply.title_id, reply.name))


@router.post("/inbox/{item_id}/add/{number}", name="inbox_add")
@pages.guarded_with_refresh("inbox")
async def add(request: Request, item_id: int, number: int) -> Response:
    """«+» at a variant, or «Добавить в список» of its look: its title is added, the item stays. A number the item does
    not have changes nothing."""
    try:
        if not pages.is_id(item_id):
            raise UnknownInboxItem(item_id)
        pressed = await _added(request, number, await pages.tracker_of(request).add_offer(item_id, number))
    except UnknownInboxItem:  # removed meanwhile: in the bot or in another tab
        pressed = Pressed(notice="" if pages.is_htmx(request) else str(ITEM_GONE))
    return await _answer(request, item_id, pressed)


@router.post("/inbox/{item_id}/take-back/{number}", name="inbox_take_back")
@pages.guarded_with_refresh("inbox")
async def take_back(request: Request, item_id: int, number: int) -> Response:
    """«×» at a variant: deletes its title without a question when this browser added it within the hour (the rules and
    the sentences of the Поиск, `recent_adds`); the row gets «+» again and the item stays."""
    entry = await pages.tracker_of(request).inbox_item(item_id) if pages.is_id(item_id) else None
    variant = None if entry is None else next((row for row in entry.variants if row.number == number), None)
    if entry is None:
        pressed = Pressed(notice="" if pages.is_htmx(request) else str(ITEM_GONE))
    elif variant is None:
        pressed = Pressed()
    elif variant.title_id is None:
        pressed = Pressed(number, notice=str(recent_adds.GONE))
    elif (taken := await recent_adds.take_back(request, variant.title_id)) is None:
        pressed = Pressed(number, failure=str(recent_adds.NOT_REMOVABLE))
    else:
        pressed = Pressed(number, notice=taken.text)
    return await _answer(request, item_id, pressed)


@router.post("/inbox/{item_id}/remove", name="inbox_remove")
@pages.guarded_with_refresh("inbox")
async def remove(request: Request, item_id: int, title_id: str = Form(""), q: str = Form("")) -> Response:
    """«Убрать» («Готово» after an add): closes the item without a question. An item gone already is the same answer.
    HTMX gets «Запись убрана» with «Вернуть» in the place of the item; a plain form goes back to the page with the
    notice. `title_id` and `q`: «Это оно» of the Поиск, the title the item was about and what was searched."""
    if pages.is_id(item_id):
        tracker, title = pages.tracker_of(request), pages.number_of(title_id)
        if title is None:
            await tracker.forget_inbox_item(item_id)
        else:
            await tracker.resolve_inbox(item_id, title, search.cleaned(q), InboxEnding.THIS_ONE)
    if not pages.is_htmx(request):
        pages.notify(request, str(REMOVED))
    restore = str(request.app.url_path_for("inbox_restore", item_id=item_id))
    return await pages.answer(
        request, _page(request), lambda: _item_gone(request, item_id=item_id, place=str(REMOVED), restore=restore)
    )


@router.post("/inbox/{item_id}/restore", name="inbox_restore")
@pages.guarded_with_refresh("inbox")
async def restore(request: Request, item_id: int) -> Response:
    """«Вернуть»: the item is in the tab again, folded, and the menu has its number. One whose hour is over stays gone,
    and its place says so. One that is in the tab already is drawn as it is."""
    tracker = pages.tracker_of(request)
    entry = None
    if pages.is_id(item_id) and await tracker.restore_inbox_item(item_id):
        entry = await tracker.inbox_item(item_id)
    if entry is None and not pages.is_htmx(request):
        pages.notify(request, str(TOO_LATE))

    async def place() -> Response:
        if entry is None:
            return await _item_gone(request, item_id=item_id, place=str(TOO_LATE))
        row = _row(request, entry, unfolded=False)
        return pages.fragment(
            request, "inbox_item.html", row=row, size=LIST_SIZE, restored=True, **await _menu(request)
        )

    return await pages.answer(request, _page(request), place)
