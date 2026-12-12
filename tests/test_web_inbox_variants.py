"""The tab «Входящие» with variants (spec 9.2c · 6, sections 3–5): the rows of the Поиск with their three sides, «+» with
HTMX and without, the failures under the row, «×» (done, refused, gone), «Готово», an item gone, an old stored offer, the
look opened from a variant, a core without sources (KI-100), the names, «Найти». Real core and real adapters on the saved
answers (`inbox_fakes`)."""

import asyncio
import logging
import re

import pytest
from sqlalchemy import event
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker.core import IncomingMessage, InboxOutcome, Tracker, UnknownInboxItem
from app.tracker.models import InboxReason, InboxRecord, InboxState, TitleKind
from app.web import create_web_app
from inbox_fakes import NOW, Clients, FakeSender, samples, tracker_on
from web_helpers import error_markup, menu_item, notice_text, without_icons

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
GAME = TitleKind.GAME
# sample 5: Phantom Blade Zero, Black Myth: Wukong, Elden Ring
PHANTOM, WUKONG, ELDEN = "250618", "136879", "119133"
FOUND = '<h3 class="inbox-heading">Нашёл в посте</h3>'
LOOKS_LIKE = '<h3 class="inbox-heading">Похоже на название</h3>'
MORE_LOOKS_LIKE = '<h3 class="inbox-heading">Ещё похоже на название</h3>'
DONE_BUTTON = '<button type="submit">Готово</button>'
REFUSED = "Убрать можно только что добавленный тайтл — удалите его в карточке"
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
    return re.findall(r'<li class="suggestion">(.*?)</li>', html, re.S)


def side(row):
    """«+», «×» or «›» of a row, by its accessible name."""
    button = re.search(r'<button type="submit" class="round-button[^"]*" aria-label="([^"]+)"', row)
    if button:
        return {"Добавить": "+", "Убрать": "×"}[button.group(1)]
    return "›" if "suggestion-chevron" in row else None


def sides(html):
    return [side(row) for row in variant_rows(html)]


def lines(row):
    """The words of a row: the name, its line, the platforms, «✓ В списке»."""
    found = re.findall(r'<span class="suggestion-(?:name|line|platforms|in)">((?:<span[^>]*>[^<]*</span>)?[^<]*)</span>', row)
    return [re.sub(r"<[^>]+>", "", text) for text in found]


def link(row):
    return re.search(r'<a class="suggestion-link" href="([^"]+)">', row).group(1).replace("&amp;", "&")


def state(html, item):
    """The line of facts of the folded item."""
    return re.sub(r"<[^>]+>", "", re.search(r'<span class="inbox-facts">(.*?)</span>\s*</span>\s*</span>', block(html, item), re.S).group(1))


def reads_of(tracker, work):
    """How many reads of the database `work` makes."""
    statements = []

    def note(conn, cursor, statement, *args):
        statements.append(statement)

    engine = tracker.session_factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", note)
    try:
        run(work())
    finally:
        event.remove(engine, "before_cursor_execute", note)
    return len(statements)


def left(tracker):
    return [item.id for item in run(tracker.inbox_items())]


# --- the rows (4.1, 4.2) -----------------------------------------------------------------------------


def test_an_item_with_variants_shows_them_as_rows_of_the_search_between_the_text_and_the_names(tracker, tmp_path):
    item = not_chosen(tracker)

    html = client_of(tracker, tmp_path).get("/inbox").text

    shown = block(html, item)
    rows = variant_rows(shown)
    assert state(html, item) == "🎮 Игра · 3 варианта · 12:00"
    assert [lines(row)[0] for row in rows] == ["Phantom Blade Zero", "Black Myth: Wukong", "Elden Ring"]
    assert all('class="poster poster-small"' in row and "images.igdb.com" in row for row in rows)
    for number, (row, external_id) in enumerate(zip(rows, (PHANTOM, WUKONG, ELDEN))):
        address = f"/inbox/{item}/add/{number}"
        assert (f'action="{address}" hx-post="{address}" hx-target="#inbox-{item}" hx-swap="outerHTML"') in row
        assert side(row) == "+"
        assert link(row) == f"/search/preview?kind=game&id={external_id}&inbox={item}&variant={number}"
    assert "уже в списке" not in shown and "✅" not in shown and ' id="in-' not in shown  # two items may hold one title
    order = [shown.index(part) for part in ('inbox-text"', FOUND, ">Найти<", 'class="secondary">Убрать<')]
    assert order == sorted(order) and DONE_BUTTON not in shown


