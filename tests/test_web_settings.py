"""Настройки in the browser (spec 9.2c · 8): the top card, the five sections that fold and the lines under their names, the
fields filled from the store; the save of one group of fields — with HTMX (the slot, the pieces out of band, the notice)
and without (a `303`, a `400`), what the core got, what is refused; the unexpected error, the warning about Telegram, the
rule of the web (the page is closed without a sign-in, reaches the core through the facade only, has no script and no
`style=`). On the real core with the clock fixed."""

import ast
import asyncio
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import language
from app.language import Language
from app.runtime import Health
from app.tracker.core import BackupBlock, SettingsChange, SettingsView, Tracker, TranslationBlock, WishlistBlock, ZoneOption
from app.tracker.results import Choice
from app.tracker.db import create_session_factory
from app.tracker.delivery import NowWords
from app.tracker.platforms import STORE_COUNTRIES
from app.tracker.settings_store import MAX_PART_GAP_WEEKS
from app.web import create_web_app
from app.web.settings_sections import MAX_WEEKS
from app.web.status_line import TELEGRAM_DOWN
from web_helpers import error_markup, menu_item, notice_markup, settings_section, without_icons

PASSWORD = "correct horse battery"
MOSCOW = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 10, 29, 19, 10, tzinfo=timezone.utc)  # Thursday 22:10 in Moscow
WEB = Path(__file__).resolve().parent.parent / "app" / "web"
CLASH = "Час сводки 22:00 попадает в тихие часы 21:00–07:30 — сводка не придёт. Сдвиньте час сводки или тихие часы"
HTMX = {"HX-Request": "true"}
GROUPS = {  # every group with fields the core takes, and its section
    "days": ({"workday": ["1", "2"]}, "messages"),
    "hours": ({"summary_at": "16:00", "quiet_from": "22:00", "quiet_until": "06:00"}, "messages"),
    "zone": ({"timezone": "Asia/Tokyo"}, "messages"),
    "platforms": ({"platform": ["pc", "xbox_series"]}, "games"),
    "country": ({"store_country": "us"}, "games"),
    "parts": ({"part_gap_weeks": "8"}, "series"),
}
CLASHING = {"summary_at": "22:00", "quiet_from": "21:00", "quiet_until": "07:30"}


class FakeSender:
    async def send(self, message, actions=()):
        pass


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def tracker():
    """The core with the default week of the owner stored: `conftest` opens the delivery window for the other tests."""
    tracker = Tracker(create_session_factory("sqlite://"), clock=lambda: NOW, sender=FakeSender(), sources={}, default_tz=MOSCOW)
    run(tracker.set_delivery_rules(workdays=[6, 0, 1, 2, 3], summary_at="15:00", quiet_from="21:00", quiet_until="07:30"))
    return tracker


def make_client(tracker, tmp_path, **kwargs):
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(
        health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker, **kwargs
    )
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


@pytest.fixture
def client(tracker, tmp_path):
    return make_client(tracker, tmp_path)


def field(html, name):
    """The tag of the field with this id."""
    found = re.search(rf'<(?:input|select) id="{name}"[^>]*>', html)
    assert found, name
    return found.group(0)


def checked_days(html):
    return [int(m.group(1)) for m in re.finditer(r'name="workday" value="(\d)" aria-label="[^"]*" checked', html)]


def chosen(html, name):
    """The value of the chosen line of a list."""
    body = re.search(rf'<select id="{name}".*?</select>', html, re.S).group(0)
    return re.search(r'<option value="([^"]*)" selected>', body).group(1)


def clocks(html):
    return [re.search(r'value="([^"]*)"', field(html, name)).group(1) for name in ("summary_at", "quiet_from", "quiet_until")]


def platform_boxes(html):
    """(value, checked) of the boxes «Мои платформы», in the order of the page."""
    return [(m.group(1), m.group(2) is not None) for m in re.finditer(r'name="platform" value="(\w+)"( checked)?>', html)]


def line(html, key):
    """The line under the name of a section, as it reads: the pieces that never break are spans inside it."""
    inner = re.search(rf'<span id="line-{key}" class="section-line[^"]*"[^>]*>((?:<span class="whole">[^<]*</span>|[^<])*)</span>', html)
    return re.sub(r"<[^>]+>", "", inner.group(1))


