"""The menu of the app and the one list of the addresses that need no sign-in. Every section is a page of its own module.

The menu has two words (Лента, Список) and four icons (Поиск, Входящие, Архив, Настройки); the badge of «Входящие» says
how many items wait there (spec 4.1–4.2 of 9.2c · 1). CSS places the one menu: the bottom bar on the phone, the top bar
on the PC."""

from collections.abc import Sequence
from typing import NamedTuple

from app.language import Phrase

INBOX_CODE = "inbox"
BADGE_LIMIT = 99  # a bigger count is «99+»


class Section(NamedTuple):
    address: str
    code: str  # the name in code (from CONTEXT.md); it names the route
    label: str  # the word; a screen reader reads it with the badge: «Входящие (3)»
    icon: str = ""  # the name of its drawing in `icons.html`; empty: the item is a word on the phone too
    badge: str = ""  # «3», «99+»; empty: none


class OpenAddress(NamedTuple):
    name: str  # a name ending in "/" is a folder: everything under it
    always: bool  # open even when no password is set (the service ones: Docker and the styles are needed always);
    # `/login` and `/logout` are not — without a password they say «sign-in is not configured»


SECTIONS = (
    Section("/", "feed", Phrase("Лента", "Feed")),
    Section("/list", "list", Phrase("Список", "List")),
    Section("/search", "search", Phrase("Поиск", "Search"), "search"),
    Section("/inbox", "inbox", Phrase("Входящие", "Inbox"), "inbox"),
    Section("/archive", "archive", Phrase("Архив", "Archive"), "archive"),
    Section("/settings", "settings", Phrase("Настройки", "Settings"), "settings"),
)


def badge_text(count: int | None) -> str:
    """«3» for 1–99 waiting items, «99+» for more; nothing for none or a count that could not be read (None)."""
    if count is None or count <= 0:
        return ""
    return str(count) if count <= BADGE_LIMIT else f"{BADGE_LIMIT}+"


def with_inbox_count(sections: Sequence[Section], count: int | None) -> list[Section]:
    """The menu with the badge of «Входящие» filled from `count` (`badge_text`); the labels stay as they are."""
    badge = badge_text(count)
    return [section._replace(badge=badge) if section.code == INBOX_CODE else section for section in sections]


# The one list of the addresses that need no sign-in; a page added later is closed without a word here
OPEN_ADDRESSES = (
    OpenAddress("/health", True),
    OpenAddress("/static/", True),
    OpenAddress("/login", False),
    OpenAddress("/logout", False),
)