def test_the_lines_of_a_row_are_the_expansion_the_original_name_and_the_date_then_the_platforms(tracker, tmp_path):
    item = with_offers(tracker, [
        {"external_id": "1", "name": "Морское горе", "original_name": "Sea of Sorrow", "released": "2026-12-11",
         "details": "ПК, PS5", "expansion": True},
        {"external_id": "2", "name": "Hades II", "original_name": "Hades II", "released": "2025-09-25", "details": None},
        {"external_id": "3", "name": "Без даты", "original_name": "", "released": None, "details": "ПК"},
        {"external_id": "4", "name": "Нескоро", "original_name": "", "released": "2028", "details": None},
    ])

    rows = variant_rows(client_of(tracker, tmp_path).get("/inbox").text)

    assert [lines(row) for row in rows] == [
        ["Морское горе", "дополнение · Sea of Sorrow · выйдет 11 дек", "ПК, PS5", ""], ["Hades II", "2025", ""],
        ["Без даты", "ПК", ""], ["Нескоро", "выйдет в 2028", ""],
    ]
    assert run(tracker.inbox_item(item)).variants[0].text == (
        "🎮 Морское горе (Sea of Sorrow)\nдополнение · выйдет 11 декабря 2026 · ПК, PS5"  # the bot's, as it was
    )


def with_offers(tracker, offers, text="старый пост", kind=GAME):
    """An item of «Входящие» with these stored variants."""
    item = unanswered(tracker, text)
    with tracker.session_factory() as session:
        record = session.get(InboxRecord, item)
        record.kind = kind
        record.offers = [{"kind": (kind or GAME).value, "poster": None, **offer} for offer in offers]
        session.commit()
    return item


def test_a_title_added_elsewhere_leads_to_its_card_and_has_no_side(tracker, tmp_path):
    item = not_chosen(tracker)
    added = run(tracker.add_title(GAME, WUKONG))

    html = client_of(tracker, tmp_path).get("/inbox").text

    row = variant_rows(block(html, item))[1]
    assert link(row) == f"/titles/{added.title_id}" and side(row) == "›" and "<form" not in row
    assert lines(row)[-1] == "✓ В списке · Хочу поиграть" and "уже в списке" not in row
    assert state(html, item) == "🎮 Игра · 3 варианта · 12:00"  # not added from this item


def test_the_heading_follows_the_list_of_the_bot_without_its_colon(tracker, tmp_path):
    offer = {"external_id": "1", "name": "Dead Cells", "original_name": "", "released": None, "details": None}
    with_offers(tracker, [{**offer, "corrected": True}])
    with tracker.session_factory() as session:  # a name message: not forwarded
        session.add(InboxRecord(
            state=InboxState.INBOX, reason=InboxReason.NOT_CHOSEN, kind=GAME, text="dead cells", media=None, bold=[],
            links=[], post_url=None, forwarded=False, query="", offers=[{"kind": "game", "poster": None, **offer}],
            received_at=NOW.replace(tzinfo=None), last_message_at=NOW.replace(tzinfo=None),
        ))
        session.commit()

    html = client_of(tracker, tmp_path).get("/inbox").text

    headings = re.findall(r'<h3 class="inbox-heading">(.*?)</h3>', html)
    assert "Возможно, вы имели в виду" in headings and "Нашёл" in headings


def test_an_old_stored_offer_is_a_variant_with_add(tracker, tmp_path):
    item = with_offers(tracker, [{
        "external_id": "1", "name": "Старая игра", "original_name": "Old Game", "released": "2026-10-29",
        "details": "ПК", "heading": "Это оно?", "shown": True,
    }])

    [row] = variant_rows(block(client_of(tracker, tmp_path).get("/inbox").text, item))

    assert lines(row) == ["Старая игра", "Old Game · 2026", "ПК", ""] and side(row) == "+"


def test_an_item_without_variants_has_no_rows(tracker, tmp_path):
    item = with_offers(tracker, [], text="🔥🔥🔥")

    html = client_of(tracker, tmp_path).get("/inbox").text

    assert "inbox-heading" not in block(html, item) and state(html, item) == "🎮 Игра · без ответа · 12:00"


