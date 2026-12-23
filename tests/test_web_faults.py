"""The login, the message pages and the error details (ticket 03 of 9.2c · 1): `faults` — the code, the book, the text of
spec 7.4 on a frozen clock (cause, frames, masking, caps) —, «Не получилось» as a page and as the fragment of a press with
«Обновить» in the order of 7.5, the 500 handler, `/error-check`, the buttons of the message pages, the login card, the one
script of our own (rule 12) and the iPhone icon."""

import logging
import re
import struct
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import APIRouter, Request
from fastapi.testclient import TestClient

from app.runtime import Health
from app.utils.secrets_mask import MASK
from app.web import create_web_app, faults, pages
from web_helpers import without_icons

PASSWORD = "correct horse battery"
WEB = Path(__file__).resolve().parent.parent / "app" / "web"
NOW = datetime(2026, 12, 5, 11, 32, 7, tzinfo=timezone.utc)
STARTED = datetime(2026, 12, 5, 5, 32, 40, tzinfo=timezone.utc)
HTMX = {"HX-Request": "true"}
TOKEN = "123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


def no_tracker() -> RuntimeError:
    """A real exception raised inside `app/` (`pages.tracker_of`), with a `TimeoutError` as its context."""
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(web=SimpleNamespace(tracker=None))))
    try:
        try:
            raise TimeoutError("timed out")
        except TimeoutError:
            pages.tracker_of(request)
    except RuntimeError as exc:
        return exc
    raise AssertionError("no exception")


def raised(exc: BaseException, depth: int = 4) -> BaseException:
    """`exc` raised `depth` calls deep in this file: no frame under `app/`."""
    def level(n: int) -> None:
        if n == 0:
            raise exc
        level(n - 1)

    try:
        level(depth)
    except BaseException as caught:
        return caught
    raise AssertionError("no exception")


PRESS = faults.Asked("POST", "/card/12/status", press=True, page="/card/12")


# ---- faults: the code and the book ------------------------------------------------------------------------------

def test_the_code_is_four_characters_of_the_alphabet_without_look_alikes():
    codes = {faults.new_code() for _ in range(500)}

    assert all(len(code) == 4 and set(code) <= set(faults.ALPHABET) for code in codes)
    assert not set(faults.ALPHABET) & set("01OIL") and len(codes) > 400


def test_the_book_counts_by_key_and_keeps_the_first_moment():
    book = faults.FaultBook()

    assert book.note("KeyError app/x.py:1", NOW) == faults.Seen(1, NOW)
    assert book.note("KeyError app/x.py:1", NOW + timedelta(hours=1)) == faults.Seen(2, NOW)
    assert book.note("KeyError app/x.py:2", NOW).count == 1


def test_the_book_holds_200_keys_and_a_key_that_went_counts_anew():
    book = faults.FaultBook()
    for n in range(201):
        book.note(f"E {n}", NOW + timedelta(seconds=n))

    assert len(book) == 200
    assert book.note("E 0", NOW).count == 1  # the oldest went first
    assert book.note("E 200", NOW).count == 2


def test_the_key_is_the_type_and_the_innermost_frame_under_app():
    key = faults.fault_key(no_tracker())

    assert re.fullmatch(r"RuntimeError app/web/pages\.py:\d+", key)
    assert re.fullmatch(r"ValueError .*test_web_faults\.py:\d+", faults.fault_key(raised(ValueError("x"))))


# ---- faults: the text ---------------------------------------------------------------------------------------------

