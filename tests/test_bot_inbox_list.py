"""The bot's list of variants of «Входящие» (spec 6 of 9.2b) through a real aiogram Dispatcher, the real core and the
fakes of the sources on the saved answers: the list's text and buttons in every state of a variant, the album (two or
more posters, one, none, refused), «печатает…», each press of 6.4, the old cards' buttons, links without a question,
the list of an item a new post moved to «Входящие», the links «трейлер» (9.2e.08)."""

import asyncio
import html
import re
from urllib.parse import parse_qs, quote_plus, urlsplit

import pytest
from aiogram import Bot
from aiogram.types import CallbackQuery, Message

from app.bot import inbox_handlers, inbox_list
from app.tracker import inbox_answers
from app.tracker.core import InboxReason, InboxState, TitleKind, VariantList, VariantRow
from inbox_fakes import Clients, samples, tracker_on
from test_bot_inbox import OWNER, Conversation

PAUSE = 0.15
NOT_FOUND = "Не нашёл — сохранил во «Входящие». Разберите в веб-приложении."
SEASONS_QUESTION = "Какие сезоны вы уже посмотрели?"
SAMPLE_5 = """Нашёл в посте:

1. 🎮 Phantom Blade Zero
выйдет в 2026 · ПК, PS5 · трейлер

2. 🎮 Black Myth: Wukong
2024 · ПК, PS5, Xbox Series X|S · трейлер

3. 🎮 Elden Ring
2022 · ПК, PS5, PS4, Xbox Series X|S, Xbox One, Switch 2 · трейлер"""
PHANTOM, WUKONG, ELDEN = "250618", "136879", "119133"
COVER = "https://images.igdb.com/igdb/image/upload/t_cover_big_2x/"


@pytest.fixture(autouse=True)
def short_pause(monkeypatch):
    monkeypatch.setattr(inbox_handlers, "PAUSE_SECONDS", PAUSE)


@pytest.fixture
def clients():
    return Clients()


@pytest.fixture
def tracker(clients):
    return tracker_on(clients)


class Said(list):
    """("message", text, rows), ("popup", text), ("edit", rows), ("album", [(photo, caption)]), ("photo", photo,
    caption), ("typing", chat). The text of a message sent as HTML is what the owner reads of it; `sent` keeps every
    message as it went: (text, arguments)."""

    def __init__(self):
        super().__init__()
        self.sent = []

    def of(self, what):
        return [entry for entry in self if entry[0] == what]

    def texts(self):
        return [entry[1] for entry in self.of("message")]


def rows_of(markup):
    return [[(b.text, b.callback_data) for b in row] for row in markup.inline_keyboard] if markup else []


def labels(rows):
    return [text for row in rows for text, _ in row]


@pytest.fixture
def telegram(monkeypatch):
    said = Said()

    async def message_answer(self, text=None, **kwargs):
        said.sent.append((text, kwargs))
        if kwargs.get("parse_mode") == "HTML":
            text = html.unescape(re.sub(r"<[^>]*>", "", text))
        said.append(("message", text, rows_of(kwargs.get("reply_markup"))))

    async def callback_answer(self, text=None, **kwargs):
        said.append(("popup", text))

    async def edit_reply_markup(self, reply_markup=None, **kwargs):
        said.append(("edit", rows_of(reply_markup)))

    async def answer_media_group(self, media, **kwargs):
        said.append(("album", [(photo.media, photo.caption) for photo in media]))

    async def answer_photo(self, photo, **kwargs):
        said.append(("photo", photo, kwargs.get("caption")))

    async def send_chat_action(self, chat_id, action, **kwargs):
        said.append(("typing", chat_id))

    monkeypatch.setattr(Message, "answer", message_answer)
    monkeypatch.setattr(CallbackQuery, "answer", callback_answer)
    monkeypatch.setattr(Message, "edit_reply_markup", edit_reply_markup)
    monkeypatch.setattr(Message, "answer_media_group", answer_media_group)
    monkeypatch.setattr(Message, "answer_photo", answer_photo)
    monkeypatch.setattr(Bot, "send_chat_action", send_chat_action)
    return said


def talk(tracker, *steps):
    """Each step: a text to send (then the pause runs out) or a button to press."""
    async def go():
        chat = Conversation(tracker)
        for step in steps:
            if step.startswith("inb:"):
                await chat.press(step)
            else:
                await chat.say(step)
                await asyncio.sleep(PAUSE * 3)

    asyncio.run(go())


