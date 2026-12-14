"""The block «Копии и выгрузка» of the settings page and «Сделать копию сейчас» (spec 2 of stage 7.1): the lines for each
state of the copies, the notice of every outcome of the press, the page behind the sign-in, a block that fails leaves the
rest of the page. On the real core with a file database in a temporary folder."""

import html
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.utils import backup
from app.web import create_web_app
from web_helpers import notice_markup, settings_section, without_icons

PASSWORD = "correct horse battery"
MOSCOW = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 10, 29, 19, 10, tzinfo=timezone.utc)  # Thursday 22:10 in Moscow
WALL = datetime(2026, 10, 29, 19, 10, 5)  # the clock of the names of the copies (naive UTC)
SAME_SECOND = "Копия уже делается — подождите несколько секунд."


class FakeSender:
    async def send(self, message, actions=()):
        pass


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "backups"


@pytest.fixture
def tracker(tmp_path):
    url = f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}"
    core = Tracker(create_session_factory(url), clock=lambda: NOW, sender=FakeSender(), default_tz=MOSCOW, database_url=url)
    core._backups.utc_clock = lambda: WALL
    return core


def sign_in(tracker, tmp_path):
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker)
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


@pytest.fixture
def client(tracker, tmp_path):
    return sign_in(tracker, tmp_path)


