"""The sections of Settings (pure): their names and icons, the line of what is chosen now under each name, and the words of the days and of the weeks.

A section («раздел») is a card of the page that folds (spec 9.2c · 8, 2.2 and 2.3); the template draws the five in their
order. A line is made from what is stored (`SettingsView`, for the copies `BackupBlock`, for the wishlist in «Игры» `WishlistBlock`), never from what was typed and
refused. It is a tuple of pieces: a `whole` one (a span of hours, the name of a platform) never breaks in the middle. A
line about trouble is red, so a folded section says by itself that something is wrong."""

from collections.abc import Collection, Mapping
from typing import NamedTuple

from app.tracker.cards import plural
from app.tracker.core import BackupBlock, SettingsView, WishlistBlock

MESSAGES, GAMES, SERIES, COPIES, APP = "messages", "games", "series", "copies", "app"
WEEKDAYS = (  # (the word of the circle, the full name a screen reader reads); Monday is 0, as in the core
    ("Пн", "Понедельник"), ("Вт", "Вторник"), ("Ср", "Среда"), ("Чт", "Четверг"), ("Пт", "Пятница"), ("Сб", "Суббота"),
    ("Вс", "Воскресенье"),
)
DASH_FROM = 3  # days in a row that are joined by a dash; fewer are listed
MAX_WEEKS = 52  # the longest break between the parts of a season, as the core takes it
ADDRESS_BROKEN = "Адрес приложения записан с ошибкой"


class Piece(NamedTuple):
    text: str
    whole: bool = False  # never broken in the middle


Line = tuple[Piece, ...]


class Section(NamedTuple):
    key: str  # the value of `open` in the address and the class of the style
    name: str
    icon: str  # a name of `icons.html`
    line: Line  # what is chosen now; empty: the name stands alone
    open: bool  # unfolded
    trouble: bool = False  # the line tells of trouble: red


NAMES: Mapping[str, tuple[str, str]] = {  # key → (name, icon), in the order of the page
    MESSAGES: ("Сообщения", "bell"),
    GAMES: ("Игры", "gamepad"),
    SERIES: ("Сериалы", "tv"),
    COPIES: ("Копии и выгрузка", "database"),
    APP: ("Приложение и вход", "logout"),
}


def days_words(days: Collection[int]) -> str:
    """The days with the runs of three and more joined by a dash: «Вс–Чт», «Пн, Ср–Пт», «Пн, Вт». The week is a circle: a
    run over Sunday and Monday is one run and stands first. For one day to six (all and none have words of their own)."""
    runs = [_run(days, day) for day in sorted(days) if (day - 1) % 7 not in days]
    runs.sort(key=lambda run: run[0] <= run[-1])  # the one over the end of the week first, the others as they were
    words = []
    for run in runs:
        names = [WEEKDAYS[day][0] for day in run]
        words.append(f"{names[0]}–{names[-1]}" if len(names) >= DASH_FROM else ", ".join(names))
    return ", ".join(words)


def _run(days: Collection[int], start: int) -> list[int]:
    """The days in a row from `start` on, over the end of the week too."""
    run = [start]
    while (day := (run[-1] + 1) % 7) in days and day != start:
        run.append(day)
    return run


def weeks_words(weeks: int) -> str:
    """«1 неделю», «2 недели», «5 недель»: the break after which a season is split."""
    return f"{weeks} {plural(weeks, 'неделю', 'недели', 'недель')}"


def messages_line(view: SettingsView) -> Line:
    """«Вс–Чт сводкой в 15:00 · тихо 21:00–07:30»."""
    if not view.workdays:
        when = "Всегда сразу"  # no summary hour: nothing waits for it
    else:
        days = "Каждый день" if len(view.workdays) == len(WEEKDAYS) else days_words(view.workdays)
        when = f"{days} сводкой в {view.summary_at}"
    if view.quiet_from == view.quiet_until:
        return (Piece(f"{when} · без тихих часов"),)
    return Piece(f"{when} · тихо "), Piece(f"{view.quiet_from}–{view.quiet_until}", whole=True)


def games_line(view: SettingsView) -> Line:
    """«ПК, PS5, Meta Quest · Израиль»."""
    pieces: list[Piece] = []
    for name in view.platforms_short:
        if pieces:
            pieces.append(Piece(", "))
        pieces.append(Piece(name, whole=True))
    country = next((choice.label for choice in view.countries if choice.value == view.saved.store_country), "")
    return (*pieces, Piece(" · "), Piece(country, whole=True)) if country else tuple(pieces)


def series_line(view: SettingsView) -> Line:
    """«Часть после перерыва в 5 недель»."""
    return (Piece(f"Часть после перерыва в {weeks_words(view.part_gap_weeks)}"),)


_LINES = {MESSAGES: messages_line, GAMES: games_line, SERIES: series_line}


def section(
    key: str, view: SettingsView | None = None, *, opened: str = "", devices: str = "",
    backup: BackupBlock | None = None, broken_address: bool = False, wishlist: WishlistBlock | None = None,
) -> Section:
    """One section as the page draws it. `opened` is the key of the one that stands unfolded (garbage: none). The line of
    each section is made of its own argument, and an answer to a press gives no more: `view` for the first three, for the
    games `wishlist` too (its trouble stands alone), `backup` for the copies, for the last `devices` (the sentence «Вход открыт на 3 устройствах.» of the block of the sign-in) and
    `broken_address`."""
    name, icon = NAMES[key]
    line: Line = ()
    trouble = False
    if key in _LINES and view is not None:
        line = _LINES[key](view)
        if key == GAMES and wishlist is not None and wishlist.short:
            words, trouble = Piece(wishlist.short, whole=not wishlist.trouble), wishlist.trouble
            line = (words,) if trouble else (*line, Piece(" · "), words)
    elif key == COPIES and backup is not None and backup.short:
        line, trouble = (Piece(backup.short),), backup.trouble
    elif key == APP and broken_address:
        line, trouble = (Piece(ADDRESS_BROKEN),), True
    elif key == APP and devices:
        line = (Piece(devices.removesuffix(".")),)
    return Section(key, name, icon, line, key == opened, trouble)


def sections(
    view: SettingsView, *, opened: str = "", devices: str = "", backup: BackupBlock | None = None,
    broken_address: bool = False, wishlist: WishlistBlock | None = None,
) -> dict[str, Section]:
    """The five sections by their keys, in the order of the page."""
    return {
        key: section(
            key, view, opened=opened, devices=devices, backup=backup, broken_address=broken_address, wishlist=wishlist
        )
        for key in NAMES
    }
