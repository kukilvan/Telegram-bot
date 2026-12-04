"""The tab «Входящие»: the items the bot could not resolve, newest first, with their variants, «Найти» and «Убрать».

An item with variants shows them under its text, each with «Добавить», «В списке» (a link to the card) or «✅ Добавлено»
(added from this item); an add swaps the item alone (`inbox_item.html`), a failure is a line under its variant, and the
item stays until the owner removes it — «Убрать» then reads «Готово — убрать запись» (section 7 of stage 9.2b). An item
with text and no kind shows the names its text looks like it names, each a link to the search. «Найти» is a link to the
search filled with the kind and the query of the item. «Убрать» deletes the item; with HTMX the row goes and the number
of the menu follows. Adding a title in the search with `inbox=<id>` deletes the item: that is `search`."""

from datetime import datetime, timezone, tzinfo
from typing import NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, Request, Response

from app.tracker.core import (
    INBOX_REASONS, LIST_SIZE, MEDIA_WORDS, InboxEntry, InboxOutcome, UnknownInboxItem, VariantRow,
)
from app.tracker.kinds import KINDS
from app.tracker.moment_words import format_day_month
from app.web import pages

EMPTY = "Здесь пусто: всё, что вы присылали боту, разобрано."
NO_KIND = "тип не выбран"
MAX_LINES = 4  # a longer text is cut here, the rest is under «показать всё»
MAX_CHARS = 300
# what an add of a variant that gave no title says under it (7.2); `{source}` is the source of the variant's kind
ADD_FAILURES = {
    InboxOutcome.ADD_FAILED: "Не удалось получить данные из {source}. Попробуйте ещё раз чуть позже.",
    InboxOutcome.ADD_NOT_CONNECTED: "Игры не подключены: нет ключей IGDB в .env.",
    InboxOutcome.GONE_FROM_SOURCE: "{source} больше не знает этот тайтл.",
}

router = APIRouter()


class Variant(NamedTuple):
    """A variant of an item as the page shows it."""

    poster: str | None  # as the title stores it
    icon: str
    name: str  # «🎮 Hollow Knight», with the original name when it differs
    facts: str  # «дополнение · выйдет 11 декабря 2026 · ПК»
    added: bool  # «✅ Добавлено»
    card: str | None  # «В списке»: the card of its title, in the list but not added from this item
    add: str  # the address of «Добавить»
    failure: str  # why the add just pressed gave nothing; empty otherwise


class Name(NamedTuple):
    """A name the text of an item without a kind looks like it names."""

    label: str
    search: str  # the address of the search by it


class Row(NamedTuple):
    """An item as the page shows it."""

    id: int
    when: str  # «Сегодня, 14:20»
    kind: str  # «🎮 Игра», or «тип не выбран»
    reason: str  # «не нашёл»
    shown: str  # the text cut to 4 lines / 300 characters, or «(картинка без подписи)» for an item without text
    has_text: bool
    full: str  # the whole text when it was cut; empty otherwise
    find: str | None  # the address of the search, none for an item without text and without a kind
    post_url: str | None
    remove: str  # the address of «Убрать»
    variants: list[Variant]
    added: bool  # a variant was added from the item: «Готово — убрать запись»
    names: list[Name]


def shorten(text: str) -> tuple[str, bool]:
    """The text as the page shows it and whether it was cut: the first `MAX_LINES` lines (empty ones do not count) and
    `MAX_CHARS` characters, cut at a word with «…»."""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    head = "\n".join(lines[:MAX_LINES])
    cut = len(lines) > MAX_LINES
    if len(head) > MAX_CHARS:
        inside_word = not head[MAX_CHARS].isspace() and any(c.isspace() for c in head[:MAX_CHARS])
        head = head[:MAX_CHARS].rsplit(None, 1)[0] if inside_word else head[:MAX_CHARS]
        cut = True
    return (head.rstrip() + "…", True) if cut else ("\n".join(lines), False)


def when_text(moment: datetime, tz: tzinfo | None, now: datetime) -> str:
    """The arrival (naive UTC) on the owner's clock: «Сегодня, 14:20», «Вчера, 22:41», «3 ноября, 09:12», and with the
    year in another year: «3 ноября 2025, 09:12». `now` is aware."""
    zone = tz or timezone.utc
    local = moment.replace(tzinfo=timezone.utc).astimezone(zone)
    today = now.astimezone(zone).date()
    days = (today - local.date()).days
    clock = f"{local:%H:%M}"
    if days <= 0:
        return f"Сегодня, {clock}"
    if days == 1:
        return f"Вчера, {clock}"
    year = f" {local.year}" if local.year != today.year else ""
    return f"{format_day_month(local.date())}{year}, {clock}"


def _no_text(media: str | None) -> str:
    return f"({MEDIA_WORDS.get(media or 'message', MEDIA_WORDS['message'])} без подписи)"


