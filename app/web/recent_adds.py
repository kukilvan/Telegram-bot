"""The memory of the titles this browser added within the hour, and taking one of them back («×» of the Поиск and of «Входящие»).

«+» of the Поиск and of a variant of «Входящие» remembers the title it created: its number and the second, in the signed
session of the browser (`search_added`, spec 5.2 of 9.2c · 5). «×» stands at a title of this memory only and deletes it
without a question (5.3); a title added long ago, in another browser or in the bot is deleted in its card.
"""

from typing import NamedTuple

from fastapi import Request

from app.language import Phrase
from app.tracker.core import UnknownTitle
from app.web import pages

ADDED_KEY = "search_added"  # the titles «+» created in this browser: [[title id, Unix seconds], …]
ADDED_KEPT = 20  # at most this many, the newest first
ADDED_FOR = 3600  # seconds an entry lives: «×» shows for an hour

REMOVED = Phrase("Убрано из списка: «{name}»", "Removed from the list: “{name}”")
GONE = Phrase("Тайтла уже нет в списке", "The title is not in the list anymore")
NOT_REMOVABLE = Phrase(
    "Убрать можно только что добавленный тайтл — удалите его в карточке",
    "Only a title added just now can be taken back — delete it on its card",
)


class TakenBack(NamedTuple):
    """A title «×» took out of the list."""

    name: str  # empty: it was gone already
    text: str  # what the notice says


def _now(request: Request) -> int:
    return int(pages.context_of(request).now().timestamp())


def _entry(entry: object) -> bool:
    return (
        isinstance(entry, list) and len(entry) == 2 and all(type(part) is int for part in entry) and pages.is_id(entry[0])
    )


def _entries(request: Request) -> list[list[int]]:
    """The entries of `search_added` younger than an hour; garbage and older ones are dropped from the session here."""
    now = _now(request)
    raw = request.session.get(ADDED_KEY)
    entries = [
        [entry[0], entry[1]] for entry in raw if _entry(entry) and 0 <= now - entry[1] <= ADDED_FOR
    ] if isinstance(raw, list) else []
    if raw is not None and entries != raw:
        _keep(request, entries)
    return entries[:ADDED_KEPT]


def _keep(request: Request, entries: list[list[int]]) -> None:
    if entries:
        request.session[ADDED_KEY] = entries[:ADDED_KEPT]
    else:
        request.session.pop(ADDED_KEY, None)


def remember(request: Request, title_id: int) -> None:
    """A title «+» created: the newest entry first."""
    _keep(request, [[title_id, _now(request)]] + [e for e in _entries(request) if e[0] != title_id])


def ids(request: Request) -> set[int]:
    return {entry[0] for entry in _entries(request)}


async def take_back(request: Request, title_id: int | None) -> TakenBack | None:
    """Deletes a title of the memory, then forgets it (a deletion that failed can be pressed again); None: it is not
    there, nothing is deleted (`NOT_REMOVABLE`)."""
    if title_id is None or title_id not in ids(request):
        return None
    try:
        name = (await pages.tracker_of(request).delete_title(title_id)).name
        taken = TakenBack(name, REMOVED.format(name=name))
    except UnknownTitle:  # deleted elsewhere already
        taken = TakenBack("", str(GONE))
    _keep(request, [e for e in _entries(request) if e[0] != title_id])
    return taken
