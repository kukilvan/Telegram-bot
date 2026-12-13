"""The sections of Settings (pure): their names and icons, the line of what is chosen now under each name, and the words of the days and of the weeks.

A section («раздел») is a card of the page that folds (spec 9.2c · 8, 2.2 and 2.3); the template draws the five in their
order. A line is made from what is stored (`SettingsView`), never from what was typed and refused. It is a tuple of
pieces: a `whole` one (a span of hours, the name of a platform) never breaks in the middle."""

from collections.abc import Collection, Mapping
from typing import NamedTuple

from app.tracker.cards import plural
from app.tracker.core import SettingsView

MESSAGES, GAMES, SERIES, COPIES, APP = "messages", "games", "series", "copies", "app"
WEEKDAYS = (  # (the word of the circle, the full name a screen reader reads); Monday is 0, as in the core
    ("Пн", "Понедельник"), ("Вт", "Вторник"), ("Ср", "Среда"), ("Чт", "Четверг"), ("Пт", "Пятница"), ("Сб", "Суббота"),
    ("Вс", "Воскресенье"),
)
DASH_FROM = 3  # days in a row that are joined by a dash; fewer are listed
MAX_WEEKS = 52  # the longest break between the parts of a season, as the core takes it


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


def section(key: str, view: SettingsView, *, opened: str = "", devices: str = "") -> Section:
    """One section as the page draws it. `opened` is the key of the one that stands unfolded (garbage: none), `devices`
    the sentence «Вход открыт на 3 устройствах.» of the block of the sign-in."""
    name, icon = NAMES[key]
    if key in _LINES:
        line = _LINES[key](view)
    else:  # the copies say nothing here until ticket 9.2c.19
        line = (Piece(devices.removesuffix(".")),) if key == APP and devices else ()
    return Section(key, name, icon, line, key == opened)


def sections(view: SettingsView, *, opened: str = "", devices: str = "") -> dict[str, Section]:
    """The five sections by their keys, in the order of the page."""
    return {key: section(key, view, opened=opened, devices=devices) for key in NAMES}