def unfolded(html):
    return re.findall(r'<input class="fold visually-hidden" type="checkbox" id="fold-(\w+)"[^>]* checked>', html)


def slot(html, group):
    """What stands in the slot of a group of fields on the page."""
    return re.search(rf'<div id="slot-{group}" class="group-slot">(.*?)</div>', without_icons(html), re.S).group(1).strip()


def save(client, group, data=None, headers=None):
    return client.post(f"/settings/save/{group}", data=GROUPS[group][0] if data is None else data, headers=headers)


# ---- the page --------------------------------------------------

def test_the_page_is_the_top_card_and_five_folded_sections_in_their_order(client):
    page = client.get("/settings")

    html = page.text
    assert page.status_code == 200 and '<h1 class="page-heading">Настройки</h1>' in html
    assert menu_item(html, "/settings") == ("Настройки", True) and html.count('aria-current="page"') == 1
    assert re.findall(r'<span class="section-name">([^<]*)</span>', html) == [
        "Сообщения", "Игры", "Сериалы", "Копии и выгрузка", "Приложение и вход"
    ]
    assert re.findall(r'class="card settings-section section-(\w+)"', html) == ["messages", "games", "series", "copies", "app"]
    assert html.index('id="settings-now"') < html.index("section-messages") and unfolded(html) == []
    assert 'role="alert"' not in html and 'class="error"' not in html


@pytest.mark.parametrize("key", ["messages", "games", "series", "copies", "app"])
def test_open_unfolds_the_section_it_names(client, key):
    assert unfolded(client.get(f"/settings?open={key}").text) == [key]


@pytest.mark.parametrize("garbage", ["", "nothing", "Messages", "<b>", "nothing&open=x"])
def test_an_unknown_key_of_open_unfolds_nothing(client, garbage):
    page = client.get(f"/settings?open={garbage}")

    assert page.status_code == 200 and unfolded(page.text) == [] and "<b>" not in page.text


def test_the_box_of_a_fold_sends_nothing_and_stands_before_its_heading_and_body(client):
    block = settings_section(client.get("/settings").text, "messages")

    box = re.search(r'<input class="fold[^>]*>', block).group(0)
    assert "name=" not in box and "hx-" not in box and 'autocomplete="off"' in box
    assert re.search(r'<input class="fold[^>]*>\s*<h2 class="section-head"><label for="fold-messages">.*?</label></h2>\s*'
                     r'<div class="section-body" id="fold-messages-body">', block, re.S)
    assert block.index(box) < block.index("<form")


def test_the_lines_say_what_is_chosen_in_each_section(client):
    html = client.get("/settings").text

    assert line(html, "messages") == "Вс–Чт сводкой в 15:00 · тихо 21:00–07:30"
    assert line(html, "games") == "ПК, PS5 · Израиль" and line(html, "series") == "Часть после перерыва в 6 недель"
    assert line(html, "copies") == "Копий пока нет" and line(html, "app") == "Вход открыт на 1 устройстве"
    assert '<span class="whole">21:00–07:30</span>' in html and '<span class="whole">PS5</span>' in html


def test_the_fields_show_the_defaults_the_zone_of_the_launch_file_first(client, tracker):
    view = run(tracker.settings())

    html = client.get("/settings").text

    assert chosen(html, "timezone") == "" and f'<option value="" selected>{view.default_label}</option>' in html
    assert view.default_label == "Как в файле настроек запуска: Europe/Moscow (UTC+3)"
    assert checked_days(html) == sorted(view.workdays) and clocks(html) == ["15:00", "21:00", "07:30"]
    assert chosen(html, "part_gap_weeks") == "6" and chosen(html, "store_country") == "il"
    assert platform_boxes(html) == [
        ("pc", True), ("ps5", True), ("xbox_series", False), ("switch_2", False), ("switch", False), ("meta_quest", False)
    ]
    assert "Журнал бота пишет время" not in html


