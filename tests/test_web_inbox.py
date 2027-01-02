"""The web tab «Входящие» (stage 6.4, ticket 05; spec 9.2c · 6, ticket 13): the number in the menu, the date lines, the
folded and the unfolded item, the fold and the address it leaves, «Найти» and the search that comes from it, «Убрать» with
and without HTMX, «Запись убрана» with «Вернуть», «×» of the Поиск that brings the item back (ticket 14). Real core on a database in memory with items written straight into the table; the sources are fakes."""

import asyncio
import logging
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import InboxChoice, InboxEnding, InboxReason, InboxRecord, InboxState, TitleKind
from app.tracker.sources.tmdb_movies import MovieSnapshot, Suggestion
from app.web import create_web_app
from app.web.inbox import BEGINNING, text_folds
from app.web.way_back import place_of
from web_helpers import badge, menu_item, notice_text

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
NOW = datetime(2026, 11, 6, 12, 0, tzinfo=timezone.utc)
MOSCOW = ZoneInfo("Europe/Moscow")
EMPTY_CARD = '<p class="card hint-card inbox-empty">Здесь пусто: всё, что вы присылали боту, разобрано.</p>'
TOO_LATE = "Запись уже не вернуть: прошло больше часа"
SEARCH_LINE = "Из «Входящих»: добавленный тайтл уберёт эту запись. Тайтл уже в списке — «Это оно» уберёт её."


class Sender:
    async def send(self, *args, **kwargs):
        return None


class Movies:
    source_key = "tmdb_movie"

    async def suggest(self, query):
        return [Suggestion(TitleKind.MOVIE, "1", "Дюна", "Dune", 2021)]

    async def snapshot(self, external_id):
        return MovieSnapshot(external_id=external_id, name="Дюна", original_name="Dune", year=2021)


def make_tracker(session_factory=None):
    return Tracker(
        session_factory or create_session_factory("sqlite://"), clock=lambda: NOW, sender=Sender(),
        sources={"movie": Movies()}, default_tz=MOSCOW,
    )


def put(tracker, *, text="", state=InboxState.INBOX, reason=InboxReason.NOT_FOUND, kind=None, media=None,
        post_url=None, query="", received=datetime(2026, 11, 6, 9, 0)):
    """An item straight into the table (naive UTC `received`); returns its number."""
    with tracker.session_factory() as session:
        item = InboxRecord(
            state=state, reason=reason if state == InboxState.INBOX else None, kind=kind, text=text, media=media,
            bold=[], links=[], post_url=post_url, forwarded=False, query=query, offers=[], received_at=received,
            last_message_at=received, moved_at=received if state == InboxState.INBOX else None,
        )
        session.add(item)
        session.commit()
        return item.id


def make_client(tracker, tmp_path, *, signed_in=True, now=NOW):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker, now=lambda: now
    )
    client = TestClient(app, follow_redirects=False)
    if signed_in:
        assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def ids_in_page(html):
    return [int(n) for n in re.findall(r'<li class="inbox-item" id="inbox-(\d+)">', html)]


def days_in_page(html):
    """The date lines: the big word, the small one and how many items stand under them."""
    return [
        (*re.search(r'<span class="day-big">(.*?)</span> <span class="day-small">(.*?)</span>', day).groups(),
         day.count('<li class="inbox-item"'))
        for day in html.split('<section class="inbox-day">')[1:]
    ]


def folded_lines(html):
    """The line of facts of each folded item, as the eye reads it."""
    return [
        re.sub(r"<[^>]+>", "", line) for line in re.findall(r'<span class="inbox-facts">(.*?)</span>\s*</span>\s*</span>', html, re.S)
    ]


def unfolded_ids(html):
    return [int(n) for n in re.findall(r'id="inbox-(\d+)-open" name="open" value="1" checked', html)]


def left(tracker):
    return [item.id for item in asyncio.run(tracker.inbox_items())]


# ---- the menu -------------------------------------------------------------------------------------------------

def test_the_menu_has_the_inbox_between_search_and_archive_and_no_badge_while_it_is_empty(tmp_path):
    html = make_client(make_tracker(), tmp_path).get("/search").text

    nav = html.split('<nav', 1)[1].split('</nav>')[0]
    assert re.findall(r'href="(/[a-z]*)"', nav) == ["/", "/list", "/search", "/inbox", "/archive", "/settings"]
    assert menu_item(html, "/inbox") == ("Входящие", False) and badge(html) is None


def test_the_number_counts_the_items_in_the_inbox_and_not_the_one_that_waits(tmp_path):
    tracker = make_tracker()
    put(tracker)
    put(tracker)
    put(tracker, state=InboxState.WAITING)

    html = make_client(tracker, tmp_path).get("/list").text

    assert menu_item(html, "/inbox") == ("Входящие (2)", False) and badge(html) == "2"