def test_the_number_of_reads_grows_neither_with_the_items_nor_with_the_variants(tracker):
    run(tracker.add_title(GAME, WUKONG))
    for _ in range(3):
        not_chosen(tracker)
    three = reads_of(tracker, tracker.inbox_items)
    for _ in range(7):
        not_chosen(tracker)

    assert reads_of(tracker, tracker.inbox_items) == three and len(left(tracker)) == 10


# --- «+» (4.2) ---------------------------------------------------------------------------------------


def test_add_with_htmx_draws_the_item_again_unfolded_with_the_notice(tracker, tmp_path):
    item = not_chosen(tracker)
    other = unanswered(tracker, "другое")

    response = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX)

    html = response.text
    assert response.status_code == 200 and html.lstrip().startswith(f'<li class="inbox-item" id="inbox-{item}">')
    assert "<html" not in html and f'id="inbox-{other}"' not in html
    assert f'id="inbox-{item}-open" name="open" value="1" checked' in html
    assert '<div id="inbox-notice" hx-swap-oob="true">' in html and html.count("hx-swap-oob") == 1
    assert notice_text(html) == "Добавлено в список: «Phantom Blade Zero»"
    assert sides(html) == ["×", "+", "+"] and lines(variant_rows(html)[0])[-1] == "✓ В списке · Хочу поиграть"
    [title] = run(tracker.list_titles())
    assert link(variant_rows(html)[0]) == f"/titles/{title.id}"
    assert f'action="/inbox/{item}/take-back/0" hx-post="/inbox/{item}/take-back/0"' in variant_rows(html)[0]
    assert DONE_BUTTON in html and ">Убрать</button>" not in html and f'action="/inbox/{item}/remove"' in html
    assert state(html, item) == "🎮 Игра · добавлено 1 · 12:00" and '<span class="inbox-badge">добавлено 1</span>' in html
    assert left(tracker) == [other, item]


def test_the_notice_asks_to_mark_the_seasons_of_a_series(tracker, tmp_path):
    item = take(tracker, "Сериал «Dead-End Job»")
    found = run(tracker.answer_kind(item, TitleKind.SERIES)).variants
    assert found is not None
    run(tracker.end_inbox_item(item))

    html = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX).text

    assert notice_text(html).endswith("». Сезоны, которые уже посмотрели, отметьте в карточке")


def test_add_without_htmx_goes_back_to_the_unfolded_item_with_the_notice(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)

    response = client.post(f"/inbox/{item}/add/2")

    assert response.status_code == 303 and response.headers["location"] == f"/inbox?open={item}#inbox-{item}"
    html = client.get(f"/inbox?open={item}").text
    assert notice_text(html) == "Добавлено в список: «Elden Ring»" and sides(html) == ["+", "+", "×"]
    assert "scroll from:window" not in html  # the page scrolls to the item itself: that must not take the notice away


def test_a_title_that_got_into_the_list_meanwhile_is_said_to_be_there(tracker, tmp_path):
    item = not_chosen(tracker)
    run(tracker.add_title(GAME, PHANTOM))

    html = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX).text

    assert notice_text(html) == "Этот тайтл уже в списке" and sides(html) == ["›", "+", "+"]
    assert DONE_BUTTON in html  # the owner wanted it here: the variant counts as added