def test_the_lists_and_the_captions_of_the_fields(client):
    html = client.get("/settings").text

    weeks = re.search(r'<select id="part_gap_weeks".*?</select>', html, re.S).group(0)
    languages = re.search(r'<select id="language".*?</select>', html, re.S).group(0)
    assert re.findall(r'<option value="(\w\w)"[^>]*>([^<]*)</option>', languages) == [("ru", "Русский"), ("en", "English")]
    assert MAX_WEEKS == MAX_PART_GAP_WEEKS  # the list offers what the core takes
    assert re.findall(r'value="(\d+)"', weeks) == [str(number) for number in range(1, MAX_WEEKS + 1)]
    for label in ("1 неделю", "2 недели", "5 недель", "21 неделю", "52 недели"):
        assert f">{label}</option>" in weeks
    assert re.findall(r'<option value="\w\w"[^>]*>([^<]*)</option>', html.replace(weeks, "").replace(languages, "")) == [
        str(country.label) for country in STORE_COUNTRIES.values()
    ]
    for label in ("ПК", "PlayStation 5", "Xbox Series X|S", "Nintendo Switch 2", "Nintendo Switch", "Meta Quest"):
        assert f"> {label}</label>" in html
    for name in ("summary_at", "timezone", "store_country", "part_gap_weeks"):
        assert f'<label class="settings-caption" for="{name}">' in html, name
    for day, full in (("Пн", "Понедельник"), ("Вс", "Воскресенье")):
        assert f'aria-label="{full}"' in html and f'<span aria-hidden="true">{day}</span>' in html
    assert 'aria-label="Тихие часы: с"' in field(html, "quiet_from") and 'aria-label="Тихие часы: до"' in field(html, "quiet_until")


def test_each_group_is_a_form_of_its_own_sent_by_its_change_and_the_hours_after_a_pause(client):
    html = client.get("/settings").text

    forms = dict(re.findall(r'<form class="settings-group" method="post" action="/settings/save/(\w+)"([^>]*)>', html))
    assert list(forms) == [*GROUPS, "language"]  # the last section has one group
    for group, attributes in forms.items():
        trigger = "change delay:700ms, submit" if group == "hours" else "change, submit"
        assert f'hx-post="/settings/save/{group}" hx-trigger="{trigger}" hx-target="#slot-{group}"' in attributes
        assert 'hx-sync="#settings:queue all"' in attributes and 'autocomplete="off"' in attributes
        assert slot(html, group) == ""
    assert '<div id="settings">' in html and '<div id="settings-notice"></div>' in html


def test_the_button_save_is_only_for_a_browser_without_scripts_and_the_test_forms_are_gone(client):
    html = client.get("/settings").text

    assert html.count("<noscript>") == len(GROUPS) + 2 == html.count("Сохранить")  # and «Профиль Steam», the language
    assert "Сохранить" not in re.sub(r"<noscript>.*?</noscript>", "", html, flags=re.S)
    for word in ("Тестовое событие", "Проверка правил", "Прислать", "test-event", "delivery-check"):
        assert word not in html, word
    assert client.post("/settings/test-event", data={"sample": "ping"}).status_code == 404
    assert client.post("/settings/delivery-check", data={"check": "friday"}).status_code == 404


def test_the_page_shows_what_is_stored_and_says_the_log_keeps_the_zone_of_the_launch_file(client, tracker):
    run(tracker.save_settings(SettingsChange("Asia/Tokyo", [0, 4], "16:00", "22:00", "06:00", "8", ["pc", "xbox_series"], "us")))

    html = client.get("/settings").text

    assert chosen(html, "timezone") == "Asia/Tokyo" and '<option value="Asia/Tokyo" selected>Asia/Tokyo (UTC+9)</option>' in html
    assert checked_days(html) == [0, 4] and clocks(html) == ["16:00", "22:00", "06:00"]
    assert chosen(html, "part_gap_weeks") == "8" and chosen(html, "store_country") == "us"
    assert slot(html, "zone") == (
        '<p class="hint">Журнал бота пишет время по поясу из файла настроек запуска (Europe/Moscow)</p>'
    )
    assert "Сейчас пт, 30 окт, 04:10" in html  # Thursday 22:10 in Moscow is Friday 04:10 in Tokyo