def test_the_menu_without_the_count_is_bare_and_the_page_still_opens(tmp_path, caplog):
    tracker = make_tracker()

    async def broken():
        raise RuntimeError("database is locked")

    tracker.inbox_count = broken
    with caplog.at_level(logging.WARNING):
        response = make_client(tracker, tmp_path).get("/search")

    assert response.status_code == 200 and menu_item(response.text, "/inbox") == ("Входящие", False)
    assert badge(response.text) is None
    assert "no number of the inbox" in caplog.text


def test_the_inbox_is_marked_in_the_menu_on_its_own_page(tmp_path):
    html = make_client(make_tracker(), tmp_path).get("/inbox").text

    assert menu_item(html, "/inbox") == ("Входящие", True) and '<h1 class="page-heading">Входящие</h1>' in html


# ---- the page -------------------------------------------------------------------------------------------------

def test_an_empty_inbox_says_so(tmp_path):
    html = make_client(make_tracker(), tmp_path).get("/inbox").text

    assert EMPTY_CARD in html and 'class="inbox-item"' not in html


def test_the_empty_card_is_always_there_for_the_style_to_show_after_the_last_item(tmp_path):
    """`.inbox-days` without an item and without «Запись убрана» shows the card right after it."""
    tracker = make_tracker()
    put(tracker, text="a")
    client = make_client(tracker, tmp_path)

    html = client.get("/inbox").text
    css = client.get("/static/style.css").text

    assert re.search(r"</section>\s*</div>\s*" + re.escape(EMPTY_CARD), html)
    assert ".inbox-empty { display: none; }" in css
    assert ".inbox-days:not(:has(.inbox-item, .inbox-gone)) + .inbox-empty { display: block; }" in css
    assert ".inbox-day:not(:has(.inbox-item, .inbox-gone)) { display: none; }" in css


def test_the_items_come_newest_first_and_the_one_that_waits_is_not_shown(tmp_path):
    tracker = make_tracker()
    old = put(tracker, text="старое", received=datetime(2026, 11, 1, 9, 0))
    waiting = put(tracker, text="ждёт", state=InboxState.WAITING)
    new = put(tracker, text="новое", received=datetime(2026, 11, 6, 9, 0))
    middle = put(tracker, text="среднее", received=datetime(2026, 11, 3, 9, 0))

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert ids_in_page(html) == [new, middle, old] and waiting not in ids_in_page(html)


def test_every_reason_is_said_in_words_in_the_folded_line_and_in_the_badge(tmp_path):
    tracker = make_tracker()
    for reason in InboxReason:
        put(tracker, text="текст", kind=TitleKind.GAME, reason=reason)

    html = make_client(tracker, tmp_path).get("/inbox").text

    for words in ("не нашёл", "без ответа", "нет текста", "источник не ответил", "игры не подключены", "не выбрано"):
        assert f"🎮 Игра · {words} · 12:00" in folded_lines(html)
        assert f'<span class="inbox-badge">{words}</span>' in html


def test_the_folded_item_has_the_icon_of_its_kind_or_the_envelope_and_the_beginning(tmp_path):
    tracker = make_tracker()
    put(tracker, text="Hades II\n\nвышла", kind=TitleKind.GAME)
    put(tracker, text="🔥🔥🔥")

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert '<span class="inbox-thumb" aria-hidden="true">🎮</span>' in html
    assert re.search(r'<span class="inbox-thumb" aria-hidden="true"><svg class="icon"', html)
    assert '<span class="inbox-beginning">Hades II вышла</span>' in html
    assert folded_lines(html) == ["Тип не выбран · не нашёл · 12:00", "🎮 Игра · не нашёл · 12:00"]


def test_the_beginning_of_a_very_long_post_is_not_the_whole_post_twice(tmp_path):
    tracker = make_tracker()
    put(tracker, text="слово " * 1600)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert len(re.search(r'<span class="inbox-beginning">([^<]*)</span>', html).group(1)) <= BEGINNING
    assert html.count("слово") < 1600 + BEGINNING