def listed(tracker, telegram, text=None, kind="game"):
    """`text` (sample 5) sent and its kind pressed; what the bot said is forgotten."""
    talk(tracker, text or samples()[5], f"inb:1:k:{kind}")
    telegram.clear()


def item(tracker, item_id=1):
    return asyncio.run(tracker.inbox_item(item_id))


# --- the list and the album ----------------------------------------------------------------------------------


def test_a_kind_press_sends_the_album_then_the_list_with_its_buttons(tracker, telegram):
    talk(tracker, samples()[5], "inb:1:k:game")

    start = telegram.index(("popup", "Ищу…"))
    assert telegram[start + 1] == ("edit", [])  # the buttons of «Что это?» go
    assert ("typing", OWNER) in telegram
    [album] = telegram.of("album")
    assert [caption for _, caption in album[1]] == ["1", "2", "3"]
    assert all(photo.startswith(COVER) for photo, _ in album[1])
    _, text, rows = telegram.of("message")[-1]
    assert telegram.index(album) < telegram.index(telegram.of("message")[-1])  # the album first
    assert text == SAMPLE_5
    assert rows == [
        [("1. Phantom Blade Zero", "inb:1:v:0")], [("2. Black Myth: Wukong", "inb:1:v:1")],
        [("3. Elden Ring", "inb:1:v:2")], [("Ничего из этого", "inb:1:e")],
    ]
    assert item(tracker).state == InboxState.WAITING


def test_one_poster_is_one_photo_with_its_number(tracker, telegram):
    talk(tracker, samples()[10], "inb:1:k:game")

    assert telegram.of("album") == []
    [(_, photo, caption)] = telegram.of("photo")
    assert photo.startswith(COVER) and caption == "1"


def test_no_poster_no_album(telegram):
    tracker = tracker_on(Clients(extra={"game:Без обложки": [{"id": 1, "name": "Без обложки", "game_type": 0}]}))

    talk(tracker, "Без обложки", "inb:1:k:game")

    assert telegram.of("album") == telegram.of("photo") == []
    _, text, rows = telegram.of("message")[-1]
    assert text.startswith("Нашёл:\n\n1. 🎮 Без обложки\n") and labels(rows) == ["1. Без обложки", "Ничего из этого"]


def test_a_refused_album_is_a_warning_and_the_list_comes_alone(tracker, telegram, monkeypatch, caplog):
    async def refused(self, media, **kwargs):
        raise RuntimeError("Bad Request: wrong file identifier/HTTP URL specified")

    monkeypatch.setattr(Message, "answer_media_group", refused)

    talk(tracker, samples()[5], "inb:1:k:game")

    assert telegram.texts()[-1] == SAMPLE_5
    assert "Telegram refused the posters of inbox item 1" in caplog.text


def test_the_list_marks_a_title_in_the_list_and_an_added_one():
    row = dict(poster=None, title_id=7, kind=TitleKind.GAME)
    variants = VariantList(3, "Нашёл в посте:", (
        VariantRow(0, "🎮 A\n2025 · ПК · уже в списке", "A", added=False, in_list=True, **row),
        VariantRow(1, "🎮 B\n2026 · ✅ добавлено", "B", added=True, in_list=True, **row),
        VariantRow(2, "🎬 C (Си)\n2026", "C", added=False, in_list=False, poster=None, title_id=None,
                   kind=TitleKind.MOVIE),
    ))

    assert inbox_list.list_text(variants, "Предыдущий…\n\n") == (
        "Предыдущий…\n\nНашёл в посте:\n\n1. 🎮 A\n2025 · ПК · уже в списке\n\n2. 🎮 B\n2026 · ✅ добавлено\n\n"
        "3. 🎬 C (Си)\n2026"
    )
    assert rows_of(inbox_list.list_markup(variants)) == [
        [("1. A · в списке", "inb:3:v:0")], [("✅ 2. B", "inb:3:v:1")], [("3. C", "inb:3:v:2")], [("Готово", "inb:3:e")],
    ]


# --- «трейлер» (9.2e.08) ------------------------------------------------------------------------------------


def links_in(text):
    """The addresses of the links of a message, in their order."""
    return [html.unescape(address) for address in re.findall(r'<a href="([^"]*)">трейлер</a>', text)]


def search(words):
    return f"https://www.youtube.com/results?search_query={quote_plus(words)}"


def igdb_videos(number, name, video):
    return {f"videos:igdb:{number}": {"id": int(number), "name": name, "videos": [{"id": 1, "name": "Launch Trailer", "video_id": video}]}}


