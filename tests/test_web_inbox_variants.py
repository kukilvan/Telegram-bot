"""The tab «Входящие» with variants (stage 9.2b, ticket 05; spec 7): the block of variants and its three states,
«Добавить» with HTMX and without, the failures under the row, «Готово — убрать запись», an item gone, an old stored
offer, the names of an item without a kind, «Найти». Real core and real adapters on the saved answers (`inbox_fakes`)."""

import asyncio
import logging
import re

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker.core import IncomingMessage, InboxOutcome, UnknownInboxItem
from app.tracker.models import InboxReason, InboxRecord, InboxState, TitleKind
from app.web import create_web_app
from inbox_fakes import NOW, Clients, samples, tracker_on
from web_helpers import error_markup, menu_item, without_icons

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
GAME = TitleKind.GAME
# sample 5: Phantom Blade Zero, Black Myth: Wukong, Elden Ring
PHANTOM, WUKONG, ELDEN = "250618", "136879", "119133"
FOUND = "Нашёл в посте:"
LOOKS_LIKE = "Похоже на названия (нажмите — откроется Поиск с этим названием, тип выберете там):"
DONE_BUTTON = "Готово — убрать запись"
NO_ANSWER = "Не удалось получить данные из IGDB. Попробуйте ещё раз чуть позже."
NO_KEYS = "Игры не подключены: нет ключей IGDB в .env."
LOST = "IGDB больше не знает этот тайтл."
POST_31 = ("⚡️Анонсирован второй сезон Dispatch\n\nРешения, принятые в первом сезоне, повлияют на продолжение. Главным "
           "героем останется Роберт Робертсон с Аароном Полом на озвучке.\n\nПока без даты")
POST_32 = ("‼️«Ведьмака 4» покажут на The Game Awards в ночь с 10 на 11 декабря\n\nCD Project RED и Джефф Кили уже "
           "начали прогревать ждунов в своих соцсетях")


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def clients():
    return Clients()


@pytest.fixture
def tracker(clients):
    return tracker_on(clients)


def client_of(tracker, tmp_path, *, signed_in=True):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker, now=lambda: NOW
    )
    client = TestClient(app, follow_redirects=False)
    if signed_in:
        assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def take(tracker, text):
    return run(tracker.take_in(IncomingMessage(text=text, forwarded=True))).item_id


def not_chosen(tracker):
    """Sample 5 with its three variants, moved to «Входящие» by «Ничего из этого»."""
    item = take(tracker, samples()[5])
    reply = run(tracker.answer_kind(item, GAME))
    assert [row.number for row in reply.variants.rows] == [0, 1, 2]
    run(tracker.end_inbox_item(item))
    return item


def unanswered(tracker, text):
    """An item without a kind in «Входящие»: a newer post moved it, and that one is removed."""
    item = take(tracker, text)
    with tracker.session_factory() as session:
        record = session.get(InboxRecord, item)
        record.state, record.reason, record.moved_at = InboxState.INBOX, InboxReason.NO_ANSWER, record.received_at
        session.commit()
    return item


def block(html, item):
    """The markup of one item of the page."""
    start = html.index(f'<li class="inbox-item" id="inbox-{item}">')
    following = html.find('<li class="inbox-item"', start + 1)
    return html[start : following if following > 0 else len(html)]


def variant_rows(html):
    return re.findall(r'<li class="inbox-variant">(.*?)</li>', html, re.S)


def buttons(html):
    return re.findall(r'<button type="submit"[^>]*>(?:<span class="idle">)?([^<]+)', html)


def left(tracker):
    return [item.id for item in run(tracker.inbox_items())]


# --- the block of variants (7.1) ---------------------------------------------------------------------