def put(folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(b"copy")


def unfolded(page: str) -> list[str]:
    return re.findall(r'id="fold-(\w+)"[^>]* checked>', page)


def section_line(html_text: str) -> tuple[bool, str]:
    """The line under the name of the section: whether it is red, and how it reads."""
    found = re.search(r'<span id="line-copies" class="section-line( trouble)?"[^>]*>([^<]*)</span>', html_text)
    return found.group(1) is not None, found.group(2)


def press(client):
    return client.post("/settings/backup", headers={"HX-Request": "true"})


def block_text(page: str) -> str:
    """The text of the section «Копии и выгрузка», its heading included."""
    return html.unescape(re.sub(r"<[^>]+>", " ", settings_section(page, "copies")))


def words(text: str) -> str:
    return " ".join(text.split())


def test_the_block_is_the_fourth_section_of_the_page(client, folder):
    put(folder, "tracker_db_20261029_045800Z.db")

    page = client.get("/settings").text

    assert page.index("section-series") < page.index("section-copies") < page.index("section-app")
    assert page.index('class="backup-line"') < page.index("Сделать копию сейчас")
    assert words(block_text(page)).startswith(
        "Копии и выгрузка Последняя — сегодня в 07:58 Копии базы: 1, последняя — сегодня в 07:58."
    )
    assert ("Копия делается сама раз в сутки и перед каждым обновлением базы. Как вернуть базу к копии — "
            "docs/backups.md.") in block_text(page)


def test_the_block_without_copies(client):
    assert "Копий базы пока нет: первая сделается в течение часа." in block_text(client.get("/settings").text)


def test_the_block_when_the_folder_cannot_be_read_and_the_rest_of_the_page_stays(client, folder):
    put(folder, "tracker_db_20261029_045800Z.db")

    with patch.object(Path, "iterdir", side_effect=PermissionError("denied")):
        response = client.get("/settings")

    assert response.status_code == 200
    page = response.text
    assert "Копии базы не прочитать — подробности в журнале." in block_text(page)
    assert "Сделать копию сейчас" in page and 'id="timezone"' in page and "Сохранить" in page


def test_the_block_is_not_lost_when_a_form_is_refused(client, folder):
    put(folder, "tracker_db_20261029_045800Z.db")

    response = client.post("/settings/save/zone", data={"timezone": "Nowhere/Land"})

    assert response.status_code == 400
    assert "Копии базы: 1" in block_text(response.text)


def test_the_press_makes_a_copy_and_the_page_says_so_once(client, folder):
    response = client.post("/settings/backup")

    assert response.status_code == 303 and response.headers["location"] == "/settings?open=copies"
    page = client.get(response.headers["location"]).text
    assert unfolded(page) == ["copies"]
    assert "Копия сделана: сегодня в 22:10." in page
    assert "Копии базы: 1, последняя — сегодня в 22:10." in block_text(page)
    assert [p.name for p in folder.iterdir()] == ["tracker_db_20261029_191005Z_manual.db"]
    assert "Копия сделана" not in client.get("/settings").text  # a notice is shown once


def test_the_press_with_htmx_brings_the_body_the_line_and_the_notice_and_nothing_else(client, folder):
    response = press(client)

    assert response.status_code == 200
    assert response.headers["hx-retarget"] == "#fold-copies-body" and response.headers["hx-reswap"] == "innerHTML"
    answer = without_icons(response.text)
    assert "Копии базы: 1, последняя — сегодня в 22:10." in answer and "<html" not in answer
    assert f'<div id="settings-notice" hx-swap-oob="true">{notice_markup("Копия сделана: сегодня в 22:10.")}' in answer
    assert '<span id="line-copies" class="section-line" hx-swap-oob="true">Последняя — сегодня в 22:10</span>' in answer
    assert answer.count("hx-swap-oob") == 2 and "<section" not in answer  # the fold stays as it is
    assert 'href="/settings/export.csv"' in answer and 'id="slot-copies"' in answer
    assert "Копия сделана" not in client.get("/settings").text  # said already, not kept for the next page


def test_the_press_is_sent_by_htmx_cannot_be_pressed_twice_and_is_a_plain_form_without_it(client):
    block = settings_section(client.get("/settings").text, "copies")

    assert ('<form method="post" action="/settings/backup" hx-post="/settings/backup" hx-target="#slot-copies" '
            'hx-disabled-elt="find button">') in block
    assert '<span class="idle">Сделать копию сейчас</span><span class="busy">Делаю копию…</span>' in block
    assert "hx-boost" not in block and "hx-sync" not in block  # a long copy holds no change of a setting


def test_a_failed_press_with_htmx_says_why_in_the_notice(client):
    with patch.object(backup, "create_manual_backup", side_effect=sqlite3.OperationalError("boom")):
        answer = press(client).text

    assert "Копия не сделана: ошибка, подробности в журнале." in answer
    assert '<span id="line-copies" class="section-line" hx-swap-oob="true">Копий пока нет</span>' in answer


def test_an_unexpected_error_of_the_press_stands_in_the_slot_under_the_buttons(client, tracker, monkeypatch):
    async def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(tracker, "make_backup_now", broken)

    response = press(client)

    assert response.status_code == 200 and "Не получилось" in response.text
    assert "hx-retarget" not in response.headers  # the press's own target: the slot


def test_the_line_of_the_folded_section_is_red_when_the_copies_cannot_be_read(client, folder):
    put(folder, "tracker_db_20261029_045800Z.db")
    assert section_line(client.get("/settings").text) == (False, "Последняя — сегодня в 07:58")

    with patch.object(Path, "iterdir", side_effect=PermissionError("denied")):
        assert section_line(client.get("/settings").text) == (True, "Копии базы не прочитать")


def test_a_press_in_the_same_second_says_it_is_already_working(client, folder):
    client.post("/settings/backup")
    client.get("/settings")

    client.post("/settings/backup")

    assert SAME_SECOND in client.get("/settings").text
    assert len(list(folder.iterdir())) == 1


def test_a_failed_press_says_why_and_the_page_still_opens(client, folder):
    with patch.object(backup, "create_manual_backup", side_effect=sqlite3.OperationalError("boom")):
        assert client.post("/settings/backup").status_code == 303

    page = client.get("/settings")
    assert page.status_code == 200
    assert "Копия не сделана: ошибка, подробности в журнале." in page.text


def test_the_press_is_closed_without_a_sign_in(tracker, tmp_path):
    health = Health()
    app = create_web_app(health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker)
    anonymous = TestClient(app, follow_redirects=False)

    response = anonymous.post("/settings/backup")

    assert response.status_code in (303, 401) and not Path(tmp_path / "backups").exists()