def test_each_variant_has_the_link_to_its_trailer_or_to_the_search_and_no_preview(telegram):
    clients = Clients(extra=igdb_videos(ELDEN, "Elden Ring", "AKXiKBnzpBQ"))

    talk(tracker_on(clients), samples()[5], "inb:1:k:game")

    text, sent = telegram.sent[-1]
    assert links_in(text) == [
        search("Phantom Blade Zero трейлер"), search("Black Myth: Wukong трейлер"),
        "https://www.youtube.com/watch?v=AKXiKBnzpBQ",
    ]
    assert sent["parse_mode"] == "HTML" and sent["link_preview_options"].is_disabled is True
    assert clients.requests.videos == [("igdb", PHANTOM), ("igdb", WUKONG), ("igdb", ELDEN)]


@pytest.mark.parametrize("kind, sample, words", [("movie", "Дюна", r".+ \d{4} трейлер"), ("series", None, r".+ сезон 1 трейлер")])
def test_the_search_names_the_year_of_a_film_and_season_1_of_a_series(tracker, telegram, kind, sample, words):
    talk(tracker, sample or samples()[2], f"inb:1:k:{kind}")

    found = links_in(telegram.sent[-1][0])
    assert found and all(re.fullmatch(words, parse_qs(urlsplit(one).query)["search_query"][0]) for one in found)


def test_names_with_signs_of_markup_are_whole_in_the_list(telegram):
    name = 'A<b>c & "D" \'E\' &amp; #1+1'
    tracker = tracker_on(Clients(extra={"game:Знаки": [{"id": 1, "name": name, "game_type": 0}]}))

    talk(tracker, "Знаки", "inb:1:k:game")

    _, text, rows = telegram.of("message")[-1]
    assert text == f"Нашёл:\n\n1. 🎮 {name}\nдата не объявлена · трейлер" and labels(rows)[0] == f"1. {name}"
    assert "<b>" not in telegram.sent[-1][0] and links_in(telegram.sent[-1][0]) == [search(f"{name} трейлер")]


def test_the_line_about_the_previous_post_and_the_heading_are_escaped_too():
    variants = VariantList(1, "Нашёл <1>:", ())

    assert inbox_list.list_text(variants, "Пост & <b>\n\n") == "Пост &amp; &lt;b&gt;\n\nНашёл &lt;1&gt;:"


def test_a_link_of_a_source_gives_the_list_with_its_trailer_without_a_question(clients, telegram):
    talk(tracker_on(clients), "https://www.themoviedb.org/movie/1485839")

    assert clients.requests.videos == [("tmdb", "1485839")]
    assert len(links_in(telegram.sent[-1][0])) == 1


@pytest.mark.parametrize("broken", ["slow", "down"])
def test_a_source_slow_or_down_with_trailers_neither_holds_nor_loses_the_list(clients, telegram, monkeypatch, broken):
    async def no_videos(ids):
        if broken == "slow":
            await asyncio.sleep(30)
        raise ConnectionError("no")

    monkeypatch.setattr(inbox_answers, "BOT_SECONDS", 0.05)
    tracker = tracker_on(clients)
    monkeypatch.setattr(tracker.sources[TitleKind.GAME], "trailers", no_videos)

    talk(tracker, samples()[5], "inb:1:k:game")

    assert telegram.texts()[-1] == SAMPLE_5
    assert links_in(telegram.sent[-1][0])[0] == search("Phantom Blade Zero трейлер")


def test_an_add_changes_the_buttons_alone_and_asks_for_no_trailer_and_the_tab_asks_none(clients, telegram):
    tracker = tracker_on(clients)
    listed(tracker, telegram)
    clients.requests.videos.clear()

    talk(tracker, "inb:1:v:0")
    entry = item(tracker)

    assert len(telegram.of("edit")) == 1 and clients.requests.videos == []
    assert [variant.trailer for variant in entry.variants] == ["", "", ""]


def test_typing_is_sent_again_every_4_seconds_until_the_answer(monkeypatch):
    sent = []

    async def go():
        third = asyncio.Event()

        async def send_chat_action(self, chat_id, action, **kwargs):
            sent.append((chat_id, action))
            if len(sent) == 3:
                third.set()

        monkeypatch.setattr(Bot, "send_chat_action", send_chat_action)
        monkeypatch.setattr(inbox_list, "TYPING_EVERY", 0.05)
        async with inbox_list.typing(Bot(token="123456:TEST"), OWNER):
            await asyncio.wait_for(third.wait(), 10)  # by the sends, not by the clock (KI-117)
        count = len(sent)
        await asyncio.sleep(0.2)  # the answer is given: no more of them
        return count

    assert asyncio.run(go()) == len(sent) >= 3 and sent[0] == (OWNER, "typing")


