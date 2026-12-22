"""The one way back: where «‹» of a card leads — to the card this one was opened from, or to the section, with its filters.

Two halves (spec 9.2e · 1, section 6). A card is named in the address: `card=<number>` is the card this page was opened
from; every link from a card to another card, to a «Просмотр» or to the Поиск carries it. Only the number travels, the name comes from
the base (`card_of`), so an address can lead nowhere else. A section is read from the `Referer`: the address of the page
that held the link, with its filters, search and unfolded groups (so the address bar must always hold the address of the
section on the screen).

`of_card` takes the first of four lines that fits (6.1). A card reached by «‹» shows the section remembered in the signed
session (`card_section`: the last section a card was opened from), never a card: two cards that link to each other make no
loop, and «Список with filters → card → card → ‹ → ‹» ends in the Список with the same filters."""

import logging
from typing import NamedTuple
from urllib.parse import SplitResult, parse_qs, urlsplit

from fastapi import Request
from starlette.datastructures import QueryParams

from app.tracker.cards import TitleCard
from app.tracker.models import ARCHIVE_STATUSES
from app.web import pages
from app.web.menu import SECTIONS

# The pages a card is opened from, with their words: «‹ <word>» leads back to one of them (Настройки is not one; a card is
# named by `card=`)
BACK_PAGES = {section.address: section.label for section in SECTIONS if section.code != "settings"}
SECTION_KEY = "card_section"  # the address of the last section a card was opened from, in the session
SECTION_LIMIT = 300  # a longer address is not remembered: the session lives in a cookie


class BackLink(NamedTuple):
    address: str
    label: str  # the word of the page («Лента», «Список»…) or the name of the card


def _route(request: Request, name: str, **path: int) -> str:
    return str(request.app.url_path_for(name, **path))


def place_of(query: str) -> str:
    """The place on the page (`#inbox-5`) of the item of «Входящие» the query of its address has unfolded; none: empty."""
    number = pages.number_of(next(iter(parse_qs(query).get("open", [])), None))
    return "" if number is None else f"#inbox-{number}"


async def card_of(request: Request, raw: str | None) -> TitleCard | None:
    """The card `card=` names, when it is in the list. None: no number, a title that is gone, or a card that cannot be
    read (the log says so): the page then has the back link it would have without `card=`."""
    number = pages.number_of(raw)
    if number is None:
        return None
    try:
        return await pages.tracker_of(request).title_card(number)
    except Exception as exc:
        logging.warning("web: the card %s to go back to cannot be read: %r", number, exc)
        return None


def to_card(request: Request, card: TitleCard) -> BackLink:
    return BackLink(_route(request, "card", title_id=card.id), card.name)


def _referer(request: Request) -> SplitResult | None:
    """The page of ours the browser came from; None: none, or another site."""
    try:
        parts = urlsplit(request.headers.get("referer", ""))
    except ValueError:  # no address at all («http://[»)
        return None
    ours = parts.scheme in ("http", "https") and parts.netloc == request.headers.get("host")
    return parts if ours else None


def _section(request: Request, path: str, query: str) -> BackLink:
    """A page of `BACK_PAGES` with its query; «Входящие» with an unfolded item (`?open=`) at that item."""
    place = place_of(query) if path == _route(request, "inbox") else ""
    return BackLink(path + (f"?{query}" if query else "") + place, BACK_PAGES[path])


def _remember(request: Request, path: str, query: str) -> None:
    address = path + (f"?{query}" if query else "")
    if len(address) <= SECTION_LIMIT:
        request.session[SECTION_KEY] = address
    else:  # an older section would be a wrong one
        request.session.pop(SECTION_KEY, None)


def _remembered(request: Request) -> BackLink | None:
    """The remembered section, checked again: only a page of `BACK_PAGES`."""
    address = request.session.get(SECTION_KEY)
    if not isinstance(address, str):
        return None
    path, _, query = address.partition("?")
    return _section(request, path, query) if path in BACK_PAGES else None


async def of_card(request: Request, card: TitleCard) -> BackLink:
    """«‹» of the card, the first that fits: the card named in `card=` (not this one); after a «‹» to this card (the page
    before names it in its own `card=`) the remembered section; the section it was opened from, remembered unless it was
    opened from a card itself; else the Список, or the Архив for a title there, and the memory is forgotten."""
    opener = await card_of(request, request.query_params.get("card"))
    if opener is not None and opener.id != card.id:
        return to_card(request, opener)
    came = _referer(request)
    named = QueryParams(came.query).get("card") if came is not None else None
    if came is not None and pages.number_of(named) == card.id:
        if (section := _remembered(request)) is not None:
            return section
    elif came is not None and came.path in BACK_PAGES:
        if named is None:
            _remember(request, came.path, came.query)
        return _section(request, came.path, came.query)
    request.session.pop(SECTION_KEY, None)
    return _section(request, _route(request, "archive" if card.status in ARCHIVE_STATUSES else "list"), "")