def test_an_item_with_variants_shows_a_row_for_each_with_its_poster_two_lines_and_add(tracker, tmp_path):
    item = not_chosen(tracker)

    html = client_of(tracker, tmp_path).get("/inbox").text

    shown = block(html, item)
    rows = variant_rows(shown)
    assert FOUND in shown and len(rows) == 3
    assert "🎮 Phantom Blade Zero" in rows[0] and "🎮 Elden Ring" in rows[2]
    assert all('class="poster poster-small"' in row and "images.igdb.com" in row for row in rows)
    for number, row in enumerate(rows):
        address = f"/inbox/{item}/add/{number}"
        assert (f'action="{address}" hx-post="{address}" hx-target="#inbox-{item}" hx-swap="outerHTML"') in row
        assert buttons(row) == ["Добавить"]
    assert "уже в списке" not in shown and "✅" not in shown
    assert buttons(shown)[-1] == "Убрать" and DONE_BUTTON not in shown
    assert shown.index(FOUND) > shown.index('class="inbox-text"') and shown.index(">Найти<") > shown.index(FOUND)


def test_a_title_in_the_list_is_a_link_to_its_card_without_the_words_of_the_bot(tracker, tmp_path):
    item = not_chosen(tracker)
    added = run(tracker.add_title(GAME, WUKONG))

    row = variant_rows(block(client_of(tracker, tmp_path).get("/inbox").text, item))[1]

    assert f'<a class="row-action button-link" href="/titles/{added.title_id}">В списке</a>' in row
    assert "<form" not in row and "уже в списке" not in row


def test_an_old_stored_offer_is_a_variant_with_add(tracker, tmp_path):
    item = unanswered(tracker, "старый пост")
    with tracker.session_factory() as session:
        record = session.get(InboxRecord, item)
        record.kind = GAME
        record.offers = [{
            "kind": "game", "external_id": "1", "name": "Старая игра", "original_name": "Old Game",
            "released": "2026-10-29", "details": "ПК", "poster": None, "heading": "Это оно?", "shown": True,
        }]
        session.commit()

    shown = block(client_of(tracker, tmp_path).get("/inbox").text, item)

    [row] = variant_rows(shown)
    assert "🎮 Старая игра (Old Game)" in row and "2026 · ПК" in row and buttons(row) == ["Добавить"]


def test_an_item_without_variants_has_no_block(tracker, tmp_path):
    item = unanswered(tracker, "пост")
    with tracker.session_factory() as session:
        session.get(InboxRecord, item).kind = GAME
        session.commit()

    shown = block(client_of(tracker, tmp_path).get("/inbox").text, item)

    assert "inbox-found" not in shown and FOUND not in shown and LOOKS_LIKE not in shown


# --- «Добавить» (7.2) --------------------------------------------------------------------------------


def test_add_with_htmx_draws_the_item_again_with_the_row_added_and_done(tracker, tmp_path):
    item = not_chosen(tracker)
    other = unanswered(tracker, "другое")

    response = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX)

    html = response.text
    assert response.status_code == 200 and html.lstrip().startswith(f'<li class="inbox-item" id="inbox-{item}">')
    assert "<html" not in html and f'id="inbox-{other}"' not in html and "hx-swap-oob" not in html
    rows = variant_rows(html)
    assert "✅ Добавлено" in rows[0] and "<form" not in rows[0]
    assert [buttons(row) for row in rows[1:]] == [["Добавить"], ["Добавить"]]
    assert DONE_BUTTON in html and ">Убрать<" not in html
    assert html.index(DONE_BUTTON) < html.index(">Найти<")
    assert f'action="/inbox/{item}/remove"' in html
    assert len(run(tracker.list_titles())) == 1 and left(tracker) == [other, item]


def test_add_without_htmx_goes_back_to_the_page(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)

    response = client.post(f"/inbox/{item}/add/2")

    assert response.status_code == 303 and response.headers["location"] == "/inbox"
    assert "✅ Добавлено" in variant_rows(block(client.get("/inbox").text, item))[2]