def test_the_zone_of_the_launch_file_chosen_by_name_needs_no_note_on_the_log(client, tracker):
    run(tracker.save_settings(SettingsChange(tz_name="Europe/Moscow")))

    html = client.get("/settings").text

    assert chosen(html, "timezone") == "Europe/Moscow" and "Журнал бота пишет время" not in html


class FakeCore:
    """Only what the page asks: a view with a zone nobody would write in a form."""

    def __init__(self, view):
        self.view = view

    async def settings(self):
        return self.view

    async def overview(self):
        raise RuntimeError("not needed")

    async def backup_block(self, host=""):
        return BackupBlock("Копий базы на этом ПК пока нет.", "")

    async def steam_wishlist(self):
        return WishlistBlock()

    async def translation(self):
        return TranslationBlock()


def test_a_zone_from_the_database_is_text_on_the_page_not_markup(tmp_path):
    evil = "<script>alert(1)</script>"
    view = SettingsView(
        tz_name=evil, default_tz_name="Europe/Moscow", zones=(ZoneOption(evil, f"{evil} (UTC+0)"),),
        default_label="Как в файле настроек запуска: Europe/Moscow (UTC+3)", workdays=frozenset({0}), summary_at="15:00",
        quiet_from="21:00", quiet_until="07:30", part_gap_weeks=6, now=NowWords("сейчас", "Выходной"),
        saved=SettingsChange(evil, [0], "15:00", "21:00", "07:30", "6", ["pc"], "il"), platforms_short=("<i>ПК</i>",),
        platforms=(Choice("pc", "<b>ПК</b>"),), countries=(Choice("il", "Израиль"),),
    )
    client = make_client(FakeCore(view), tmp_path)

    html = client.get("/settings").text

    assert "<script>alert(1)" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<i>ПК" not in html and "<b>ПК" not in html
    assert len(re.findall(r"<script", html)) == 3  # only the page's own tags: HTMX, copy.js and outside.js


# ---- the top card -------------------------------------------------------------------

def top_card(html):
    """The three lines of the top card."""
    block = re.search(r'<section id="settings-now".*?</section>', html, re.S).group(0)
    return re.findall(r"<p class=[^>]*>([^<]*)</p>", block)


def test_the_top_card_says_when_the_new_comes_the_facts_of_the_minute_and_the_bot(client, tracker):
    assert top_card(client.get("/settings").text) == [
        "Тихие часы: новое придёт сводкой завтра в 07:30", "Сейчас чт, 29 окт, 22:10 · в списке пока нет тайтлов",
        "Бот подключён к Telegram",
    ]

    run(tracker.set_delivery_rules(workdays=[], quiet_from="00:00", quiet_until="00:00"))

    assert top_card(client.get("/settings").text)[0] == "Выходной: новое придёт сразу"
    assert "в списке пока нет тайтлов" not in client.get("/nowhere").text  # only here


def test_a_core_that_does_not_answer_the_status_says_no_data_and_the_page_opens(client, tracker, monkeypatch, caplog):
    async def broken():
        raise RuntimeError("database is locked")

    monkeypatch.setattr(tracker, "overview", broken)
    with caplog.at_level(logging.ERROR):
        page = client.get("/settings")

    assert page.status_code == 200 and top_card(page.text)[1] == "Сейчас чт, 29 окт, 22:10 · нет данных из базы"
    assert any("no data from the database" in record.getMessage() for record in caplog.records)


# ---- a change that is saved ---------------------------------------------------------------

class Spy:
    """Remembers what the page gave the core to store, then lets the core do it."""

    def __init__(self, tracker, monkeypatch):
        self.changes = []
        real = tracker.save_settings

        async def save_settings(change):
            self.changes.append(change)
            await real(change)

        monkeypatch.setattr(tracker, "save_settings", save_settings)


CHANGES = {
    "days": SettingsChange(workdays=[1, 2]),
    "hours": SettingsChange(summary_at="16:00", quiet_from="22:00", quiet_until="06:00"),
    "zone": SettingsChange(tz_name="Asia/Tokyo"),
    "platforms": SettingsChange(my_platforms=["pc", "xbox_series"]),
    "country": SettingsChange(store_country="us"),
    "parts": SettingsChange(part_gap_weeks="8"),
}
NEW_LINES = {
    "days": "Вт, Ср сводкой в 15:00 · тихо 21:00–07:30", "hours": "Вс–Чт сводкой в 16:00 · тихо 22:00–06:00",
    "zone": "Вс–Чт сводкой в 15:00 · тихо 21:00–07:30", "platforms": "ПК, Xbox Series X|S · Израиль",
    "country": "ПК, PS5 · США", "parts": "Часть после перерыва в 8 недель",
}


