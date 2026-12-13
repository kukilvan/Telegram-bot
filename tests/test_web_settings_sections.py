"""The sections of Settings (pure, spec 9.2c · 8, 2.2 and 2.3): the words of the days, of the weeks and the line of what is
chosen now under the name of each section."""

import pytest

from app.tracker.core import SettingsChange, SettingsView
from app.tracker.delivery import NowWords
from app.tracker.results import Choice
from app.web.settings_sections import NAMES, Piece, days_words, games_line, messages_line, section, sections, weeks_words

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)


def view(**override):
    values = {
        "tz_name": None, "default_tz_name": "UTC", "zones": (), "default_label": "",
        "workdays": frozenset({SUN, MON, TUE, WED, THU}), "summary_at": "15:00", "quiet_from": "21:00", "quiet_until": "07:30",
        "part_gap_weeks": 5, "saved": SettingsChange(store_country="il"), "platforms": (),
        "platforms_short": ("ПК", "PS5", "Meta Quest"), "countries": (Choice("il", "Израиль"), Choice("us", "США")),
        "now": NowWords("", ""),
    }
    return SettingsView(**{**values, **override})


def text(line):
    return "".join(piece.text for piece in line)


@pytest.mark.parametrize("days, words", [
    ({SUN, MON, TUE, WED, THU}, "Вс–Чт"),
    ({SAT, SUN, MON}, "Сб–Пн"),
    ({MON, TUE, WED, THU, FRI}, "Пн–Пт"),
    ({FRI, SAT, SUN}, "Пт–Вс"),
    ({MON, WED, FRI}, "Пн, Ср, Пт"),
    ({MON, WED, THU, FRI}, "Пн, Ср–Пт"),
    ({MON, TUE}, "Пн, Вт"),
    ({SUN, MON}, "Вс, Пн"),  # one run over the end of the week
    ({SUN, MON, WED, THU, FRI}, "Вс, Пн, Ср–Пт"),
    ({SAT, SUN, MON, WED, THU}, "Сб–Пн, Ср, Чт"),
    ({MON, TUE, WED, THU, FRI, SAT}, "Пн–Сб"),
    ({MON, TUE, WED, FRI, SAT, SUN}, "Пт–Ср"),
    ({WED}, "Ср"),
    ({SUN}, "Вс"),
    ({TUE, SAT}, "Вт, Сб"),
])
def test_the_days_in_words(days, words):
    assert days_words(frozenset(days)) == words


@pytest.mark.parametrize("override, line", [
    ({}, "Вс–Чт сводкой в 15:00 · тихо 21:00–07:30"),
    ({"workdays": frozenset(range(7))}, "Каждый день сводкой в 15:00 · тихо 21:00–07:30"),
    ({"workdays": frozenset()}, "Всегда сразу · тихо 21:00–07:30"),
    ({"quiet_from": "00:00", "quiet_until": "00:00"}, "Вс–Чт сводкой в 15:00 · без тихих часов"),
    ({"workdays": frozenset(), "quiet_from": "08:00", "quiet_until": "08:00"}, "Всегда сразу · без тихих часов"),
])
def test_the_line_of_the_messages(override, line):
    assert text(messages_line(view(**override))) == line


def test_a_span_of_hours_and_the_name_of_a_platform_are_whole():
    assert messages_line(view())[-1] == Piece("21:00–07:30", whole=True)
    assert [piece.text for piece in games_line(view()) if piece.whole] == ["ПК", "PS5", "Meta Quest", "Израиль"]


def test_the_line_of_the_games_is_the_platforms_then_the_country():
    assert text(games_line(view())) == "ПК, PS5, Meta Quest · Израиль"
    assert text(games_line(view(platforms_short=("ПК",), saved=SettingsChange(store_country="us")))) == "ПК · США"


@pytest.mark.parametrize("weeks, words", [
    (1, "1 неделю"), (2, "2 недели"), (5, "5 недель"), (11, "11 недель"), (21, "21 неделю"), (52, "52 недели"),
])
def test_the_weeks_in_words(weeks, words):
    assert weeks_words(weeks) == words
    assert text(section("series", view(part_gap_weeks=weeks)).line) == f"Часть после перерыва в {words}"


def test_the_five_sections_stand_in_their_order_folded_unless_named():
    five = sections(view(), devices="Вход открыт на 3 устройствах.")

    assert list(five) == list(NAMES) == ["messages", "games", "series", "copies", "app"]
    assert [item.icon for item in five.values()] == ["bell", "gamepad", "tv", "database", "logout"]
    assert not any(item.open for item in five.values())
    assert five["copies"].line == () and text(five["app"].line) == "Вход открыт на 3 устройствах"
    assert [key for key, item in sections(view(), opened="games").items() if item.open] == ["games"]
    assert not any(item.open for item in sections(view(), opened="garbage").values())