def test_a_title_that_got_into_the_list_meanwhile_reads_added(tracker, tmp_path):
    item = not_chosen(tracker)
    run(tracker.add_title(GAME, PHANTOM))

    html = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX).text

    assert "✅ Добавлено" in variant_rows(html)[0] and DONE_BUTTON in html


def test_a_variant_added_and_then_deleted_from_the_list_stays_added(tracker, tmp_path):
    item = not_chosen(tracker)
    added = run(tracker.add_offer(item, 0))
    run(tracker.delete_title(added.title_id))

    row = variant_rows(client_of(tracker, tmp_path).get("/inbox").text)[0]

    assert "✅ Добавлено" in row and "<form" not in row


def broken_source(clients):
    clients.igdb.fail_from = 1


def no_keys(clients):
    clients.igdb.enabled = False


def lost_record(clients):
    for key in [k for k in clients.igdb.answers if k.startswith("game:")]:
        clients.igdb.answers[key] = [r for r in clients.igdb.answers[key] if str(r.get("id")) != PHANTOM]


@pytest.mark.parametrize(
    ("spoil", "line"), [(broken_source, NO_ANSWER), (no_keys, NO_KEYS), (lost_record, LOST)],
    ids=["no answer", "no keys", "record lost"],
)
def test_a_failure_is_a_line_under_its_row_and_the_button_stays(tracker, clients, tmp_path, spoil, line):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    spoil(clients)

    response = client.post(f"/inbox/{item}/add/0", headers=HTMX)

    rows = variant_rows(response.text)
    assert response.status_code == 200 and error_markup(line) in without_icons(rows[0])
    assert buttons(rows[0])[0] == "Добавить" and response.text.count('role="alert"') == 1
    assert DONE_BUTTON not in response.text and not run(tracker.list_titles()) and left(tracker) == [item]


def test_a_failure_without_htmx_is_said_once_on_the_page(tracker, clients, tmp_path, caplog):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    broken_source(clients)

    with caplog.at_level(logging.WARNING):
        response = client.post(f"/inbox/{item}/add/0")

    assert response.status_code == 303 and response.headers["location"] == "/inbox"
    assert "adding a variant of an inbox item failed" in caplog.text
    assert NO_ANSWER in client.get("/inbox").text and NO_ANSWER not in client.get("/inbox").text


def test_a_number_the_item_does_not_have_draws_the_item_as_it_is(tracker, tmp_path):
    item = not_chosen(tracker)

    response = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/9", headers=HTMX)

    assert response.status_code == 200 and len(variant_rows(response.text)) == 3
    assert 'role="alert"' not in response.text and not run(tracker.list_titles())


@pytest.mark.parametrize("number", ["999", str(10**30)])
def test_an_add_of_a_gone_item_empties_its_place_and_renews_the_menu(tracker, tmp_path, number):
    other = not_chosen(tracker)
    client = client_of(tracker, tmp_path)

    response = client.post(f"/inbox/{number}/add/0", headers=HTMX)
    plain = client.post(f"/inbox/{number}/add/0")

    assert response.status_code == 200 and "inbox-item" not in response.text
    assert 'hx-swap-oob="true"' in response.text and menu_item(response.text, "/inbox")[0] == "Входящие (1)"
    assert plain.status_code == 303 and plain.headers["location"] == "/inbox"
    assert left(tracker) == [other] and not run(tracker.list_titles())


def test_an_item_removed_during_the_add_empties_its_place_and_the_title_stays(tracker, tmp_path, monkeypatch):
    item = not_chosen(tracker)
    real = tracker._titles.add_title

    async def removed_meanwhile(kind, external_id):
        await tracker.forget_inbox_item(item)
        return await real(kind, external_id)

    monkeypatch.setattr(tracker._titles, "add_title", removed_meanwhile)

    response = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX)

    assert "inbox-item" not in response.text and "Здесь пусто" in response.text
    assert len(run(tracker.list_titles())) == 1