@pytest.mark.parametrize("group", GROUPS)
def test_a_change_gives_the_core_its_own_fields_only_also_when_others_are_sent_by_hand(client, tracker, monkeypatch, group):
    spy = Spy(tracker, monkeypatch)
    everything = {name: value for data, _ in GROUPS.values() for name, value in data.items()}

    save(client, group, headers=HTMX)
    save(client, group, data=everything, headers=HTMX)

    assert spy.changes == [CHANGES[group]] * 2


@pytest.mark.parametrize("group", GROUPS)
def test_a_saved_change_with_htmx_brings_the_pieces_and_never_the_fields(client, group):
    section = GROUPS[group][1]

    answer = save(client, group, headers=HTMX)

    html = without_icons(answer.text)
    assert answer.status_code == 200 and "<html" not in html
    for piece in ('<div id="settings-notice" hx-swap-oob="true">', f'<span id="line-{section}" class="section-line" hx-swap-oob="true">'):
        assert html.count(piece) == 1, piece
    assert re.search(r'<section id="settings-now"[^>]* hx-swap-oob="true">', html) and len(top_card(html)) == 3
    assert html.count("hx-swap-oob") == 3 and notice_markup("Сохранено") in html
    assert line(html, section) == NEW_LINES[group] == line(client.get("/settings").text, section)
    for tag in ("<form", "<input", "<select", 'class="error"'):
        assert tag not in html
    assert "Сохранено" not in client.get("/settings").text  # nothing waits for the next page


def for_the_slot(answer):
    """What stands in the answer before the pieces out of band: it goes to the slot."""
    return without_icons(answer.text).split('<div id="settings-notice"')[0].strip()


def test_the_slot_of_a_saved_change_is_empty_but_for_the_note_of_the_zone(client):
    assert for_the_slot(save(client, "country", headers=HTMX)) == ""
    assert for_the_slot(save(client, "zone", headers=HTMX)) == (
        '<p class="hint">Журнал бота пишет время по поясу из файла настроек запуска (Europe/Moscow)</p>'
    )
    assert for_the_slot(save(client, "country", headers=HTMX)) == ""  # the note is the answer of the zone alone
    assert for_the_slot(save(client, "zone", data={"timezone": ""}, headers=HTMX)) == ""


@pytest.mark.parametrize("group", GROUPS)
def test_without_htmx_a_change_goes_back_to_its_section_unfolded_and_says_saved_once(client, group):
    answer = save(client, group)

    assert answer.status_code == 303 and answer.headers["location"] == f"/settings?open={GROUPS[group][1]}"
    page = client.get(answer.headers["location"]).text
    assert unfolded(page) == [GROUPS[group][1]] and line(page, GROUPS[group][1]) == NEW_LINES[group]
    assert notice_markup("Сохранено") in without_icons(page) and page.count("Сохранено") == 1
    assert "Сохранено" not in client.get("/settings").text


def test_a_value_that_is_no_day_is_dropped_by_the_page_and_no_box_is_no_working_day(client, tracker, monkeypatch):
    spy = Spy(tracker, monkeypatch)

    save(client, "days", data={"workday": ["3", "7", "x", "", "-1", "3", "1"]}, headers=HTMX)
    answer = save(client, "days", data={}, headers=HTMX)

    assert [change.workdays for change in spy.changes] == [[1, 3], []]
    assert run(tracker.settings()).workdays == frozenset()
    assert line(answer.text, "messages") == "Всегда сразу · тихо 21:00–07:30"


def test_the_first_line_of_the_list_clears_a_zone_chosen_before(client, tracker):
    save(client, "zone", headers=HTMX)
    assert run(tracker.settings()).tz_name == "Asia/Tokyo"

    answer = save(client, "zone", data={"timezone": ""}, headers=HTMX)

    assert run(tracker.settings()).tz_name is None and "Сейчас чт, 29 окт, 22:10" in answer.text


