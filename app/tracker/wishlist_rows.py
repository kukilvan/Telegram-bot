"""What the owner reads of the Steam wishlist and library in Settings (pure): the lines of the block and the words under the name of the section «Игры».

The tables of spec 6.2 of stage 6.6 and spec 6 of stage 6.7 in one place; no database, no network. The core hands over what is stored, whether a
check runs and the owner's clock."""

from dataclasses import dataclass, replace
from datetime import datetime

from app.tracker.cards import plural
from app.tracker.moment_words import moment_in_words
from app.tracker.wishlist_models import LibraryProblem, WishlistProblem

NO_PROFILE = (
    "Вставьте ссылку на свой профиль, и игры из вишлиста Steam будут сами попадать в «Хочу поиграть». "
    "Вишлист должен быть открыт: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»"
)
EVERY = "Проверяю каждые 6 часов"
READING = "Читаю вишлист Steam…"
CHECKING = "Проверяю вишлист Steam…"
HIDDEN = (
    "Steam не показывает вишлист. Откройте его: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»"
)
HIDDEN_SHORT = "Steam не показывает вишлист"
FAILED = "Steam не ответил, попробую ещё раз через полчаса"
EMPTY_SHORT = "вишлист пуст"
ADDING_SHORT = "добавляю из вишлиста"
LIBRARY_READING = "Читаю библиотеку Steam…"
LIBRARY_KEY = "Steam не принял ключ. Проверьте STEAM_API_KEY в файле .env"
LIBRARY_HIDDEN = (
    "Steam не показывает библиотеку. Откройте её: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»"
)
LIBRARY_FAILED = "Steam не отдал библиотеку, попробую ещё раз через полчаса"


@dataclass(frozen=True)
class LibraryLine:
    """The line of the library under that of the wishlist."""

    text: str = ""  # empty: no line (no profile, or no key)
    trouble: bool = False  # red: only the owner can put it right


@dataclass(frozen=True)
class WishlistBlock:
    """The profile and its wishlist as Settings print them."""

    link: str = ""  # the address of the profile, for the field; empty: no profile
    line: str = ""  # empty without a profile
    hint: str = NO_PROFILE
    running: bool = False  # a check runs or is about to: the button waits, the page asks again
    trouble: bool = False  # `line` and `short` are red, and `short` stands alone under the name of the section
    short: str = ""  # under the name of the section, after what is chosen there; empty: nothing
    library: LibraryLine = LibraryLine()

    @property
    def followed(self) -> bool:
        return bool(self.link)


def profile_link(profile: str) -> str:
    return f"https://steamcommunity.com/profiles/{profile}/"


def wishlist_block(
    profile: str, count: int | None, read_at: datetime | None, problem: WishlistProblem | None, *, running: bool, now: datetime,
    connected: bool = True, left: int = 0, library: LibraryLine = LibraryLine(),
) -> WishlistBlock:
    """The block of a profile that is followed: the wishlist's own (`_wishlist`) with the line of the library, which has
    its trouble apart."""
    block = _wishlist(profile, count, read_at, problem, running=running, now=now, connected=connected, left=left)
    return replace(block, library=library)


def library_line(
    count: int | None, read_at: datetime | None, problem: LibraryProblem | None, *, now: datetime
) -> LibraryLine:
    """The line of the library of a profile that is followed, with a key: `count` and `read_at` are its last reading that
    worked, `read_at` and `now` on the owner's wall clock. While a later check runs it stays as it was."""
    if problem is LibraryProblem.KEY:
        return LibraryLine(LIBRARY_KEY, trouble=True)
    if problem is LibraryProblem.HIDDEN:
        return LibraryLine(LIBRARY_HIDDEN, trouble=True)
    if problem is LibraryProblem.STEAM:
        return LibraryLine(LIBRARY_FAILED)
    if read_at is None:
        return LibraryLine(LIBRARY_READING)
    when = moment_in_words(read_at, now)
    if not count:
        return LibraryLine(f"Библиотека Steam пуста, проверена {when}")
    return LibraryLine(f"Библиотека Steam: {count} {plural(count, 'игра', 'игры', 'игр')}, проверена {when}")


def _wishlist(
    profile: str, count: int | None, read_at: datetime | None, problem: WishlistProblem | None, *, running: bool, now: datetime,
    connected: bool, left: int,
) -> WishlistBlock:
    """The wishlist of the block: `count` and `read_at` are the last reading that worked, `read_at` and
    `now` on the owner's wall clock; `connected`: the first add is over; `left`: the games not looked up yet. A profile
    never read and without a problem has its first check about to begin (the job starts it within a minute after a
    restart): it reads as running."""
    link, short = profile_link(profile), _short(count)
    if running or (read_at is None and problem is None):
        if read_at is None:
            return WishlistBlock(link, READING, EVERY, running=True, short=ADDING_SHORT)
        if count and not connected:
            adding = f"Добавляю игры из вишлиста: {max(count - left, 0)} из {count}"
            return WishlistBlock(link, adding, EVERY, running=True, short=ADDING_SHORT)
        return WishlistBlock(link, CHECKING, EVERY, running=True, short=short)
    if problem is WishlistProblem.HIDDEN:
        return WishlistBlock(link, HIDDEN, EVERY, trouble=True, short=HIDDEN_SHORT)
    if problem is WishlistProblem.STEAM or read_at is None:
        return WishlistBlock(link, FAILED, EVERY, short=short)
    if problem is WishlistProblem.IGDB:
        return WishlistBlock(link, _igdb_failed(left), EVERY, short=short)
    when = moment_in_words(read_at, now)
    if not count:
        return WishlistBlock(link, f"Вишлист Steam пуст, проверен {when}", EVERY, short=short)
    games = f"{count} {plural(count, 'игра', 'игры', 'игр')}"
    if problem is WishlistProblem.NO_KEYS:
        them = "её" if count == 1 else "их"
        line = f"Вишлист Steam: {games}. Добавлять {them} не могу: игры не подключены (нет ключей IGDB)"
        return WishlistBlock(link, line, EVERY, short=short)
    return WishlistBlock(link, f"Вишлист Steam: {games}, проверен {when}", EVERY, short=short)


def _igdb_failed(left: int) -> str:
    """`left` 0: only the weekly look for the games not found before failed."""
    waits = f": осталось добавить {left} {plural(left, 'игру', 'игры', 'игр')}" if left else ""
    return f"IGDB не ответил{waits}, попробую ещё раз через полчаса"


def _short(count: int | None) -> str:
    if count is None:
        return ""
    return f"вишлист: {count}" if count else EMPTY_SHORT