def _find_address(request: Request, entry: InboxEntry) -> str | None:
    if not entry.text.strip() and entry.kind is None:
        return None
    params: dict[str, object] = {}
    if entry.kind is not None:
        params["kind"] = entry.kind.value
    if entry.query:
        params["q"] = entry.query
    params["inbox"] = entry.id
    return f"{request.app.url_path_for('search')}?{urlencode(params)}"


def _variant(request: Request, item_id: int, row: VariantRow, failure: str) -> Variant:
    name, facts = row.lines
    card = None if row.title_id is None else str(request.app.url_path_for("card", title_id=row.title_id))
    return Variant(
        row.poster, KINDS[row.kind].icon, name, facts, row.added, card,
        str(request.app.url_path_for("inbox_add", item_id=item_id, number=row.number)), failure,
    )


def _name(request: Request, item_id: int, name: str) -> Name:
    """No kind in the address: the search keeps the kind of the session, the owner chooses it there."""
    return Name(name, f"{request.app.url_path_for('search')}?{urlencode({'q': name, 'inbox': item_id})}")


def _row(request: Request, entry: InboxEntry, now: datetime, failed: tuple[int, str] | None = None) -> Row:
    """`failed`: the number of the variant whose add just gave nothing, and why."""
    has_text = bool(entry.text.strip())
    shown, cut = shorten(entry.text) if has_text else (_no_text(entry.media), False)
    kind = f"{KINDS[entry.kind].icon} {KINDS[entry.kind].label}" if entry.kind is not None else NO_KIND
    return Row(
        entry.id, when_text(entry.received_at, entry.tz, now), kind,
        INBOX_REASONS[entry.reason] if entry.reason is not None else "", shown, has_text,
        "\n".join(line for line in entry.text.splitlines() if line.strip()) if cut else "",
        _find_address(request, entry), entry.post_url,
        str(request.app.url_path_for("inbox_remove", item_id=entry.id)),
        [
            _variant(request, entry.id, row, failed[1] if failed is not None and failed[0] == row.number else "")
            for row in entry.variants
        ],
        any(row.added for row in entry.variants),
        [_name(request, entry.id, name) for name in entry.names],
    )


@router.get("/inbox", name="inbox")
@pages.guarded_with_refresh("inbox")
async def show_inbox(request: Request) -> Response:
    """The page; a core that does not answer is the common «Не получилось» with a link to reload."""
    now = pages.context_of(request).now()
    rows = [_row(request, entry, now) for entry in await pages.tracker_of(request).inbox_items()]
    return await pages.page(
        request, "inbox.html", current=str(request.app.url_path_for("inbox")), rows=rows, empty=EMPTY, size=LIST_SIZE
    )


async def _item_gone(request: Request) -> Response:
    """An empty place for the item and, out of band, the menu with the new number (and the empty page's sentence after
    the last one)."""
    count = await pages.inbox_count(request)
    return pages.fragment(
        request, "inbox_removed.html", oob=True, current=str(request.app.url_path_for("inbox")),
        sections=pages.menu_of(request, count), empty=EMPTY if count == 0 else "",
    )


@router.post("/inbox/{item_id}/add/{number}", name="inbox_add")
@pages.guarded_with_refresh("inbox")
async def add(request: Request, item_id: int, number: int) -> Response:
    """«Добавить» at a variant: its title is added, the item stays. HTMX gets the item drawn again — with the line of
    what went wrong under the variant, when something did — or the empty place of an item that is gone. A plain form goes
    back to the page, which says the failure once. A number the item does not have changes nothing."""
    tracker = pages.tracker_of(request)
    failed: tuple[int, str] | None = None
    if pages.is_id(item_id):
        try:
            reply = await tracker.add_offer(item_id, number)
        except UnknownInboxItem:  # removed meanwhile: in the bot or in another tab
            pass
        else:
            if (text := ADD_FAILURES.get(reply.outcome)) is not None:
                failed = (number, text.format(source=KINDS[reply.kind].source_name))
    if failed is not None and not pages.is_htmx(request):
        pages.notify(request, failed[1])

    async def item_again() -> Response:
        entry = await tracker.inbox_item(item_id) if pages.is_id(item_id) else None
        if entry is None:
            return await _item_gone(request)
        row = _row(request, entry, pages.context_of(request).now(), failed)
        return pages.fragment(request, "inbox_item.html", row=row, size=LIST_SIZE)

    return await pages.answer(request, str(request.app.url_path_for("inbox")), item_again)


@router.post("/inbox/{item_id}/remove", name="inbox_remove")
@pages.guarded_with_refresh("inbox")
async def remove(request: Request, item_id: int) -> Response:
    """«Убрать» («Готово — убрать запись» after an add): deletes the item without a question. An item gone already is the
    same answer. HTMX gets the empty place of the item; a plain form goes back to the page."""
    if pages.is_id(item_id):
        await pages.tracker_of(request).forget_inbox_item(item_id)
    return await pages.answer(request, str(request.app.url_path_for("inbox")), lambda: _item_gone(request))