def test_the_platforms_come_back_in_the_order_of_the_table(client, tracker):
    save(client, "platforms", data={"platform": ["meta_quest", "xbox_series", "pc"]}, headers=HTMX)

    html = client.get("/settings").text
    assert [value for value, checked in platform_boxes(html) if checked] == ["pc", "xbox_series", "meta_quest"]
    assert run(tracker.settings()).saved.my_platforms == ["pc", "xbox_series", "meta_quest"]


# ---- a change that is refused ----------------------------------------------------------------

REFUSED = [
    ("zone", {"timezone": "Mars/Base"}, "Такого часового пояса нет — выберите его из списка"),
    ("hours", {**CLASHING, "summary_at": "25:00"}, "Час сводки: время пишется так — 15:00"),
    ("hours", {**CLASHING, "summary_at": ""}, "Час сводки: время пишется так — 15:00"),
    ("hours", {**CLASHING, "quiet_from": "abc"}, "Тихие часы: время пишется так — 21:00"),
    ("hours", {}, "Час сводки: время пишется так — 15:00"),
    ("hours", CLASHING, CLASH),
    ("parts", {"part_gap_weeks": "53"}, "Части сезона: число недель — целое, от 1 до 52"),
    ("parts", {}, "Части сезона: число недель — целое, от 1 до 52"),
    ("platforms", {}, "Мои платформы: отметьте хотя бы одну платформу"),
    ("platforms", {"platform": ["pc", "playstation_4"]}, "Мои платформы: выберите платформы из списка"),
    ("country", {"store_country": "xx"}, "Страна магазинов: выберите страну из списка"),
    ("country", {}, "Страна магазинов: выберите страну из списка"),
]


@pytest.mark.parametrize("group, data, sentence", REFUSED)
def test_a_refusal_with_htmx_is_the_red_line_and_takes_an_earlier_notice_away(client, tracker, group, data, sentence):
    before = run(tracker.settings())

    answer = save(client, group, data=data, headers=HTMX)

    html = without_icons(answer.text)
    assert answer.status_code == 200 and for_the_slot(answer) == error_markup(sentence)
    assert '<div id="settings-notice" hx-swap-oob="true"></div>' in html
    assert html.count("hx-swap-oob") == 1 and "settings-now" not in html and "section-line" not in html
    assert run(tracker.settings()) == before


@pytest.mark.parametrize("group, data, sentence", REFUSED)
def test_a_refusal_without_htmx_is_the_page_with_a_400_and_the_line_in_the_slot_of_its_group(client, tracker, group, data, sentence):
    before = run(tracker.settings())

    answer = save(client, group, data=data)

    html = answer.text
    assert answer.status_code == 400 and unfolded(html) == [GROUPS[group][1]] and "Сохранено" not in html
    assert slot(html, group) == error_markup(sentence) and html.count('role="alert"') == 1
    assert line(html, "messages") == "Вс–Чт сводкой в 15:00 · тихо 21:00–07:30"  # what is stored, not what was typed
    assert run(tracker.settings()) == before


def test_what_was_typed_stays_in_the_fields_of_a_refused_group_and_the_others_show_the_store(client):
    save(client, "country", headers=HTMX)

    html = save(client, "hours", data=CLASHING).text

    assert clocks(html) == ["22:00", "21:00", "07:30"] and chosen(html, "store_country") == "us"
    assert not any(checked for _, checked in platform_boxes(save(client, "platforms", data={}).text))
    assert clocks(client.get("/settings").text) == ["15:00", "21:00", "07:30"]  # a reload shows the store


def test_a_clash_passes_once_the_quiet_hours_are_moved(client):
    save(client, "hours", data=CLASHING, headers=HTMX)

    answer = save(client, "hours", data={**CLASHING, "quiet_from": "23:00"}, headers=HTMX)

    assert 'class="error"' not in answer.text and line(answer.text, "messages") == "Вс–Чт сводкой в 22:00 · тихо 23:00–07:30"