def test_the_text_of_the_details_on_a_frozen_clock(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Moscow")

    fault = faults.describe(no_tracker(), PRESS, faults.FaultBook(), STARTED, NOW, code="K7Q2")

    lines = fault.text.split("\n")
    assert fault.code == "K7Q2"
    assert lines[:10] == [
        "Трекер релизов — сведения об ошибке",
        "Код: K7Q2",
        "Когда: 05.12.2026 14:32:07 (Europe/Moscow) · 11:32:07 UTC",
        "Запрос: POST /card/12/status — кнопка на странице",
        "Страница: /card/12",
        "Приложение запущено: 05.12.2026 08:32 (Europe/Moscow)",
        "Такая ошибка с запуска: впервые",
        "Ошибка: RuntimeError: the web app has no tracker",
        "Причина: TimeoutError: timed out",
        "Где:",
    ]
    assert len(lines) == 11 and re.fullmatch(r"  app/web/pages\.py:\d+, tracker_of", lines[10])


def test_the_second_one_says_which_and_when_the_first_was(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Moscow")
    book = faults.FaultBook()
    exc = no_tracker()
    faults.describe(exc, PRESS, book, STARTED, NOW)

    text = faults.describe(exc, PRESS, book, STARTED, NOW + timedelta(minutes=40)).text

    assert "Такая ошибка с запуска: 2-я, первая — 05.12.2026 14:32" in text


def test_without_tz_the_zone_is_an_offset(monkeypatch):
    monkeypatch.delenv("TZ", raising=False)

    text = faults.describe(no_tracker(), PRESS, faults.FaultBook(), STARTED, NOW).text

    assert re.search(r"Когда: \d\d\.\d\d\.\d{4} \d\d:\d\d:\d\d \(UTC[+-]\d\d:\d\d\) · 11:32:07 UTC", text)


@pytest.mark.parametrize("asked, line", [
    (faults.Asked("GET", "/list?q=x"), "Запрос: GET /list?q=x — открытие страницы"),
    (faults.Asked("POST", "/settings"), "Запрос: POST /settings — отправка формы"),
])
def test_the_kind_of_the_request_and_no_page_line_without_a_press(asked, line):
    text = faults.describe(no_tracker(), asked, faults.FaultBook(), STARTED, NOW).text

    assert line in text and "Страница:" not in text


def test_no_cause_line_when_the_context_is_suppressed():
    try:
        try:
            raise TimeoutError("timed out")
        except TimeoutError:
            raise KeyError("season") from None
    except KeyError as exc:
        text = faults.describe(exc, PRESS, faults.FaultBook(), STARTED, NOW).text

    assert "Ошибка: KeyError: 'season'" in text and "Причина" not in text


def test_without_a_frame_under_app_the_last_three_frames_are_shown_by_file_name():
    text = faults.describe(raised(ValueError("x")), PRESS, faults.FaultBook(), STARTED, NOW).text

    where = text.split("Где:\n", 1)[1].split("\n")
    assert len(where) == 3 and all(re.fullmatch(r"  test_web_faults\.py:\d+, level", line) for line in where)


def test_only_the_ten_innermost_frames_under_app_are_shown():
    exc = no_tracker()
    frames = faults.where(exc)

    assert len(frames) <= faults.FRAME_LIMIT and all(frame.startswith("app/") for frame in frames)


def test_keys_and_tokens_are_masked_in_the_message_and_the_query():
    exc = raised(RuntimeError(f"GET https://api.example/x?api_key=SECRET123 failed with bot{TOKEN} and {TOKEN}"))
    asked = faults.Asked("GET", f"/search?api_key=SECRET456&token={TOKEN}")

    text = faults.describe(exc, asked, faults.FaultBook(), STARTED, NOW).text

    assert "SECRET123" not in text and "SECRET456" not in text and TOKEN not in text
    assert f"api_key={MASK}" in text


def test_a_token_on_the_cut_of_the_message_is_masked_whole():
    text = faults.describe(raised(RuntimeError("x" * 270 + f" {TOKEN}")), PRESS, faults.FaultBook(), STARTED, NOW).text

    assert TOKEN[:14] not in text and f"x {MASK}" in text


def test_the_message_is_one_line_cut_at_300_and_the_text_at_3000():
    exc = raised(RuntimeError("line one\nline two " + "x" * 1000))
    asked = faults.Asked("GET", "/search?q=" + "y" * 4000)

    text = faults.describe(exc, asked, faults.FaultBook(), STARTED, NOW).text
    short = faults.describe(exc, PRESS, faults.FaultBook(), STARTED, NOW).text

    assert len(text) == 3000 and text.endswith("…")
    [line] = [line for line in short.split("\n") if line.startswith("Ошибка:")]
    assert line.startswith("Ошибка: RuntimeError: line one line two xxx")
    assert len(line) == len("Ошибка: RuntimeError: ") + 300 and line.endswith("…")


# ---- the web: an app with routes that fail ------------------------------------------------------------------------

class FakeTracker:
    async def inbox_count(self):
        return 0


def make_app(tmp_path, password=PASSWORD):
    app = create_web_app(health=Health().report, password=password, secret_file=tmp_path / "web_secret",
                         tracker=FakeTracker())
    router = APIRouter()

    @router.post("/t/boom")
    @pages.guarded
    async def boom(request: Request):
        raise RuntimeError("the database is gone")

    @router.get("/t/page/{number}", name="t_page")
    async def t_page(request: Request, number: int):
        return await pages.message_page(request, "Тест", "Текст", 200)

    @router.post("/t/refreshed/{number}")
    @pages.guarded_with_refresh("t_page", "number")
    async def refreshed(request: Request, number: int):
        raise RuntimeError("boom")

    @router.get("/t/uncaught")
    async def uncaught(request: Request):
        raise RuntimeError("nobody caught it")

    app.include_router(router)
    return app


@pytest.fixture
def app(tmp_path):
    return make_app(tmp_path)


@pytest.fixture
def client(app):
    client = TestClient(app, follow_redirects=False, raise_server_exceptions=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


@pytest.fixture
def anonymous(app):
    return TestClient(app, follow_redirects=False, raise_server_exceptions=False)


def code_of(html: str) -> str:
    found = re.search(r'<div class="fault-window" id="fault-([A-Z0-9]{4})" popover>', html)
    assert found, html
    return found.group(1)


def details(html: str) -> str:
    code = code_of(html)
    return re.search(rf'<pre class="fault-text" id="fault-{code}-text">(.*?)</pre>', html, re.S).group(1)


def assert_has_the_window(html: str) -> str:
    code = code_of(html)
    assert f'data-copy="fault-{code}-text">' in html and f'popovertarget="fault-{code}">Показать текст ошибки' in html
    assert f'popovertarget="fault-{code}" popovertargetaction="hide">Закрыть</button>' in html
    assert f"Код: {code}" in details(html)
    return code


# ---- «Не получилось»: the page, the fragment, «Обновить» ---------------------------------------------------------

def test_error_check_shows_the_page_with_its_details_and_logs_the_code(client, caplog):
    with caplog.at_level(logging.ERROR):
        page = client.get("/error-check")

    html = without_icons(page.text)
    code = assert_has_the_window(html)
    assert page.status_code == 500 and "<h1>Не получилось</h1>" in html and pages.FAILED_TEXT in html
    assert '<a class="button-link main" href="/error-check">Обновить</a>' in html
    assert '<a class="button-link secondary" href="/">На Ленту</a>' in html
    assert '<p class="hint">Сведения для Claude</p>' in html
    assert f'<button type="button" class="secondary" data-copy="fault-{code}-text">Скопировать сведения</button>' in html
    assert html.count("Проверка страницы ошибки") == 1 and "Проверка страницы ошибки" in details(html)
    assert "Запрос: GET /error-check — открытие страницы" in details(html)
    [record] = [r for r in caplog.records if "unexpected error" in r.getMessage()]
    assert record.getMessage() == f"web: unexpected error {code} in GET /error-check" and record.exc_info


def test_error_check_without_a_sign_in_asks_for_the_sign_in(anonymous):
    answer = anonymous.get("/error-check")

    assert answer.status_code == 303 and answer.headers["location"] == "/login?next=/error-check"


def test_a_press_from_a_page_of_our_host_gets_the_line_with_obnovit_and_the_window(client):
    answer = client.post("/t/boom", headers={**HTMX, "HX-Current-URL": "http://localhost/list?kind=game"})

    html = without_icons(answer.text)
    assert answer.status_code == 200 and "<html" not in html
    assert '<span>Не получилось. <a href="/list?kind=game">Обновить</a></span>' in html
    assert_has_the_window(html)
    assert "Страница: /list?kind=game" in details(html) and "кнопка на странице" in details(html)


def test_a_press_from_a_foreign_host_has_no_obnovit_and_no_page_line(client):
    answer = client.post("/t/boom", headers={**HTMX, "HX-Current-URL": "http://evil.example/list"})

    html = without_icons(answer.text)
    assert "<span>Не получилось. Попробуйте ещё раз</span>" in html and "Обновить" not in html
    assert "Страница:" not in details(html)


def test_the_route_of_the_refresh_comes_first(client):
    answer = client.post("/t/refreshed/7", headers={**HTMX, "HX-Current-URL": "http://localhost/list"})

    assert '<a href="/t/page/7">Обновить</a>' in answer.text


def test_a_plain_post_gets_the_page_without_obnovit_and_na_lentu_is_the_main_button(client):
    page = client.post("/t/boom")

    html = without_icons(page.text)
    assert page.status_code == 500 and "Обновить" not in html
    assert '<div class="buttons"><a class="button-link main" href="/">На Ленту</a></div>' in html
    assert_has_the_window(html)


def test_two_errors_have_their_own_codes(client):
    first, second = (code_of(client.post("/t/boom", headers=HTMX).text) for _ in range(2))

    assert first != second


def test_the_error_nobody_caught_has_the_details_and_a_line_with_its_code(client, caplog):
    with caplog.at_level(logging.ERROR):
        page = client.get("/t/uncaught")

    html = without_icons(page.text)
    code = assert_has_the_window(html)
    assert page.status_code == 500 and '<a class="button-link main" href="/t/uncaught">Обновить</a>' in html
    assert "nobody caught it" in details(html) and html.count("nobody caught it") == 1
    assert f"web: unexpected error {code} in GET /t/uncaught" in [r.getMessage() for r in caplog.records]


# ---- the message pages and the login -------------------------------------------------------------------------------

MAIN_FEED = '<div class="buttons"><a class="button-link main" href="/">На Ленту</a></div>'


def test_the_404_has_na_lentu(client):
    html = client.get("/nowhere").text

    assert "<h1>Страница не найдена</h1>" in html and "<p>Такого адреса нет.</p>" in html and MAIN_FEED in html
    assert 'class="card message-card"' in html  # signed in: under the menu


def test_the_405_has_na_lentu_and_signed_out_is_a_card_in_the_middle(client, anonymous):
    assert MAIN_FEED in client.get("/logout").text
    html = anonymous.get("/logout").text

    assert "Так не открывается" in html and MAIN_FEED in html and "Открыть Ленту" not in html
    assert 'class="card message-card lone-card"' in html and 'aria-label="Разделы"' not in html


def test_the_403_has_na_lentu(client):
    html = client.post("/t/boom", headers={"Origin": "http://evil.example"}).text

    assert "Запрос отклонён" in html and MAIN_FEED in html


def test_the_title_that_is_gone_has_na_lentu_and_otkryt_spisok(client):
    html = client.get("/titles/10000000000000").text  # a number no title has: the core is not asked (KI-25)

    assert "<h1>Тайтла нет</h1>" in html
    assert ('<div class="buttons"><a class="button-link main" href="/">На Ленту</a>'
            '<a class="button-link secondary" href="/list">Открыть Список</a></div>') in html


def test_sign_in_not_configured_has_no_buttons(tmp_path):
    html = TestClient(make_app(tmp_path, password="")).get("/").text

    assert "<h1>Вход не настроен</h1>" in html and 'class="buttons"' not in html and "lone-card" in html


def test_the_login_is_a_card_with_the_name_of_the_app_and_no_menu(anonymous):
    html = without_icons(anonymous.get("/login").text)

    assert 'class="card lone-card login-card"' in html and "<h1>Трекер релизов</h1>" in html
    assert "<title>Вход · Трекер релизов</title>" in html and 'aria-label="Разделы"' not in html
    assert '<button type="submit" class="wide">Войти</button>' in html and "<img" not in html


def test_the_error_of_the_login_stands_under_the_field(anonymous):
    html = without_icons(anonymous.post("/login", data={"password": "wrong"}).text)

    field, error, button = (html.index('id="password"'), html.index("Неверный пароль"), html.index(">Войти<"))
    assert field < error < button and '<p class="error" role="alert"><span>Неверный пароль.' in html


def test_the_farewell_stands_in_the_login_card(anonymous):
    html = without_icons(anonymous.get("/login?out=everywhere").text)

    card = html.split('class="card lone-card login-card"', 1)[1].split("</section>", 1)[0]
    assert '<p class="farewell" role="status"><span>' in card and 'class="notice"' not in html


# ---- the scripts of our own (rule 12) and the iPhone icon --------------------------------------------------------

def test_our_scripts_are_served_as_javascript_and_every_page_loads_all_three_with_defer(client, anonymous):
    for name in ("copy.js", "outside.js"):
        script = anonymous.get(f"/static/{name}")
        assert script.status_code == 200 and "javascript" in script.headers["content-type"], name
    for page in (client.get("/nowhere").text, client.get("/error-check").text, anonymous.get("/login").text):
        tags = re.findall(r"<script[^>]*>", page)
        assert len(tags) == 3 and re.fullmatch(r'<script src="/static/htmx\.min\.js\?v=[0-9a-f]{12}" defer>', tags[0])
        assert re.fullmatch(r'<script src="/static/copy\.js\?v=[0-9a-f]{12}" defer>', tags[1])
        assert re.fullmatch(r'<script src="/static/outside\.js\?v=[0-9a-f]{12}" defer>', tags[2])


def test_the_static_folder_holds_no_other_script():
    scripts = {path.name for path in (WEB / "static").rglob("*") if path.suffix in {".js", ".mjs"}}

    assert scripts == {"htmx.min.js", "copy.js", "outside.js"}


def test_copy_js_does_only_its_two_jobs():
    text = (WEB / "static" / "copy.js").read_text(encoding="utf-8")

    for forbidden in ("eval(", "fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "new Image", "htmx",
                      "localStorage", "sessionStorage", "indexedDB", "document.cookie", "innerHTML"):
        assert forbidden not in text, forbidden
    assert 'closest("button[data-copy]")' in text and 'closest("[data-copy-name]")' in text  # the two jobs
    assert "navigator.clipboard" in text and 'execCommand("copy")' in text  # the two ways of copying
    assert re.findall(r'addEventListener\("(\w+)"', text) == ["click", "keydown", "scroll"]


def test_the_iphone_icon_is_180_square_without_transparency():
    data = (WEB / "static" / "icons" / "apple-touch-icon.png").read_bytes()

    width, height, depth, colour = struct.unpack(">IIBB", data[16:26])
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and (width, height) == (180, 180)
    assert colour in (0, 2) and b"tRNS" not in data  # grey or RGB, no alpha channel and no transparent colour