def test_nothing_found_the_source_failed_and_games_not_connected_are_said_and_kept(clients, telegram):
    tracker = tracker_on(clients)
    talk(tracker, "Fabula Rasa", "inb:1:k:game")  # IGDB has no Fabula Rasa
    assert telegram.texts()[-1] == NOT_FOUND

    clients.tmdb.fail_from = 1
    talk(tracker, "Дюна", "inb:2:k:movie")
    assert telegram.texts()[-1] == "Не удалось связаться с TMDb — сохранил во «Входящие»."
    assert item(tracker, 2).reason == InboxReason.SOURCE_FAILED

    unconnected = tracker_on(Clients(igdb_keys=False))
    talk(unconnected, "Hades 2", "inb:1:k:game")
    assert telegram.texts()[-1] == "Игры не подключены: нет ключей IGDB в .env — сохранил во «Входящие»."


# --- the presses -------------------------------------------------------------------------------------------


def test_a_variant_is_added_its_card_shown_and_the_buttons_changed(tracker, telegram):
    listed(tracker, telegram)

    talk(tracker, "inb:1:v:0")

    assert telegram[0] == ("popup", "Добавляю…")
    [(_, rows)] = telegram.of("edit")
    assert labels(rows) == ["✅ 1. Phantom Blade Zero", "2. Black Myth: Wukong", "3. Elden Ring", "Готово"]
    [text] = telegram.texts()  # no seasons question for a game
    assert text.startswith("✅ Добавлено в список\n\n🎮 Игра · Хочу поиграть\nPhantom Blade Zero")
    assert item(tracker).state == InboxState.WAITING


def test_a_series_variant_asks_the_watched_seasons(tracker, telegram):
    listed(tracker, telegram, samples()[2], "series")

    talk(tracker, "inb:1:v:0")

    first, second = telegram.texts()
    assert first.startswith("✅ Добавлено в список\n\n📺 Сериал")
    assert second.startswith(SEASONS_QUESTION)


def test_two_adds_then_done(tracker, telegram):
    listed(tracker, telegram)

    talk(tracker, "inb:1:v:0", "inb:1:v:2")
    assert labels(telegram.of("edit")[-1][1]) == ["✅ 1. Phantom Blade Zero", "2. Black Myth: Wukong", "✅ 3. Elden Ring", "Готово"]
    telegram.clear()

    talk(tracker, "inb:1:e")

    assert telegram == [("popup", None), ("edit", []), ("message", "Готово: добавлено 2 тайтла.", [])]
    assert item(tracker) is None


@pytest.mark.parametrize(("count", "text"), [
    (1, "Готово: добавлен 1 тайтл."), (5, "Готово: добавлено 5 тайтлов."), (21, "Готово: добавлен 21 тайтл."),
])
def test_done_counts_in_words(tracker, telegram, monkeypatch, count, text):
    listed(tracker, telegram)

    async def done(item_id):
        return inbox_handlers.InboxReply(inbox_handlers.InboxOutcome.DONE, TitleKind.GAME, count=count)

    monkeypatch.setattr(tracker, "end_inbox_item", done)

    talk(tracker, "inb:1:e")

    assert telegram.texts() == [text]


def test_nothing_of_these_moves_the_item_to_the_inbox(tracker, telegram):
    listed(tracker, telegram)

    talk(tracker, "inb:1:e")

    assert telegram == [
        ("popup", None), ("edit", []),
        ("message", "Сохранил во «Входящие» — там видны те же варианты и «Найти».", []),
    ]
    assert (item(tracker).state, item(tracker).reason) == (InboxState.INBOX, InboxReason.NOT_CHOSEN)


def test_an_added_variant_and_a_title_in_the_list_are_popups(tracker, telegram):
    asyncio.run(tracker.add_title(TitleKind.GAME, ELDEN))
    listed(tracker, telegram)

    talk(tracker, "inb:1:v:2")
    assert telegram == [("popup", "Уже в списке")]

    talk(tracker, "inb:1:v:0")
    telegram.clear()
    talk(tracker, "inb:1:v:0")
    assert telegram == [("popup", "Уже добавлено")]


def test_the_list_shows_a_title_in_the_list(tracker, telegram):
    asyncio.run(tracker.add_title(TitleKind.GAME, ELDEN))

    talk(tracker, samples()[5], "inb:1:k:game")

    _, text, rows = telegram.of("message")[-1]
    assert text.endswith("Xbox One, Switch 2 · уже в списке · трейлер")
    assert labels(rows)[2] == "3. Elden Ring · в списке"