def test_what_was_typed_is_never_echoed_as_markup(client):
    evil = '"><script>alert(1)</script>'
    typed = {"hours": {"summary_at": evil, "quiet_from": evil, "quiet_until": evil}, "zone": {"timezone": evil},
             "platforms": {"platform": [evil]}, "country": {"store_country": evil}, "parts": {"part_gap_weeks": evil}}

    for group, data in typed.items():
        for headers in (HTMX, None):
            assert "<script>alert" not in save(client, group, data=data, headers=headers).text, group


@pytest.mark.parametrize("headers", [HTMX, None])
def test_an_unknown_group_is_a_404_and_the_old_address_of_the_form_is_closed(client, tracker, headers):
    before = run(tracker.settings())

    assert client.post("/settings/save/nothing", data={"workday": ["1"]}, headers=headers).status_code == 404
    old = client.post("/settings", data={"workday": ["1"]}, headers=headers)

    assert old.status_code == 405 and "Так не открывается" in old.text and run(tracker.settings()) == before


# ---- the net ----------------------------------------------------------------

def test_an_unexpected_error_is_a_sentence_with_a_link_to_refresh_the_page(client, tracker, monkeypatch, caplog):
    async def broken(*args):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(tracker, "settings", broken)
    monkeypatch.setattr(tracker, "save_settings", broken)

    for response in (client.get("/settings"), save(client, "days")):
        assert response.status_code == 500 and "Не получилось" in response.text
        assert '<a class="button-link main" href="/settings">' in response.text and "Обновить</a>" in response.text
    in_place = save(client, "days", headers=HTMX)
    assert in_place.status_code == 200 and "<html" not in in_place.text
    assert 'class="error"' in in_place.text and '<a href="/settings">Обновить</a>' in in_place.text
    assert any("unexpected error" in record.getMessage() for record in caplog.records)


# ---- the Telegram warning -------------------------------------------------------

def test_while_the_bot_is_not_connected_the_warning_stands_at_the_top_of_every_page(tracker, tmp_path):
    down = [True]
    client = make_client(tracker, tmp_path, telegram_down=lambda: down[0])

    on_page = client.get("/settings").text
    on_other = client.get("/nowhere").text
    fragment = client.get("/telegram-note")

    for html in (on_page, on_other, fragment.text):
        assert TELEGRAM_DOWN in html
    assert '<p class="bot-state bot-down">Бот не подключён к Telegram</p>' in on_page
    assert 'id="telegram-note"' in fragment.text and 'hx-trigger="every 60s"' in fragment.text and "<html" not in fragment.text
    assert f'<p class="telegram-warning"><span>{TELEGRAM_DOWN}</span></p>' in without_icons(fragment.text)
    assert 'role="alert"' not in re.search(r'<div id="telegram-note".*?</div>', on_other, re.S).group(0)
    assert "в списке" not in fragment.text  # only the warning
    down[0] = False  # the bot connected: the next refresh of the block drops the warning
    empty = client.get("/telegram-note").text
    assert '<div id="telegram-note" hx-get="/telegram-note" hx-trigger="every 60s" hx-swap="outerHTML"></div>' in empty
    assert TELEGRAM_DOWN not in client.get("/settings").text


def test_without_the_trouble_there_is_no_sentence(client):
    assert TELEGRAM_DOWN not in client.get("/settings").text and TELEGRAM_DOWN not in client.get("/telegram-note").text


def test_the_login_page_never_shows_the_sentence(tracker, tmp_path):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "s", tracker=tracker, telegram_down=lambda: True
    )
    anonymous = TestClient(app, follow_redirects=False)

    assert TELEGRAM_DOWN not in anonymous.get("/login").text
    assert TELEGRAM_DOWN not in anonymous.post("/login", data={"password": "wrong password"}).text


def test_the_sentence_does_not_wait_for_the_core(tmp_path):
    client = make_client(None, tmp_path, telegram_down=lambda: True)  # no tracker

    assert TELEGRAM_DOWN in client.get("/nowhere").text and TELEGRAM_DOWN in client.get("/telegram-note").text


# ---- «Приложение и вход»: the sign-in ------------------------------------

