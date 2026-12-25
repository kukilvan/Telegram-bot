"""What the owner reads of the Steam wishlist and library in Settings (pure): the lines of the block and the words under the name of the section «Игры».

The tables of spec 6.2 of stage 6.6 and spec 6 of stage 6.7 in one place; no database, no network. The core hands over what is stored, whether a
check runs and the owner's clock."""

from dataclasses import dataclass, field, replace
from datetime import datetime

from app.language import Phrase, say
from app.tracker.cards import games_word, plural
from app.tracker.moment_words import moment_in_words
from app.tracker.wishlist_models import LibraryProblem, WishlistProblem

NO_PROFILE = Phrase(
    "Вставьте ссылку на свой профиль, и игры из вишлиста Steam будут сами попадать в «Хочу поиграть». "
    "Вишлист должен быть открыт: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»",
    "Paste a link to your profile, and games from the Steam wishlist will go into “Want to play” by themselves. "
    "The wishlist must be public: Steam → “Privacy settings” → “Game details” → “Public”",
)
EVERY = Phrase("Проверяю каждые 6 часов", "I check every 6 hours")
READING = Phrase("Читаю вишлист Steam…", "Reading the Steam wishlist…")
CHECKING = Phrase("Проверяю вишлист Steam…", "Checking the Steam wishlist…")
HIDDEN = Phrase(
    "Steam не показывает вишлист. Откройте его: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»",
    "Steam does not show the wishlist. Make it public: Steam → “Privacy settings” → “Game details” → “Public”",
)
HIDDEN_SHORT = Phrase("Steam не показывает вишлист", "Steam does not show the wishlist")
FAILED = Phrase("Steam не ответил, попробую ещё раз через полчаса", "Steam did not answer, I will try again in half an hour")
EMPTY_SHORT = Phrase("вишлист пуст", "wishlist is empty")
ADDING_SHORT = Phrase("добавляю из вишлиста", "adding from the wishlist")
LIBRARY_READING = Phrase("Читаю библиотеку Steam…", "Reading the Steam library…")
LIBRARY_KEY = Phrase(
    "Steam не принял ключ. Проверьте STEAM_API_KEY в файле .env",
    "Steam did not accept the key. Check STEAM_API_KEY in the .env file",
)
LIBRARY_HIDDEN = Phrase(
    "Steam не показывает библиотеку. Откройте её: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»",
    "Steam does not show the library. Make it public: Steam → “Privacy settings” → “Game details” → “Public”",
)
LIBRARY_FAILED = Phrase(
    "Steam не отдал библиотеку, попробую ещё раз через полчаса",
    "Steam did not give the library, I will try again in half an hour",
)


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
    hint: str = field(default_factory=lambda: str(NO_PROFILE))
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
        return LibraryLine(str(LIBRARY_KEY), trouble=True)
    if problem is LibraryProblem.HIDDEN:
        return LibraryLine(str(LIBRARY_HIDDEN), trouble=True)
    if problem is LibraryProblem.STEAM:
        return LibraryLine(str(LIBRARY_FAILED))
    if read_at is None:
        return LibraryLine(str(LIBRARY_READING))
    when = moment_in_words(read_at, now)
    if not count:
        return LibraryLine(say(f"Библиотека Steam пуста, проверена {when}", f"The Steam library is empty, checked {when}"))
    games = games_word(count)
    return LibraryLine(say(f"Библиотека Steam: {games}, проверена {when}", f"Steam library: {games}, checked {when}"))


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
            return WishlistBlock(link, str(READING), str(EVERY), running=True, short=str(ADDING_SHORT))
        if count and not connected:
            done = max(count - left, 0)
            adding = say(f"Добавляю игры из вишлиста: {done} из {count}", f"Adding games from the wishlist: {done} of {count}")
            return WishlistBlock(link, adding, str(EVERY), running=True, short=str(ADDING_SHORT))
        return WishlistBlock(link, str(CHECKING), str(EVERY), running=True, short=short)
    if problem is WishlistProblem.HIDDEN:
        return WishlistBlock(link, str(HIDDEN), str(EVERY), trouble=True, short=str(HIDDEN_SHORT))
    if problem is WishlistProblem.STEAM or read_at is None:
        return WishlistBlock(link, str(FAILED), str(EVERY), short=short)
    if problem is WishlistProblem.IGDB:
        return WishlistBlock(link, _igdb_failed(left), str(EVERY), short=short)
    when = moment_in_words(read_at, now)
    if not count:
        empty = say(f"Вишлист Steam пуст, проверен {when}", f"The Steam wishlist is empty, checked {when}")
        return WishlistBlock(link, empty, str(EVERY), short=short)
    games = games_word(count)
    if problem is WishlistProblem.NO_KEYS:
        them = say("её" if count == 1 else "их", "it" if count == 1 else "them")
        line = say(
            f"Вишлист Steam: {games}. Добавлять {them} не могу: игры не подключены (нет ключей IGDB)",
            f"Steam wishlist: {games}. I cannot add {them}: games are not connected (no IGDB keys)",
        )
        return WishlistBlock(link, line, str(EVERY), short=short)
    line = say(f"Вишлист Steam: {games}, проверен {when}", f"Steam wishlist: {games}, checked {when}")
    return WishlistBlock(link, line, str(EVERY), short=short)


def _igdb_failed(left: int) -> str:
    """`left` 0: only the weekly look for the games not found before failed."""
    waits = say(
        f": осталось добавить {left} {plural(left, 'игру', 'игры', 'игр')}", f": {games_word(left)} left to add"
    ) if left else ""
    return say(f"IGDB не ответил{waits}, попробую ещё раз через полчаса", f"IGDB did not answer{waits}, I will try again in half an hour")


def _short(count: int | None) -> str:
    if count is None:
        return ""
    return say(f"вишлист: {count}", f"wishlist: {count}") if count else str(EMPTY_SHORT)