def test_done_removes_the_item_and_a_press_in_the_bot_finds_it_gone(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{item}/add/0", headers=HTMX)

    response = client.post(f"/inbox/{item}/remove", headers=HTMX)

    assert response.status_code == 200 and left(tracker) == []
    assert menu_item(response.text, "/inbox") == ("Входящие", True)
    assert run(tracker.inbox_item(item)) is None  # the bot answers «Эта запись уже разобрана.»
    with pytest.raises(UnknownInboxItem):
        run(tracker.add_offer(item, 1))


def test_add_needs_the_sign_in(tracker, tmp_path):
    item = not_chosen(tracker)
    anonymous = client_of(tracker, tmp_path, signed_in=False)

    plain = anonymous.post(f"/inbox/{item}/add/0")
    with_htmx = anonymous.post(f"/inbox/{item}/add/0", headers=HTMX)

    assert plain.status_code == 303 and with_htmx.status_code == 401 and not run(tracker.list_titles())


def test_the_core_answers_added_for_the_press_of_the_tab(tracker):
    item = not_chosen(tracker)

    assert run(tracker.add_offer(item, 0)).outcome == InboxOutcome.ADDED


# --- an item without a kind (7.3) and «Найти» (7.4) ---------------------------------------------------


def chips(html):
    return re.findall(r'<a class="chip" href="([^"]+)">([^<]+)</a>', html)


def test_an_item_without_a_kind_shows_its_names_in_the_normal_form_as_links_to_the_search(tracker, tmp_path):
    item = unanswered(tracker, POST_32)

    shown = block(client_of(tracker, tmp_path).get("/inbox").text, item)

    assert LOOKS_LIKE in shown
    [(address, name)] = chips(shown)
    assert name == "Ведьмак 4"
    assert address == f"/search?q=%D0%92%D0%B5%D0%B4%D1%8C%D0%BC%D0%B0%D0%BA+4&amp;inbox={item}"


def test_the_names_are_the_searched_candidates_and_the_page_asks_no_source(tracker, clients, tmp_path):
    item = unanswered(tracker, POST_31)

    html = client_of(tracker, tmp_path).get("/inbox").text

    assert [name for _, name in chips(block(html, item))] == ["Dispatch"]
    assert clients.requests == []


def test_at_most_four_names_each_once(tracker):
    item = unanswered(tracker, "Новости: «Альфа», «Бета», «Гамма», «Дельта», «Омега», «Сигма» и снова «Альфа»")

    names = run(tracker.inbox_item(item)).names

    assert len(names) == 4 and len(set(names)) == 4


def test_two_writings_of_one_normal_form_are_one_name(tracker):
    item = unanswered(tracker, "«Ведьмака 4» покажут скоро. Ждём «Ведьмак 4»")

    assert run(tracker.inbox_item(item)).names == ("Ведьмак 4",)


def test_no_names_no_line_and_none_for_an_item_with_a_kind_or_without_text(tracker, tmp_path):
    nothing = unanswered(tracker, "🔥🔥🔥")
    with_kind = unanswered(tracker, POST_31)
    with tracker.session_factory() as session:
        session.get(InboxRecord, with_kind).kind = GAME
        empty = session.get(InboxRecord, nothing)
        assert empty.text
        session.commit()

    html = client_of(tracker, tmp_path).get("/inbox").text

    assert LOOKS_LIKE not in html
    assert [entry.names for entry in run(tracker.inbox_items())] == [(), ()]


def test_find_opens_the_search_with_the_query_of_the_item(tracker, tmp_path):
    item = unanswered(tracker, POST_32)

    shown = block(client_of(tracker, tmp_path).get("/inbox").text, item)

    assert (f'<a class="button-link" href="/search?q=%D0%92%D0%B5%D0%B4%D1%8C%D0%BC%D0%B0%D0%BA+4&amp;inbox={item}">'
            "Найти</a>") in shown