def test_the_items_stand_under_the_date_lines_of_their_days_on_the_owners_clock(tmp_path):
    tracker = make_tracker()  # Moscow, UTC+3; now is Friday 6 November, 15:00 there
    put(tracker, text="a", received=datetime(2026, 11, 6, 11, 20))
    put(tracker, text="b", received=datetime(2026, 11, 5, 21, 0))  # 00:00 today in Moscow
    put(tracker, text="c", received=datetime(2026, 11, 5, 20, 59))  # 23:59 yesterday
    put(tracker, text="d", received=datetime(2026, 11, 4, 9, 0))  # 2 days ago
    put(tracker, text="e", received=datetime(2026, 10, 31, 9, 0))  # 6 days ago
    put(tracker, text="f", received=datetime(2026, 10, 30, 9, 0))  # 7 days ago
    put(tracker, text="g", received=datetime(2025, 11, 3, 6, 12))  # another year

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert days_in_page(html) == [
        ("Сегодня", "пт, 6 ноября", 2), ("Вчера", "чт, 5 ноября", 1), ("Среда", "4 ноября", 1),
        ("Суббота", "31 октября", 1), ("30 октября", "пт", 1), ("3 ноября 2025", "пн", 1),
    ]
    assert re.findall(r'<span class="inbox-clock">([^<]+)</span>', html)[:3] == ["14:20", "00:00", "23:59"]


def test_the_days_around_the_new_year_and_a_day_after_today(tmp_path):
    now = datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc)  # 1 January 2027, 01:00 in Moscow
    tracker = make_tracker()
    put(tracker, text="завтра", received=datetime(2027, 1, 1, 21, 30))  # 2 January there: read as today
    put(tracker, text="сегодня", received=datetime(2026, 12, 31, 21, 30))
    put(tracker, text="вчера", received=datetime(2026, 12, 31, 20, 0))
    put(tracker, text="давно", received=datetime(2026, 12, 20, 9, 0))

    html = make_client(tracker, tmp_path, now=now).get("/inbox").text

    assert days_in_page(html) == [
        ("Сегодня", "пт, 1 января", 2), ("Вчера", "чт, 31 декабря", 1), ("20 декабря 2026", "вс", 1),
    ]


# ---- the fold -------------------------------------------------------------------------------------------------

def test_every_item_is_folded_when_the_page_opens(tmp_path):
    tracker = make_tracker()
    first, second = put(tracker, text="a"), put(tracker, text="b")

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert unfolded_ids(html) == []
    for number in (first, second):
        box = html.index(f'<input class="fold visually-hidden" type="checkbox" id="inbox-{number}-open"')
        label = html.index(f'<label class="inbox-head" for="inbox-{number}-open">')
        assert box < label < html.index(f'<div class="inbox-body" id="inbox-{number}-body">')  # the style reads the order
        assert f'hx-post="/inbox/{number}/fold" hx-trigger="change" hx-swap="none" hx-sync="#inbox-days:queue all"' in html
    for label in re.findall(r'<label class="inbox-head".*?</label>', html, re.S):
        assert "<a " not in label and "<button" not in label and "<form" not in label  # a press inside never folds


def test_open_unfolds_that_item_and_a_number_of_no_item_none(tmp_path):
    tracker = make_tracker()
    first, _ = put(tracker, text="a"), put(tracker, text="b")
    client = make_client(tracker, tmp_path)

    assert unfolded_ids(client.get(f"/inbox?open={first}").text) == [first]
    for value in ("999", "abc", "-1", "", "9" * 40, "١"):
        response = client.get("/inbox", params={"open": value})
        assert response.status_code == 200 and unfolded_ids(response.text) == []