def test_the_block_sign_in_has_both_buttons_and_the_new_hint(client):
    block = settings_section(without_icons(client.get("/settings").text), "app")

    assert '<form method="post" action="/logout"><button type="submit" class="secondary">Выйти</button></form>' in block
    assert ('<form method="post" action="/settings/sign-out-everywhere"><button type="submit" class="danger-outline">'
            "Выйти на всех устройствах</button></form>") in block
    assert ("«Выйти» — только на этом устройстве. После «Выйти на всех устройствах» пароль нужно ввести заново "
            "везде.") in block


TMDB_ASKS = "This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB."


@pytest.mark.parametrize("spoken, heading, lines", [
    (Language.RU, "Источники данных", [
        f'<p lang="en">{TMDB_ASKS}</p>', "<p>Приложение берёт данные из TMDB, но TMDB его не одобряла и не проверяла</p>",
        "<p>Аниме — Shikimori и AniList, игры — IGDB и Steam, русификаторы — ZoG. Трекер не связан ни с кем из них</p>",
    ]),
    (Language.EN, "Data sources", [
        f"<p>{TMDB_ASKS}</p>",
        "<p>Anime: Shikimori and AniList. Games: IGDB and Steam. The tracker is not affiliated with any of them</p>",
    ]),
])
def test_the_sources_of_the_data_stand_last_as_tmdb_asks(client, spoken, heading, lines):
    language.choose(spoken)

    block = settings_section(client.get("/settings").text, "app").split('<div class="section-part data-sources">')[1]

    assert f'<h3 class="settings-caption">{heading}</h3>' in block and re.findall(r"<p.*?</p>", block) == lines
    assert re.search(
        r'<a class="tmdb-logo" href="https://www.themoviedb.org" target="_blank" rel="noopener" data-outside>'
        r'<img src="/static/tmdb.svg\?v=\w{12}" alt="TMDB" width="154" height="20"></a>', block,
    )
    assert "<form" not in block and "section-part" not in block  # nothing after it


def test_the_logout_of_settings_ends_the_sign_in(client):
    response = client.post("/logout")

    assert response.status_code == 303 and response.headers["location"] == "/login"
    assert client.get("/settings").status_code == 303  # signed out


# ---- rule 10 and the shape of the page -------------------------------------

def test_the_page_is_closed_without_a_sign_in_and_a_foreign_origin_cannot_save(client, tracker, tmp_path):
    anonymous = TestClient(
        create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "s2", tracker=tracker),
        follow_redirects=False,
    )
    before = run(tracker.settings())

    assert anonymous.get("/settings").status_code == 303 and save(anonymous, "days").status_code == 303
    press = save(anonymous, "days", headers=HTMX)
    foreign = save(client, "days", headers={"Origin": "http://evil.example"})

    assert press.status_code == 401 and press.headers["hx-redirect"] == "/login"
    assert foreign.status_code == 403 and run(tracker.settings()) == before


def test_the_page_reaches_the_core_through_the_facade_only_and_the_templates_have_no_script_or_style():
    tree = ast.parse((WEB / "settings.py").read_text(encoding="utf-8"))
    from_core = [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("app.tracker")]
    assert from_core == ["app.tracker.core"]
    for name in ("settings.html", "settings_pieces.html", "settings_saved.html", "telegram_note.html"):
        text = (WEB / "templates" / name).read_text(encoding="utf-8")
        assert "<script" not in text and "style=" not in text and "onclick" not in text, name


def test_the_addresses_are_the_names_of_the_routes_not_written_lines(client):
    page = client.get("/settings").text

    assert f'href="{client.app.url_path_for("settings")}" aria-current="page"' in page
    assert '"/settings' not in (WEB / "templates" / "settings.html").read_text(encoding="utf-8")
    assert (WEB / "settings.py").read_text(encoding="utf-8").count('"/settings"') == 1  # the route that is the address


def test_a_refused_group_is_marked_by_the_style_while_its_slot_holds_the_red_line():
    css = (WEB / "static" / "style.css").read_text(encoding="utf-8")

    assert '.settings-group:has(.group-slot .error) :is(input[type="time"], input[type="text"], select, input.box, .day span)' in css
    assert ".fold:not(:checked) ~ .section-body { display: none; }" in css
    for gone in (".settings-form", ".test-form", ".bot-tests", ".now-line", ".part-gap"):
        assert gone not in css, gone