def test_a_variant_the_source_lost_says_so(tracker, clients, telegram):
    listed(tracker, telegram)
    for key in [k for k in clients.igdb.answers if k.startswith("game:")]:
        clients.igdb.answers[key] = [r for r in clients.igdb.answers[key] if str(r.get("id")) != PHANTOM]

    talk(tracker, "inb:1:v:0")

    assert telegram == [("popup", "Добавляю…"), ("message", "Не нашёл этот тайтл в IGDB — выберите другой.", [])]


def test_a_failing_source_keeps_the_buttons(tracker, clients, telegram):
    listed(tracker, telegram)
    clients.igdb.fail_from = 1

    talk(tracker, "inb:1:v:0")

    assert telegram == [
        ("popup", "Добавляю…"), ("message", "Не удалось получить данные из IGDB. Нажмите кнопку ещё раз чуть позже.", []),
    ]


def test_dead_numbers_old_cards_and_gone_items_are_popups(tracker, telegram):
    listed(tracker, telegram)

    talk(tracker, "inb:1:v:3", "inb:1:y:0", "inb:1:n:0", "inb:1:v:x")
    assert telegram == [("popup", "Эта кнопка больше не работает.")] * 4

    asyncio.run(tracker.forget_inbox_item(1))
    telegram.clear()
    talk(tracker, "inb:1:v:0", "inb:1:e")
    assert telegram == [("popup", "Эта запись уже разобрана.")] * 2


def test_done_on_the_web_then_a_variant_in_the_bot_adds_nothing(tracker, telegram):
    listed(tracker, telegram)
    asyncio.run(tracker.forget_inbox_item(1))  # «Готово — убрать запись» on the tab

    talk(tracker, "inb:1:v:1")

    assert telegram == [("popup", "Эта запись уже разобрана.")]
    assert asyncio.run(tracker.list_titles()) == []


# --- links and «Входящие» ------------------------------------------------------------------------------------


def test_a_steam_link_gets_the_list_at_once_without_a_question(tracker, telegram):
    talk(tracker, "https://store.steampowered.com/app/1245620/")

    [(_, text, rows)] = telegram.of("message")
    assert text.startswith("Нашёл в посте:\n\n1. 🎮 Elden Ring")
    assert rows == [[("1. Elden Ring", "inb:1:v:0")], [("Ничего из этого", "inb:1:e")]]
    assert len(telegram.of("photo")) == 1


def test_the_list_of_a_new_item_starts_with_the_line_about_the_previous_one(tracker, telegram):
    talk(tracker, "Привет", "https://store.steampowered.com/app/1245620/")

    assert telegram.texts()[-1].startswith("Предыдущий пост без ответа ушёл во «Входящие».\n\nНашёл в посте:")


def test_a_new_post_after_an_add_closes_the_previous_one_silently(tracker, telegram):
    listed(tracker, telegram)
    talk(tracker, "inb:1:v:0")
    telegram.clear()

    talk(tracker, "https://store.steampowered.com/app/1245620/")

    assert telegram.texts()[-1].startswith("Нашёл в посте:")  # no «Предыдущий…»
    assert item(tracker, 1) is None


def test_the_list_of_an_item_in_the_inbox_still_works_and_it_stays_there(tracker, telegram):
    talk(tracker, samples()[10], "Второй пост", "inb:1:k:game")

    assert telegram.texts()[-1].startswith("Нашёл в посте:\n\n1. 🎮 The Wolf Among Us Remastered")
    assert item(tracker, 1).state == InboxState.INBOX and item(tracker, 2).state == InboxState.WAITING

    talk(tracker, "inb:1:v:0")
    assert telegram.texts()[-1].startswith("✅ Добавлено в список")
    assert item(tracker, 1).state == InboxState.INBOX

    talk(tracker, "inb:1:e")
    assert telegram.texts()[-1] == "Готово: добавлен 1 тайтл." and item(tracker, 1) is None


def test_a_database_failure_at_the_last_button_answers_and_says_so(tracker, telegram, monkeypatch, caplog):
    listed(tracker, telegram)

    async def locked(item_id):
        raise RuntimeError("database is locked")

    monkeypatch.setattr(tracker, "end_inbox_item", locked)

    talk(tracker, "inb:1:e")

    assert telegram == [("popup", None), ("message", "Не удалось обработать ответ. Попробуйте ещё раз.", [])]
    assert "ending an inbox item failed" in caplog.text