def test_a_fold_answers_with_the_address_of_the_page_as_it_stands(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")
    client = make_client(tracker, tmp_path)

    unfolded = client.post(f"/inbox/{number}/fold", data={"open": "1"}, headers=HTMX)
    folded = client.post(f"/inbox/{number}/fold", headers=HTMX)
    huge = client.post(f"/inbox/{10 ** 30}/fold", data={"open": "1"}, headers=HTMX)

    assert (unfolded.status_code, unfolded.text, unfolded.headers["hx-replace-url"]) == (200, "", f"/inbox?open={number}")
    assert (folded.status_code, folded.text, folded.headers["hx-replace-url"]) == (200, "", "/inbox")
    assert huge.headers["hx-replace-url"] == "/inbox"


@pytest.mark.parametrize(("query", "place"), [
    ("open=5", "#inbox-5"), ("", ""), ("open=", ""), ("open=x", ""), ("open=%22%3E", ""), ("open=" + "9" * 40, ""),
    ("other=5", ""),
])
def test_the_place_of_the_item_an_address_has_unfolded(query, place):
    assert place_of(query) == place


# ---- the unfolded item ------------------------------------------------------------------------------------------

def test_a_long_text_waits_under_more_and_a_short_one_is_shown_whole(tmp_path):
    tracker = make_tracker()
    put(tracker, text="слово " * 100, kind=TitleKind.GAME)
    put(tracker, text="Дюна\n\n\nвышла", kind=TitleKind.GAME)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert html.count('<span class="overview-more">Ещё</span>') == 1 == html.count('<details class="overview inbox-text">')
    assert '<p class="overview inbox-text">Дюна\nвышла</p>' in html  # the empty lines go, the breaks stay
    assert "<script" not in html.split("</nav>")[1]


@pytest.mark.parametrize(("text", "folds"), [
    ("я" * 140, False), ("я" * 141, True), ("1\n2\n3", False), ("1\n2\n3\n4", True),
])
def test_more_stands_only_under_a_text_that_can_be_longer_than_three_lines(text, folds):
    assert text_folds(text) is folds


def test_an_item_without_text_says_what_came_and_has_no_find_button(tmp_path):
    tracker = make_tracker()
    put(tracker, media="sticker", reason=InboxReason.NO_TEXT)
    put(tracker, media="photo", reason=InboxReason.NO_TEXT)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert "(стикер без подписи)" in html and "(картинка без подписи)" in html
    assert ">Найти<" not in html and html.count(">Убрать<") == 2


def test_an_item_without_text_but_with_a_kind_can_be_searched(tmp_path):
    tracker = make_tracker()
    number = put(tracker, media="photo", kind=TitleKind.MOVIE, reason=InboxReason.NOT_FOUND)

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert f'href="/search?kind=movie&amp;inbox={number}"' in html


def test_the_post_link_opens_in_a_new_tab_without_the_opener(tmp_path):
    tracker = make_tracker()
    put(tracker, text="пост", post_url="https://t.me/games/12")
    put(tracker, text="без поста")

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert html.count("Пост ↗") == 1
    assert '<a class="post-link" href="https://t.me/games/12" target="_blank" rel="noopener" data-outside="app">Пост ↗</a>' in html


def test_find_is_a_link_to_the_search_with_the_kind_the_query_and_the_item(tmp_path):
    tracker = make_tracker()
    with_kind = put(tracker, text="Новая игра Hades II", kind=TitleKind.GAME, query="Hades II")
    no_kind = put(tracker, text="Дюна & «Часть»", query="Дюна & «Часть»")

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert f'href="/search?kind=game&amp;q=Hades+II&amp;inbox={with_kind}"' in html
    assert f'href="/search?q=%D0%94%D1%8E%D0%BD%D0%B0+%26+%C2%AB%D0%A7%D0%B0%D1%81%D1%82%D1%8C%C2%BB&amp;inbox={no_kind}"' in html


def test_the_text_of_an_item_is_escaped(tmp_path):
    tracker = make_tracker()
    put(tracker, text='<script>alert("x")</script>')

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert "<script>alert" not in html and "&lt;script&gt;alert" in html


def test_a_core_that_cannot_list_gives_the_common_failure_with_a_reload_link(tmp_path):
    tracker = make_tracker()

    async def broken():
        raise RuntimeError("boom")

    tracker.inbox_items = broken
    response = make_client(tracker, tmp_path).get("/inbox")

    assert response.status_code == 500 and 'href="/inbox"' in response.text and "Не получилось" in response.text


# ---- «Убрать» -------------------------------------------------------------------------------------------------

def gone_place(html):
    """What stands in the place of the item: its number, the words, the address of «Вернуть» (None: no button)."""
    place = re.search(r'<li class="inbox-gone" id="inbox-(\d+)"([^>]*)>\s*<span role="status">(.*?)</span>(.*?)</li>', html, re.S)
    assert place, html
    assert place.group(2) == ' hx-get="/notice-seen" hx-trigger="load delay:30s" hx-swap="delete" hx-sync="this:drop"'
    button = re.search(r'hx-post="([^"]+)" hx-target="closest li" hx-swap="outerHTML" hx-sync="closest li:replace"', place.group(4))
    assert ("Вернуть</button>" in place.group(4)) == (button is not None)
    return int(place.group(1)), place.group(3), button and button.group(1)


def choices(tracker):
    """The rows of the choice memory: the item, the ending, the chosen titles as (id, from, query)."""
    with tracker.session_factory() as session:
        return [
            (row.item_id, row.ending, [(c["external_id"], c["from"], c["query"]) for c in row.chosen])
            for row in session.query(InboxChoice).order_by(InboxChoice.item_id)
        ]


def test_remove_with_htmx_puts_restore_in_the_place_and_renews_the_menu_out_of_band(tmp_path):
    tracker = make_tracker()
    first, second = put(tracker, text="a"), put(tracker, text="b")
    client = make_client(tracker, tmp_path)

    response = client.post(f"/inbox/{first}/remove", headers=HTMX)

    assert response.status_code == 200 and left(tracker) == [second]
    assert 'hx-swap-oob="true"' in response.text and menu_item(response.text, "/inbox") == ("Входящие (1)", True)
    assert badge(response.text) == "1" and 'class="inbox-item"' not in response.text
    assert gone_place(response.text) == (first, "Запись убрана", f"/inbox/{first}/restore")


def test_the_last_one_removed_leaves_its_place_and_a_bare_menu(tmp_path):
    tracker = make_tracker()
    only = put(tracker, text="a")
    client = make_client(tracker, tmp_path)

    response = client.post(f"/inbox/{only}/remove", headers=HTMX)

    assert left(tracker) == []
    assert menu_item(response.text, "/inbox") == ("Входящие", True) and badge(response.text) is None
    assert gone_place(response.text)[0] == only and EMPTY_CARD in client.get("/inbox").text


def test_remove_without_htmx_goes_back_to_the_page(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")
    client = make_client(tracker, tmp_path)

    response = client.post(f"/inbox/{number}/remove")

    assert response.status_code == 303 and response.headers["location"] == "/inbox" and left(tracker) == []
    page = client.get("/inbox").text
    assert notice_text(page) == "Запись убрана" and "Вернуть" not in page


def test_restore_draws_the_item_folded_and_the_menu_with_its_number(tmp_path):
    tracker = make_tracker()
    number, keep = put(tracker, text="a", reason=InboxReason.NO_ANSWER), put(tracker, text="b")
    client = make_client(tracker, tmp_path)
    client.post(f"/inbox/{number}/remove", headers=HTMX)
    assert choices(tracker) == [(number, InboxEnding.REMOVED, [])]

    response = client.post(f"/inbox/{number}/restore", headers=HTMX)

    html = response.text
    assert response.status_code == 200 and html.lstrip().startswith(f'<li class="inbox-item" id="inbox-{number}">')
    assert ids_in_page(html) == [number] and unfolded_ids(html) == [] and "без ответа" in html
    assert badge(html) == "2" and 'id="menu" aria-label="Разделы" hx-swap-oob="true"' in html
    assert sorted(left(tracker)) == [number, keep] and choices(tracker) == []


def test_restore_of_an_item_in_the_tab_draws_it_as_it_is(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")

    html = make_client(tracker, tmp_path).post(f"/inbox/{number}/restore", headers=HTMX).text

    assert ids_in_page(html) == [number] and left(tracker) == [number]


def test_after_the_hour_the_place_says_it_is_too_late_without_a_button(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")
    client = make_client(tracker, tmp_path)
    client.post(f"/inbox/{number}/remove", headers=HTMX)
    with tracker.session_factory() as session:
        session.get(InboxRecord, number).closed_at = datetime(2026, 11, 6, 10, 59)  # NOW is 12:00
        session.commit()

    late = client.post(f"/inbox/{number}/restore", headers=HTMX)
    never = client.post("/inbox/999/restore", headers=HTMX)
    plain = client.post(f"/inbox/{10 ** 30}/restore")

    assert late.status_code == 200 and gone_place(late.text) == (number, TOO_LATE, None)
    assert gone_place(never.text) == (999, TOO_LATE, None) and left(tracker) == []
    assert plain.status_code == 303 and notice_text(client.get("/inbox").text) == TOO_LATE


def test_restore_without_htmx_goes_back_to_the_page(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")
    client = make_client(tracker, tmp_path)
    client.post(f"/inbox/{number}/remove", headers=HTMX)

    response = client.post(f"/inbox/{number}/restore")

    assert response.status_code == 303 and response.headers["location"] == "/inbox"
    page = client.get("/inbox").text
    assert ids_in_page(page) == [number] and notice_text(page) is None


def test_a_second_press_and_an_item_that_never_was_answer_the_same(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")
    keep = put(tracker, text="b")
    client = make_client(tracker, tmp_path)
    client.post(f"/inbox/{number}/remove", headers=HTMX)

    again = client.post(f"/inbox/{number}/remove", headers=HTMX)
    never = client.post("/inbox/999/remove", headers=HTMX)
    huge = client.post(f"/inbox/{10 ** 30}/remove")

    assert again.status_code == never.status_code == 200 and huge.status_code == 303 and left(tracker) == [keep]
    assert menu_item(again.text, "/inbox")[0] == "Входящие (1)"
    assert gone_place(again.text) == (number, "Запись убрана", f"/inbox/{number}/restore")
    assert choices(tracker) == [(number, InboxEnding.REMOVED, [])]  # one row, not two


def test_the_form_of_every_row_posts_to_its_own_item_and_hands_the_row_to_htmx(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")

    html = make_client(tracker, tmp_path).get("/inbox").text

    assert f'action="/inbox/{number}/remove" hx-post="/inbox/{number}/remove" hx-target="#inbox-{number}" hx-swap="outerHTML"' in html


def test_nothing_of_the_inbox_opens_without_a_sign_in(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="a")
    anonymous = make_client(tracker, tmp_path, signed_in=False)

    page = anonymous.get("/inbox")
    press = anonymous.post(f"/inbox/{number}/remove")
    for route in ("fold", "take-back/0", "restore"):
        assert anonymous.post(f"/inbox/{number}/{route}", headers=HTMX).status_code == 401
    pressed_with_htmx = anonymous.post(f"/inbox/{number}/remove", headers=HTMX)

    assert page.status_code == 303 and page.headers["location"].startswith("/login")
    assert press.status_code == 303 and pressed_with_htmx.status_code == 401
    assert left(tracker) == [number]


# ---- the search that comes from «Найти» -------------------------------------------------------------------------

def test_the_search_of_an_item_says_that_adding_removes_it_and_carries_its_number(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна", query="Дюна")
    client = make_client(tracker, tmp_path)

    html = client.get("/search", params={"kind": "movie", "q": "Дюна", "inbox": number}).text

    assert SEARCH_LINE in html and f'<input type="hidden" name="inbox" value="{number}">' in html
    assert re.findall(r'name="external_id" value="1">\s*<input type="hidden" name="q" value="[^"]*">\s*<input type="hidden" name="inbox" value="(\d+)">', html) == [str(number)]


def test_the_suggestions_for_htmx_carry_the_number_to_the_add_form(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    html = client.get("/search/suggestions", params={"kind": "movie", "q": "Дюна", "inbox": number}, headers=HTMX).text

    assert f'<input type="hidden" name="inbox" value="{number}">' in html and SEARCH_LINE not in html


@pytest.mark.parametrize("garbage", ["abc", "-1", "1.5", " 1", "١", "9" * 40, ""])
def test_a_garbage_number_changes_nothing(tmp_path, garbage):
    tracker = make_tracker()
    put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    page = client.get("/search", params={"kind": "movie", "q": "Дюна", "inbox": garbage}).text
    suggestions = client.get("/search/suggestions", params={"kind": "movie", "q": "Дюна", "inbox": garbage}, headers=HTMX).text

    assert SEARCH_LINE not in page and 'name="inbox"' not in page and 'name="inbox"' not in suggestions


def test_an_item_that_is_gone_has_no_line_and_its_number_goes_on_to_the_forms(tmp_path):
    """«×» of a title added from the look (a whole page) can bring the item back by it (6.3)."""
    html = make_client(make_tracker(), tmp_path).get("/search", params={"q": "Дюна", "inbox": "77"}).text

    assert SEARCH_LINE not in html and html.count('<input type="hidden" name="inbox" value="77">') == 2


def test_adding_a_new_title_deletes_the_item_it_was_searched_for(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    other = put(tracker, text="другое")
    client = make_client(tracker, tmp_path)

    response = client.post("/titles", data={"kind": "movie", "external_id": "1", "q": "Дюна", "inbox": str(number)}, headers=HTMX)

    html = response.text
    assert "HX-Redirect" not in response.headers and left(tracker) == [other]
    assert "Добавлено в список: «Дюна»" in html
    # out of band: the menu with the new number and an empty line of «Входящие»
    assert re.search(r'<nav class="menu" id="menu" aria-label="Разделы" hx-swap-oob="true">', html) and badge(html) == "1"
    assert menu_item(html, "/search") == ("Поиск", True)
    assert '<div id="search-inbox" hx-swap-oob="true"></div>' in html
    assert choices(tracker) == [(number, InboxEnding.ADDED, [("1", "search", "Дюна")])]


def press_cross(client, number, htmx=True):
    """«×» at «Дюна» (the first title of the list) in the Поиск opened from the item `number`."""
    data = {"title_id": "1", "kind": "movie", "external_id": "1", "q": "Дюна", "inbox": str(number)}
    return client.post("/search/remove", data=data, headers=HTMX if htmx else {})


BACK = "Убрано из списка: «Дюна». Запись снова во «Входящих»"


def test_the_cross_after_an_add_from_an_item_brings_the_item_back(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)
    added = client.post("/titles", data={"kind": "movie", "external_id": "1", "q": "Дюна", "inbox": str(number)}, headers=HTMX)
    assert f'<input type="hidden" name="inbox" value="{number}">' in added.text and left(tracker) == []

    html = press_cross(client, number).text

    assert notice_text(html) == BACK and left(tracker) == [number] and asyncio.run(tracker.list_titles()) == []
    assert badge(html) == "1" and choices(tracker) == []
    # the line of the search card is there again: the next «+» closes the item again
    line = re.search(r'<div id="search-inbox" hx-swap-oob="true"><p class="inbox-line">.*?<span>(.*?)</span></p></div>', html, re.S)
    assert line and line.group(1) == SEARCH_LINE


def test_the_cross_after_an_add_from_the_look_brings_the_item_back_too(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)
    added = client.post("/titles", data={"kind": "movie", "external_id": "1", "q": "Дюна", "inbox": str(number), "from": "preview"})

    page = client.get(added.headers["location"]).text
    assert re.search(rf'action="/search/remove".*?name="inbox" value="{number}"', page, re.S)
    response = press_cross(client, number, htmx=False)

    assert response.status_code == 303 and left(tracker) == [number]
    page = client.get(response.headers["location"]).text
    assert notice_text(page) == BACK and SEARCH_LINE in page


def test_the_cross_after_the_items_hour_only_takes_the_title_out(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)
    client.post("/titles", data={"kind": "movie", "external_id": "1", "inbox": str(number)}, headers=HTMX)
    with tracker.session_factory() as session:
        session.delete(session.get(InboxRecord, number))
        session.commit()

    html = press_cross(client, number).text

    assert notice_text(html) == "Убрано из списка: «Дюна»" and 'id="menu"' not in html and "search-inbox" not in html


def test_a_refused_cross_brings_nothing_back(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    in_the_list(tracker)
    client = make_client(tracker, tmp_path)
    client.post(f"/inbox/{number}/remove", headers=HTMX)

    assert "Убрать можно только что добавленный тайтл" in press_cross(client, number).text and left(tracker) == []


def test_an_item_that_could_not_be_brought_back_goes_to_the_log_only(tmp_path, caplog):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)
    client.post("/titles", data={"kind": "movie", "external_id": "1", "inbox": str(number)}, headers=HTMX)

    async def broken(item_id):
        raise RuntimeError("database is locked")

    tracker.restore_inbox_item = broken
    with caplog.at_level(logging.WARNING):
        html = press_cross(client, number).text

    assert notice_text(html) == "Убрано из списка: «Дюна»" and "could not bring the inbox item" in caplog.text
    assert asyncio.run(tracker.list_titles()) == []


def test_the_page_of_the_search_has_the_line_of_the_item_at_the_top_of_the_search_card(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    html = client.get("/search", params={"kind": "movie", "inbox": number}).text

    line = re.search(r'<div id="search-inbox"><p class="inbox-line">(.*?)</p></div>', html, re.S)
    assert line and re.sub(r"<svg\b.*?</svg>", "", line.group(1)) == f"<span>{SEARCH_LINE}</span>"
    assert html.index('id="search-inbox"') < html.index('id="query"')


def test_a_title_that_was_in_the_list_already_deletes_the_item_too(tmp_path):
    tracker = make_tracker()
    client = make_client(tracker, tmp_path)
    client.post("/titles", data={"kind": "movie", "external_id": "1"})
    number = put(tracker, text="Дюна")

    response = client.post("/titles", data={"kind": "movie", "external_id": "1", "inbox": str(number)})

    assert response.status_code == 303 and left(tracker) == []
    assert "Этот тайтл уже в списке" in client.get(response.headers["location"]).text


def test_a_garbage_number_or_a_gone_item_does_not_stop_adding_and_deletes_nothing(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    garbage = client.post("/titles", data={"kind": "movie", "external_id": "1", "inbox": "x1"})
    gone = client.post("/titles", data={"kind": "movie", "external_id": "1", "inbox": "999"})

    assert garbage.status_code == gone.status_code == 303 and left(tracker) == [number]


def test_an_add_that_fails_keeps_the_item(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    response = client.post("/titles", data={"kind": "robot", "external_id": "1", "inbox": str(number)}, headers=HTMX)

    assert response.status_code == 200 and left(tracker) == [number]


def test_the_title_is_added_even_when_the_item_could_not_be_deleted(tmp_path, caplog):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")

    async def broken(item_id, title_id, query):
        raise RuntimeError("database is locked")

    tracker.resolve_inbox = broken
    with caplog.at_level(logging.WARNING):
        response = make_client(tracker, tmp_path).post("/titles", data={"kind": "movie", "external_id": "1", "inbox": str(number)})

    assert response.status_code == 303 and response.headers["location"] == f"/search?kind=movie&inbox={number}"
    assert "could not close the inbox item" in caplog.text and left(tracker) == [number]
    assert [t.id for t in asyncio.run(tracker.list_titles())] == [1]


def test_the_way_back_after_a_refusal_keeps_the_number(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    response = client.post("/titles", data={"kind": "robot", "external_id": "1", "q": "Дюна", "inbox": str(number)})

    assert response.status_code == 303 and response.headers["location"].endswith(f"&inbox={number}")


# ---- «Это оно — убрать запись»: the title is in the list already (KI-65) ----------------------------------------

THIS_IT = "Это оно — убрать запись"


def in_the_list(tracker):
    """«Дюна» of the fake source is in the list, so its suggestion shows «В списке»."""
    asyncio.run(tracker.add_title(TitleKind.MOVIE, "1"))


def test_a_title_in_the_list_gets_the_form_that_removes_the_item(tmp_path):
    tracker = make_tracker()
    in_the_list(tracker)
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    html = client.get("/search", params={"kind": "movie", "q": "Дюна", "inbox": number}).text
    form = re.search(r'<form[^>]*action="/inbox/%d/remove"[^>]*>.*?</form>' % number, html, re.S)

    assert "✓ </span>В списке · Хочу посмотреть" in html and form is not None
    assert f'aria-label="{THIS_IT}">Это оно</button>' in form.group(0)  # the word, and the whole name for a reader
    assert 'method="post"' in form.group(0) and "hx-" not in form.group(0) and "Добавить" not in html
    assert '<a class="suggestion-link" href="/titles/1">' in html and "suggestion-chevron" not in html


def test_the_fragment_for_htmx_has_the_same_form(tmp_path):
    tracker = make_tracker()
    in_the_list(tracker)
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    html = client.get("/search/suggestions", params={"kind": "movie", "q": "Дюна", "inbox": number}, headers=HTMX).text

    assert THIS_IT in html and f'action="/inbox/{number}/remove"' in html


def test_without_the_item_there_is_no_form(tmp_path):
    tracker = make_tracker()
    in_the_list(tracker)
    put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    for params in ({"kind": "movie", "q": "Дюна"}, {"kind": "movie", "q": "Дюна", "inbox": "77"}):
        page = client.get("/search", params=params).text
        fragment = client.get("/search/suggestions", params=params, headers=HTMX).text
        assert "В списке" in page and THIS_IT not in page and "/remove" not in page and THIS_IT not in fragment


def test_a_title_not_in_the_list_keeps_add_and_has_no_remove_form(tmp_path):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)

    html = client.get("/search", params={"kind": "movie", "q": "Дюна", "inbox": number}).text

    assert "Добавить" in html and THIS_IT not in html


def test_the_press_deletes_the_item_and_goes_to_the_inbox_and_a_second_press_is_the_same(tmp_path):
    tracker = make_tracker()
    in_the_list(tracker)
    number = put(tracker, text="Дюна")
    keep = put(tracker, text="другое")
    client = make_client(tracker, tmp_path)

    html = client.get("/search", params={"kind": "movie", "q": "Дюна", "inbox": number}).text
    form = re.search(r'<form[^>]*action="/inbox/%d/remove"[^>]*>.*?</form>' % number, html, re.S).group(0)
    sent = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', form))
    assert sent == {"title_id": "1", "q": "Дюна"}

    first = client.post(f"/inbox/{number}/remove", data=sent)
    again = client.post(f"/inbox/{number}/remove")

    assert first.status_code == again.status_code == 303 and first.headers["location"] == "/inbox"
    assert again.headers["location"] == "/inbox" and left(tracker) == [keep]
    assert choices(tracker) == [(number, InboxEnding.THIS_ONE, [("1", "search", "Дюна")])]
    assert notice_text(client.get("/inbox").text) == "Запись убрана"


@pytest.mark.parametrize("garbage", ["", "x", "-1", "9" * 40])
def test_this_one_without_a_number_of_a_title_is_a_plain_remove(tmp_path, garbage):
    tracker = make_tracker()
    number = put(tracker, text="Дюна")

    make_client(tracker, tmp_path).post(f"/inbox/{number}/remove", data={"title_id": garbage, "q": "Дюна"})

    assert choices(tracker) == [(number, InboxEnding.REMOVED, [])]


# --- KI-105: «×» after two adds from one item (pinned, open) ----------------------------------------------------------


def test_the_cross_brings_the_item_back_while_another_title_of_the_same_search_stays(tmp_path):
    """KI-105, as it is now: the second «+» does not know of the first, and «×» at either restores the item."""

    class TwoMovies(Movies):
        async def snapshot(self, external_id):
            name = "Дюна" if external_id == "1" else "Дюна 2"
            return MovieSnapshot(external_id=external_id, name=name, original_name=name, year=2021)

    tracker = Tracker(
        create_session_factory("sqlite://"), clock=lambda: NOW, sender=Sender(), sources={"movie": TwoMovies()},
        default_tz=MOSCOW,
    )
    number = put(tracker, text="Дюна")
    client = make_client(tracker, tmp_path)
    for external_id in ("1", "2"):
        client.post("/titles", data={"kind": "movie", "external_id": external_id, "inbox": str(number)}, headers=HTMX)

    press_cross(client, number)  # the first title

    assert left(tracker) == [number]
    assert [row.name for row in asyncio.run(tracker.list_titles())] == ["Дюна 2"]
    assert choices(tracker) == []  # the row of the choice memory went with it
