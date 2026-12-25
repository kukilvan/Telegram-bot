"""The sections of Settings (pure): their names and icons, the line of what is chosen now under each name, and the words of the days and of the weeks.

A section («раздел») is a card of the page that folds (spec 9.2c · 8, 2.2 and 2.3); the template draws the five in their
order. A line is made from what is stored (`SettingsView`, for the copies `BackupBlock`, for the wishlist in «Игры» `WishlistBlock`), never from what was typed and
refused. It is a tuple of pieces: a `whole` one (a span of hours, the name of a platform) never breaks in the middle. A
line about trouble is red, so a folded section says by itself that something is wrong."""

from collections.abc import Collection, Mapping
from typing import NamedTuple

from app.language import Phrase, counted, say
from app.tracker.cards import plural
from app.tracker.core import BackupBlock, SettingsView, WishlistBlock

MESSAGES, GAMES, SERIES, COPIES, APP = "messages", "games", "series", "copies", "app"
WEEKDAYS = (  # (the word of the circle, the full name a screen reader reads); Monday is 0, as in the core
    (Phrase("Пн", "Mon"), Phrase("Понедельник", "Monday")), (Phrase("Вт", "Tue"), Phrase("Вторник", "Tuesday")),
    (Phrase("Ср", "Wed"), Phrase("Среда", "Wednesday")), (Phrase("Чт", "Thu"), Phrase("Четверг", "Thursday")),
    (Phrase("Пт", "Fri"), Phrase("Пятница", "Friday")), (Phrase("Сб", "Sat"), Phrase("Суббота", "Saturday")),
    (Phrase("Вс", "Sun"), Phrase("Воскресенье", "Sunday")),
)
DASH_FROM = 3  # days in a row that are joined by a dash; fewer are listed
MAX_WEEKS = 52  # the longest break between the parts of a season, as the core takes it
ADDRESS_BROKEN = Phrase("Адрес приложения записан с ошибкой", "The app address is written with a mistake")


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


NAMES: Mapping[str, Phrase] = {  # key → name, in the order of the page
    MESSAGES: Phrase("Сообщения", "Messages"),
    GAMES: Phrase("Игры", "Games"),
    SERIES: Phrase("Сериалы", "Series"),
    COPIES: Phrase("Копии и выгрузка", "Backups and export"),
    APP: Phrase("Приложение и вход", "App and sign-in"),
}
ICONS = {MESSAGES: "bell", GAMES: "gamepad", SERIES: "tv", COPIES: "database", APP: "logout"}  # of `icons.html`


def days_words(days: Collection[int]) -> str:
    """The days with the runs of three and more joined by a dash: «Вс–Чт», «Пн, Ср–Пт», «Пн, Вт». The week is a circle: a
    run over Sunday and Monday is one run and stands first. For one day to six (all and none have words of their own)."""
    runs = [_run(days, day) for day in sorted(days) if (day - 1) % 7 not in days]
    runs.sort(key=lambda run: run[0] <= run[-1])  # the one over the end of the week first, the others as they were
    words = []
    for run in runs:
        names = [str(WEEKDAYS[day][0]) for day in run]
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
    return say(f"{weeks} {plural(weeks, 'неделю', 'недели', 'недель')}", counted(weeks, "week", "weeks"))


def messages_line(view: SettingsView) -> Line:
    """«Вс–Чт сводкой в 15:00 · тихо 21:00–07:30»."""
    if not view.workdays:
        when = say("Всегда сразу", "Always at once")  # no summary hour: nothing waits for it
    else:
        days = say("Каждый день", "Every day") if len(view.workdays) == len(WEEKDAYS) else days_words(view.workdays)
        when = say(f"{days} сводкой в {view.summary_at}", f"{days}: summary at {view.summary_at}")
    if view.quiet_from == view.quiet_until:
        return (Piece(say(f"{when} · без тихих часов", f"{when} · no quiet hours")),)
    quiet = say(f"{when} · тихо ", f"{when} · quiet ")
    return Piece(quiet), Piece(f"{view.quiet_from}–{view.quiet_until}", whole=True)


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
    words = weeks_words(view.part_gap_weeks)
    return (Piece(say(f"Часть после перерыва в {words}", f"A new part after a break of {words}")),)


_LINES = {MESSAGES: messages_line, GAMES: games_line, SERIES: series_line}


def section(
    key: str, view: SettingsView | None = None, *, opened: str = "", devices: str = "",
    backup: BackupBlock | None = None, broken_address: bool = False, wishlist: WishlistBlock | None = None,
) -> Section:
    """One section as the page draws it. `opened` is the key of the one that stands unfolded (garbage: none). The line of
    each section is made of its own argument, and an answer to a press gives no more: `view` for the first three, for the
    games `wishlist` too (its trouble stands alone), `backup` for the copies, for the last `devices` (the sentence «Вход открыт на 3 устройствах.» of the block of the sign-in) and
    `broken_address`."""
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
        line, trouble = (Piece(str(ADDRESS_BROKEN)),), True
    elif key == APP and devices:
        line = (Piece(devices.removesuffix(".")),)
    return Section(key, str(NAMES[key]), ICONS[key], line, key == opened, trouble)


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