def test_a_variant_whose_title_was_deleted_from_the_list_is_added_no_more(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{item}/add/0", headers=HTMX)
    [title] = run(tracker.list_titles())
    run(tracker.delete_title(title.id))

    html = client.get("/inbox").text

    assert sides(html) == ["+", "+", "+"] and DONE_BUTTON not in html
    assert state(html, item) == "🎮 Игра · 3 варианта · 12:00"
    assert run(tracker.inbox_item(item)).variants[0].added  # the bot's list keeps its «✅»


def test_one_title_in_two_items_reads_its_own_state_in_each(tracker, tmp_path):
    first, second = not_chosen(tracker), not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{first}/add/0", headers=HTMX)

    html = client.get("/inbox").text

    assert sides(block(html, first)) == sides(block(html, second)) == ["×", "+", "+"]
    assert DONE_BUTTON in block(html, first) and DONE_BUTTON not in block(html, second)


# --- «×» (4.2) ---------------------------------------------------------------------------------------


def test_take_back_deletes_the_title_and_the_row_gets_add_again(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{item}/add/0", headers=HTMX)

    html = client.post(f"/inbox/{item}/take-back/0", headers=HTMX).text

    assert run(tracker.list_titles()) == [] and left(tracker) == [item]
    assert notice_text(html) == "Убрано из списка: «Phantom Blade Zero»" and sides(html) == ["+", "+", "+"]
    assert DONE_BUTTON not in html and f'id="inbox-{item}-open" name="open" value="1" checked' in html
    assert sides(client.post(f"/inbox/{item}/add/0", headers=HTMX).text) == ["×", "+", "+"]  # and once more


def test_take_back_of_a_title_this_browser_did_not_add_is_refused_under_its_row(tracker, tmp_path):
    item = not_chosen(tracker)
    run(tracker.add_title(GAME, PHANTOM))

    html = client_of(tracker, tmp_path).post(f"/inbox/{item}/take-back/0", headers=HTMX).text

    assert error_markup(REFUSED) in without_icons(variant_rows(html)[0]) and html.count('role="alert"') == 1
    assert len(run(tracker.list_titles())) == 1 and notice_text(html) is None


def test_take_back_of_a_title_gone_already_says_so(tracker, tmp_path):
    item = not_chosen(tracker)

    html = client_of(tracker, tmp_path).post(f"/inbox/{item}/take-back/0", headers=HTMX).text

    assert notice_text(html) == "Тайтла уже нет в списке" and sides(html) == ["+", "+", "+"]


def test_take_back_without_htmx_goes_back_to_the_unfolded_item(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{item}/add/0")

    response = client.post(f"/inbox/{item}/take-back/0")
    again = client.post(f"/inbox/{item}/take-back/9")

    assert response.status_code == again.status_code == 303
    assert response.headers["location"] == f"/inbox?open={item}#inbox-{item}" and run(tracker.list_titles()) == []
    assert notice_text(client.get("/inbox").text) == "Убрано из списка: «Phantom Blade Zero»"


def test_take_back_at_an_item_that_is_gone_deletes_nothing(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{item}/add/0", headers=HTMX)
    run(tracker.forget_inbox_item(item))

    response = client.post(f"/inbox/{item}/take-back/0", headers=HTMX)

    assert "inbox-item" not in response.text and menu_item(response.text, "/inbox")[0] == "Входящие"
    assert len(run(tracker.list_titles())) == 1


# --- the failures of «+» ------------------------------------------------------------------------------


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
    assert sides(response.text) == ["+", "+", "+"] and response.text.count('role="alert"') == 1
    assert DONE_BUTTON not in response.text and not run(tracker.list_titles()) and left(tracker) == [item]


def test_a_failure_without_htmx_is_said_once_on_the_page(tracker, clients, tmp_path, caplog):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    broken_source(clients)

    with caplog.at_level(logging.WARNING):
        response = client.post(f"/inbox/{item}/add/0")

    assert response.status_code == 303 and response.headers["location"] == f"/inbox?open={item}#inbox-{item}"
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
    assert plain.status_code == 303 and plain.headers["location"].startswith("/inbox")
    assert notice_text(client.get("/inbox").text) == "Эта запись уже разобрана"
    assert left(tracker) == [other] and not run(tracker.list_titles())


def test_an_item_removed_during_the_add_empties_its_place_and_the_title_stays(tracker, tmp_path, monkeypatch):
    item = not_chosen(tracker)
    real = tracker._titles.add_title

    async def removed_meanwhile(kind, external_id):
        await tracker.forget_inbox_item(item)
        return await real(kind, external_id)

    monkeypatch.setattr(tracker._titles, "add_title", removed_meanwhile)

    response = client_of(tracker, tmp_path).post(f"/inbox/{item}/add/0", headers=HTMX)

    assert 'class="inbox-item"' not in response.text and 'class="inbox-gone"' not in response.text
    assert menu_item(response.text, "/inbox") == ("Входящие", True)
    assert notice_text(response.text) == "Добавлено в список: «Phantom Blade Zero»"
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


def test_restore_after_done_keeps_the_title_and_the_item_reads_done_again(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    client.post(f"/inbox/{item}/add/0", headers=HTMX)
    client.post(f"/inbox/{item}/remove", headers=HTMX)

    html = client.post(f"/inbox/{item}/restore", headers=HTMX).text

    assert left(tracker) == [item] and len(run(tracker.list_titles())) == 1
    assert DONE_BUTTON in html and sides(html) == ["×", "+", "+"]


def test_add_needs_the_sign_in(tracker, tmp_path):
    item = not_chosen(tracker)
    anonymous = client_of(tracker, tmp_path, signed_in=False)

    plain = anonymous.post(f"/inbox/{item}/add/0")
    with_htmx = anonymous.post(f"/inbox/{item}/add/0", headers=HTMX)

    assert plain.status_code == 303 and with_htmx.status_code == 401 and not run(tracker.list_titles())


def test_the_core_answers_added_for_the_press_of_the_tab(tracker):
    item = not_chosen(tracker)

    assert run(tracker.add_offer(item, 0)).outcome == InboxOutcome.ADDED


# --- a kind without its source (KI-100) ---------------------------------------------------------------


def test_the_tab_opens_on_a_core_without_the_source_of_a_variant(tracker, tmp_path):
    item = not_chosen(tracker)
    run(tracker.add_title(GAME, WUKONG))
    bare = Tracker(tracker.session_factory, clock=lambda: NOW, sender=FakeSender(), sources={})
    client = client_of(bare, tmp_path)

    page = client.get("/inbox")
    pressed = client.post(f"/inbox/{item}/add/0", headers=HTMX)

    assert page.status_code == 200 and sides(block(page.text, item)) == ["+", "+", "+"]
    assert error_markup(NO_KEYS) in without_icons(variant_rows(pressed.text)[0])


# --- the look from a variant (4.3) and the way back (3.3) ----------------------------------------------


def back_bar(html):
    return re.search(r'<a class="back-link" href="([^"]+)">.*?<span>([^<]+)</span>', html, re.S).groups()


def test_the_look_of_a_variant_goes_back_to_the_unfolded_item_and_adds_the_variant(tracker, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)

    html = client.get(link(variant_rows(client.get("/inbox").text)[0])).text

    assert back_bar(html) == (f"/inbox?open={item}#inbox-{item}", "Входящие") and menu_item(html, "/inbox")[1]
    form = re.search(r'<form method="post" action="([^"]+)">(.*?)</form>', html.split("preview-actions")[1], re.S)
    assert form.group(1) == f"/inbox/{item}/add/0" and "hidden" not in form.group(2)
    response = client.post(form.group(1))
    assert response.headers["location"] == f"/inbox?open={item}#inbox-{item}" and left(tracker) == [item]
    assert sides(client.get("/inbox").text) == ["×", "+", "+"]


@pytest.mark.parametrize("params", [{"inbox": "x", "variant": "0"}, {"variant": "0"}, {"inbox": "1", "variant": "x"},
                                    {"inbox": "1", "variant": "-1"}, {"inbox": "1"}])
def test_the_look_without_both_numbers_is_the_one_of_the_search(tracker, tmp_path, params):
    html = client_of(tracker, tmp_path).get("/search/preview", params={"kind": "game", "id": PHANTOM, **params}).text

    assert back_bar(html)[1] == "Поиск" and menu_item(html, "/search")[1] and 'action="/titles"' in html


def test_a_look_that_failed_has_the_button_back_to_the_inbox(tracker, clients, tmp_path):
    item = not_chosen(tracker)
    client = client_of(tracker, tmp_path)
    place = f"/inbox?open={item}#inbox-{item}"
    broken_source(clients)

    failed = client.get("/search/preview", params={"kind": "game", "id": PHANTOM, "inbox": item, "variant": 0}).text
    missing = client.get("/search/preview", params={"kind": "robot", "id": "1", "inbox": item, "variant": 0}).text

    assert f'<a class="button-link secondary" href="{place}">Назад ко «Входящим»</a>' in failed
    assert back_bar(failed) == (place, "Входящие")
    assert f'<a class="button-link secondary" href="{place}">Назад ко «Входящим»</a>' in missing


@pytest.mark.parametrize(("query", "expected"), [
    ("?open=7", "/inbox?open=7#inbox-7"), ("", "/inbox"), ("?open=x", "/inbox?open=x"),
])
def test_the_card_goes_back_to_the_unfolded_item(tracker, tmp_path, query, expected):
    title = run(tracker.add_title(GAME, WUKONG)).title_id
    client = client_of(tracker, tmp_path)

    html = client.get(f"/titles/{title}", headers={"Referer": f"http://localhost/inbox{query}"}).text

    assert back_bar(html) == (expected, "Входящие")


# --- the names (5) and «Найти» -------------------------------------------------------------------------


def chips(html):
    return [
        (address.replace("&amp;", "&"), name)
        for address, name in re.findall(r'<a class="name-link" href="([^"]+)"><span>([^<]+)</span></a>', html)
    ]


def test_an_item_without_a_kind_shows_its_names_in_the_normal_form_as_links_to_the_search(tracker, tmp_path):
    item = unanswered(tracker, POST_32)

    html = client_of(tracker, tmp_path).get("/inbox").text

    shown = block(html, item)
    assert LOOKS_LIKE in shown and MORE_LOOKS_LIKE not in shown
    names = chips(shown)
    assert names[0] == (f"/search?q=%D0%92%D0%B5%D0%B4%D1%8C%D0%BC%D0%B0%D0%BA+4&inbox={item}", "Ведьмак 4")
    words = {1: "название", 2: "названия", 3: "названия", 4: "названия"}.get(len(names), "названий")
    assert state(html, item) == f"Тип не выбран · {len(names)} {words} · 12:00"


def test_the_names_of_an_item_with_a_kind_carry_it_and_the_page_asks_no_source(tracker, clients, tmp_path):
    item = with_offers(tracker, [], text=POST_31)

    html = client_of(tracker, tmp_path).get("/inbox").text

    names = chips(block(html, item))
    assert names[0] == (f"/search?kind=game&q=Dispatch&inbox={item}", "Dispatch") and len(names) > 1
    assert clients.requests == [] and state(html, item) == "🎮 Игра · без ответа · 12:00"  # with a kind: the reason


@pytest.mark.parametrize(("count", "words"), [(1, "1 вариант"), (2, "2 варианта"), (5, "5 вариантов")])
def test_the_count_of_the_variants_has_its_plural(tracker, tmp_path, count, words):
    item = with_offers(tracker, [
        {"external_id": str(n), "name": f"Игра {n}", "original_name": "", "released": None, "details": None}
        for n in range(1, count + 1)
    ])

    assert state(client_of(tracker, tmp_path).get("/inbox").text, item) == f"🎮 Игра · {words} · 12:00"


def test_at_most_eight_names_each_once(tracker):
    words = ("Альфа", "Бета", "Гамма", "Дельта", "Омега", "Сигма", "Каппа", "Лямбда", "Тета", "Йота")
    item = unanswered(tracker, "Новости: " + ", ".join(f"«{word}»" for word in words) + " и снова «Альфа»")

    names = run(tracker.inbox_item(item)).names

    assert len(names) == 8 == len(set(names))


def test_two_writings_of_one_normal_form_are_one_name(tracker):
    item = unanswered(tracker, "«Ведьмака 4» покажут скоро. Ждём «Ведьмак 4»")

    assert run(tracker.inbox_item(item)).names == ("Ведьмак 4",)


def test_a_name_that_is_a_variant_shown_above_is_left_out(tracker, tmp_path):
    text = "Новости: «Альфа», «Beta Game» и «Гамма»"
    offer = {"released": None, "details": None}
    item = with_offers(tracker, [
        {"external_id": "1", "name": "АЛЬФА", "original_name": "", **offer},
        {"external_id": "2", "name": "Бета", "original_name": "Beta: Game", **offer},
    ], text=text)

    shown = block(client_of(tracker, tmp_path).get("/inbox").text, item)

    assert [name for _, name in chips(shown)] == ["Гамма"] and MORE_LOOKS_LIKE in shown and LOOKS_LIKE not in shown


def test_no_names_no_heading(tracker, tmp_path):
    item = unanswered(tracker, "🔥🔥🔥")

    html = client_of(tracker, tmp_path).get("/inbox").text

    assert "inbox-heading" not in html and run(tracker.inbox_item(item)).names == ()
    assert state(html, item) == "Тип не выбран · без ответа · 12:00"


def test_find_opens_the_search_with_the_query_of_the_item(tracker, tmp_path):
    item = unanswered(tracker, POST_32)

    shown = block(client_of(tracker, tmp_path).get("/inbox").text, item)

    assert (f'<a class="button-link" href="/search?q=%D0%92%D0%B5%D0%B4%D1%8C%D0%BC%D0%B0%D0%BA+4&amp;inbox={item}">'
            "Найти</a>") in shown
