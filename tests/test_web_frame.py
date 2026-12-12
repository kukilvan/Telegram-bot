"""The frame of every page (ticket 02 of 9.2c · 1): the menu — six items in their order, four with an icon, the open one,
the badge of «Входящие» —, the page heading of the six pages of the menu, «Выйти» only in Settings, and the notice with
the attributes of its life on the page and in the fragments of the card and the feed."""

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from jinja2 import Environment, FileSystemLoader

from app.runtime import Health
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.web import create_web_app
from app.web.app import static_address
from app.web.menu import SECTIONS, badge_text, with_inbox_count
from web_helpers import NOTICE_ATTRIBUTES, menu_item, notice_markup, without_icons

PASSWORD = "correct horse battery"
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
TEMPLATES = Path(__file__).resolve().parent.parent / "app" / "web" / "templates"
HTMX = {"HX-Request": "true"}
PAGES = [("/", "Лента"), ("/list", "Список"), ("/search", "Поиск"), ("/inbox", "Входящие"), ("/archive", "Архив"),
         ("/settings", "Настройки")]


class FakeSender:
    async def send(self, message, actions=()):
        pass


@pytest.fixture
def tracker():
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: NOW, sender=FakeSender(), sources={},
        default_tz=ZoneInfo("Europe/Moscow"),
    )


@pytest.fixture
def client(tracker, tmp_path):
    app = create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker)
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def nav(html):
    return html.split('<nav class="menu"', 1)[1].split("</nav>", 1)[0]


# ---- the menu ---------------------------------------------------------------------------------------------------

def test_the_menu_has_six_items_in_their_order_four_with_an_icon_and_two_words(client):
    menu = nav(client.get("/list").text)
    items = re.findall(r'<a class="menu-item (menu-\w+-item)" href="([^"]*)"', menu)

    assert [address for _, address in items] == [address for address, _ in PAGES]
    assert [kind for kind, _ in items] == ["menu-word-item"] * 2 + ["menu-icon-item"] * 4
    assert menu.count("<svg") == 4 and menu.count('<span class="menu-glyph">') == 4
    assert [section.icon for section in SECTIONS] == ["", "", "search", "inbox", "archive", "settings"]


@pytest.mark.parametrize("address, word", PAGES)
def test_the_open_page_is_marked_in_the_menu_and_only_it(client, address, word):
    html = client.get(address).text

    assert menu_item(html, address) == (word, True) and html.count('aria-current="page"') == 1


def test_the_top_bar_has_the_name_of_the_app_as_a_link_to_the_feed(client):
    html = client.get("/archive").text

    assert '<header class="top">\n    <a class="brand" href="/">Трекер</a>' in html
    assert "Трекер релизов</span>" not in html  # the old site name is gone


@pytest.mark.parametrize("count, shown", [(None, ""), (0, ""), (-1, ""), (1, "1"), (3, "3"), (99, "99"), (100, "99+"),
                                          (120, "99+")])
def test_the_badge_text(count, shown):
    assert badge_text(count) == shown


def test_the_badge_goes_to_the_inbox_only_and_the_labels_stay():
    sections = with_inbox_count(SECTIONS, 120)

    assert [section.label for section in sections] == [section.label for section in SECTIONS]
    assert [section.badge for section in sections] == ["", "", "", "99+", "", ""]
    assert with_inbox_count(SECTIONS, 0) == list(SECTIONS) == with_inbox_count(SECTIONS, None)


def test_the_badge_is_for_the_eye_and_the_name_reads_the_count(client, monkeypatch, tracker):
    async def three():
        return 3

    monkeypatch.setattr(tracker, "inbox_count", three)
    html = client.get("/").text

    assert ('<span class="menu-word">Входящие</span><span class="visually-hidden"> (3)</span>'
            '<span class="badge" aria-hidden="true">3</span>') in html
    assert menu_item(html, "/inbox") == ("Входящие (3)", False)


# ---- the page heading -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("address, word", PAGES)
def test_the_six_pages_have_the_page_heading_outside_the_card_and_no_heading_in_it(client, address, word):
    html = client.get(address).text
    main = html.split("<main>", 1)[1]

    # the heading row: the Список (with «⋯» at its right, spec 9.2c · 4, 2.2) and the Архив keep it seen on the PC
    seen = " page-top-seen" if address in ("/list", "/archive") else ""
    assert main.lstrip().startswith(f'<div class="page-top{seen}"><h1 class="page-heading">{word}</h1>')
    assert html.count("<h1") == 1 and f"<h1>{word}</h1>" not in html


# ---- «Выйти» --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("address", ["/", "/list", "/search", "/inbox", "/archive", "/nowhere"])
def test_sign_out_is_on_no_page_but_settings(client, address):
    html = client.get(address).text

    assert 'action="/logout"' not in html and "Выйти" not in html


def test_settings_has_the_form_of_the_logout(client):
    assert '<form method="post" action="/logout">' in client.get("/settings").text


# ---- the notice -------------------------------------------------------------------------------------------------

def test_the_notice_of_a_page_floats_with_its_life(client, tracker):
    client.post("/settings", data={"timezone": "", "summary_at": "15:00", "quiet_from": "23:00", "quiet_until": "08:00",
                                   "part_gap_weeks": "6", "platform": ["pc"], "store_country": "il"})

    html = client.get("/settings").text

    assert notice_markup("Сохранено") in without_icons(html)
    assert re.search(r'<p class="notice" role="status"[^>]*><svg class="icon"', html)  # the check icon before the words


def test_the_feed_fragment_carries_the_notice_with_its_life(client):
    answer = client.post("/feed/follow", data={"kind": "nothing", "external_id": "1"}, headers=HTMX)

    assert answer.status_code == 200 and '<div id="feed">' in answer.text and "<html" not in answer.text
    assert notice_markup("Такого типа нет") in without_icons(answer.text)


def test_the_card_and_the_feed_draw_their_notice_with_the_one_macro():
    card = (TEMPLATES / "card_body.html").read_text(encoding="utf-8")
    feed = (TEMPLATES / "feed_body.html").read_text(encoding="utf-8")
    macros = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=True).get_template("macros.html").module

    assert "{{ notice(card_notice) }}" in card and "{{ notice(feed_notice) }}" in feed
    assert NOTICE_ATTRIBUTES in str(macros.notice("x"))
    # a page that scrolls to a place as it opens («Входящие» with `open`): its own scroll does not take the notice away
    assert NOTICE_ATTRIBUTES.replace(", scroll from:window once", "") in str(macros.notice("x", scrolled=True))
    for text in (card, feed):
        assert 'class="notice"' not in text


def test_the_login_farewell_stays_in_its_card_and_does_not_float(tmp_path, tracker):
    anonymous = TestClient(
        create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "s", tracker=tracker),
        follow_redirects=False,
    )

    html = without_icons(anonymous.get("/login?out=everywhere").text)

    assert '<p class="farewell" role="status"><span>Вы вышли на всех устройствах. Войдите снова.</span></p>' in html
    assert "notice-seen" not in html


# ---- the style's address; the forms of Settings keep the place on the page --------------------------------------

def test_the_style_is_asked_by_an_address_that_changes_with_the_sheet(client, tmp_path):
    html = client.get("/").text
    sheet = (TEMPLATES.parent / "static" / "style.css").read_bytes()
    (tmp_path / "style.css").write_bytes(b"a {}")
    before = static_address("style.css", tmp_path)
    (tmp_path / "style.css").write_bytes(b"a { color: red; }")

    assert f'<link rel="stylesheet" href="/static/style.css?v={hashlib.sha256(sheet).hexdigest()[:12]}">' in html
    assert static_address("style.css", tmp_path) != before
    assert client.get("/static/style.css?v=0").status_code == 200


def test_the_three_forms_that_come_back_to_settings_are_boosted_and_the_sign_outs_are_not(client):
    html = client.get("/settings").text
    boosted = re.findall(r'<form[^>]*action="([^"]*)"[^>]*hx-boost="true"', html)

    assert boosted == ["/settings", "/settings/backup"]  # «Отключить Google Drive» is boosted too, shown when connected
    assert 'action="/settings/google-drive/disconnect" hx-boost="true"' in (TEMPLATES / "settings.html").read_text(
        encoding="utf-8").replace("{{ drive_disconnect_address }}", "/settings/google-drive/disconnect")
    assert '"scrollIntoViewOnBoost": false' in html  # HTMX keeps the place where the owner was


BOOSTED = {"HX-Request": "true", "HX-Boosted": "true"}


def test_a_boosted_save_goes_back_to_the_page_and_a_refused_one_is_a_page_with_200(client):
    saved = client.post("/settings", data={"timezone": "", "workday": ["0"], "summary_at": "15:00", "quiet_from": "23:00",
                                           "quiet_until": "08:00", "part_gap_weeks": "6", "platform": ["pc"],
                                           "store_country": "il"}, headers=BOOSTED)
    page = client.get("/settings", headers=BOOSTED)
    refused = client.post("/settings", data={"timezone": "", "summary_at": "", "quiet_from": "23:00", "quiet_until": "08:00",
                                             "part_gap_weeks": "6", "platform": ["pc"], "store_country": "il"}, headers=BOOSTED)
    plain = client.post("/settings", data={"timezone": "", "summary_at": "", "quiet_from": "23:00", "quiet_until": "08:00",
                                           "part_gap_weeks": "6", "platform": ["pc"], "store_country": "il"})

    assert saved.status_code == 303 and saved.headers["location"] == "/settings"
    assert page.status_code == 200 and "<html" in page.text and notice_markup("Сохранено") in without_icons(page.text)
    assert refused.status_code == 200 and "<html" in refused.text and 'class="error"' in refused.text
    assert plain.status_code == 400


def test_a_boosted_request_is_no_press_for_a_fragment(client, tracker, monkeypatch):
    async def broken():
        raise RuntimeError("database is locked")

    monkeypatch.setattr(tracker, "settings", broken)
    answer = client.get("/settings", headers=BOOSTED)
    press = client.get("/settings", headers=HTMX)

    assert answer.status_code == 200 and "<html" in answer.text and "Не получилось" in answer.text  # the whole page
    assert "<html" not in press.text  # a press of HTMX still gets the fragment
