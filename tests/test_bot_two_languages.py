"""The bot in two languages (ticket 8.1.03, spec 3 and 3.1 of stage 8.1): both texts of each menu button, `/start`, the
cards and their buttons, the list, the test event and the list of variants in English; the login and the copy reports;
the search of «Трейлер». Through a real `Dispatcher` and the real core; Telegram is replaced by capturing what the bot
would say. The names of the fake titles are Latin, so any Russian letter in English is a text of the bot."""

import asyncio
import errno
import json
import re
from dataclasses import replace
from datetime import date, datetime, timezone

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy import select

from app import language
from app.bot import inbox_list
from app.bot.access import AccessMiddleware
from app.bot.app_links import AppLinks
from app.bot.tracker_handlers import (
    ADD_BUTTON, MY_TITLES_BUTTON, SUMMARY_BUTTON, TEST_EVENT_BUTTON, TelegramSender, bot_commands, main_keyboard,
    register_tracker_handlers,
)
from app.language import Language, Phrase, and_list, using
from app.tracker import actions, backup_events, cards, login_events, offer_cards, videos
from app.tracker.core import Tracker, VariantList
from app.tracker.db import create_session_factory
from app.tracker.models import Event, TitleKind, TitleStatus
from app.tracker.release_dates import ReleaseDate
from app.tracker.results import INBOX_REASONS, MEDIA_WORDS
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.web.devices import device_words
from app.tracker.seasons import Season
from test_tracker_series import FakeSeriesSource, show, weekly

OWNER = 42
RUSSIAN = re.compile("[А-Яа-яЁё]")
NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
LINKS = AppLinks("http://192.168.1.124:8080")


def run(coro):
    return asyncio.run(coro)


class FakeMovieSource:
    source_key = "tmdb_movie"

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        return MovieSnapshot(
            external_id=external_id, name="Dune", original_name="Dune: Part One", year=2021, genres=[],
            theatrical_date=date(2021, 9, 15),
        )


class FakeBot:
    def __init__(self):
        self.sent = []

    async def send_message(self, chat_id, text, reply_markup=None):
        self.sent.append(text)
        self.sent.extend(b.text for row in getattr(reply_markup, "inline_keyboard", []) for b in row)


@pytest.fixture
def telegram():
    return FakeBot()


@pytest.fixture
def tracker(telegram):
    silo = show("125988", "Silo", Season(1, "Сезон 1", 2, weekly("2023-05-05", 2)))
    series = FakeSeriesSource(replace(silo, genres=[]))  # the genres of a title are data: none here
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: NOW, sender=TelegramSender(telegram, OWNER),
        sources={"movie": FakeMovieSource(), "series": series},
    )


@pytest.fixture
def said(monkeypatch):
    """Every text the bot showed: messages, popups, the labels of the buttons and of the menu."""
    said = []

    def labels(markup):
        rows = getattr(markup, "inline_keyboard", None) or getattr(markup, "keyboard", None) or []
        return [button.text for row in rows for button in row]

    async def message_answer(self, text=None, **kwargs):
        said.append(text)
        said.extend(labels(kwargs.get("reply_markup")))

    async def callback_answer(self, text=None, **kwargs):
        if text is not None:
            said.append(text)

    async def edit_markup(self, reply_markup=None, **kwargs):
        said.extend(labels(reply_markup))

    monkeypatch.setattr(Message, "answer", message_answer)
    monkeypatch.setattr(CallbackQuery, "answer", callback_answer)
    monkeypatch.setattr(Message, "edit_reply_markup", edit_markup)
    return said


class Conversation:
    def __init__(self, tracker, links=None):
        self.dp = Dispatcher()
        self.dp.update.outer_middleware(AccessMiddleware([OWNER]))
        register_tracker_handlers(self.dp, tracker, [OWNER], links)
        self._number = 0

    def _feed(self, **update):
        self._number += 1
        run(self.dp.feed_update(Bot(token="123456:TEST"), Update(update_id=self._number, **update)))

    def _message(self, text):
        return Message(
            message_id=1, date=1, chat=Chat(id=OWNER, type="private"),
            from_user=User(id=OWNER, is_bot=False, first_name="x"), text=text,
        )

    def say(self, text):
        self._feed(message=self._message(text))

    def press(self, data):
        user = User(id=OWNER, is_bot=False, first_name="x")
        self._feed(callback_query=CallbackQuery(
            id="1", from_user=user, chat_instance="c", data=data, message=self._message("m"),
        ))


def russian_among(said):
    return [text for text in said if RUSSIAN.search(text)]


def both_of(phrase: Phrase):
    return [str.__str__(phrase), phrase.english]


# --- the menu ---------------------------------------------------------------------------------------------------------


def test_the_menu_and_the_commands_are_in_the_language_of_now():
    assert [b.text for row in main_keyboard().keyboard for b in row] == ["📚 Мои тайтлы", "📋 Сводка сейчас", "🧪 Тестовое событие"]
    assert [c.description for c in bot_commands()] == ["Сводка сейчас"]
    with using(Language.EN):
        assert [b.text for row in main_keyboard().keyboard for b in row] == ["📚 My titles", "📋 Summary now", "🧪 Test event"]
        assert [b.text for row in main_keyboard(LINKS).keyboard for b in row] == ["📋 Summary now"]
        assert [(c.command, c.description) for c in bot_commands()] == [("summary", "Summary now")]
        assert json.loads(main_keyboard().model_dump_json())["keyboard"][0][0]["text"] == "📚 My titles"


@pytest.mark.parametrize("button", [ADD_BUTTON, MY_TITLES_BUTTON, SUMMARY_BUTTON, TEST_EVENT_BUTTON])
@pytest.mark.parametrize("links", [None, LINKS], ids=["chat", "link"])
@pytest.mark.parametrize("chosen", list(Language))
def test_a_menu_button_of_either_language_is_known_and_never_taken_in(tracker, said, button, links, chosen):
    language.choose(chosen)

    for text in both_of(button):
        before = len(said)
        Conversation(tracker, links).say(text)
        assert len(said) > before, text

    assert run(tracker.inbox_item(1)) is None
    if chosen is Language.EN:
        assert russian_among(said) == []


# --- /start, the cards, the buttons under them -------------------------------------------------------------------------


@pytest.mark.parametrize("links", [None, LINKS], ids=["chat", "link"])
def test_start_in_english(tracker, said, links):
    language.choose(Language.EN)

    Conversation(tracker, links).say("/start")

    assert said[0].startswith("👋 The bot is running.") and russian_among(said) == []


def test_the_list_the_cards_and_their_buttons_in_english(tracker, said, telegram):
    movie = run(tracker.add_title(TitleKind.MOVIE, "438631")).title_id
    series = run(tracker.add_title(TitleKind.SERIES, "125988")).title_id
    language.choose(Language.EN)
    chat = Conversation(tracker)

    chat.say("📚 My titles")
    chat.press(f"tcard:{movie}")
    chat.press(f"tcard:{series}")
    chat.press(f"tact:seasons:{series}")
    seasons = run(tracker.watchable_seasons(series))
    chat.press(f"tsid:{series}:{seasons[0].id}")
    chat.press(f"tsid:{series}:done")
    chat.press(f"tact:watched:{movie}")
    chat.press(f"tact:watched:{movie}")
    chat.press(f"tact:delete:{movie}")
    chat.press(f"tdel:n:{movie}")
    chat.press("tdm:open")
    chat.press(f"tact:delete:{movie}")
    chat.press(f"tdel:y:{movie}")
    chat.press(f"tact:card:{movie}")
    for dead in ("tadd:movie", "tsea:1:2", "tact:nothing:1", "tsid:x:1", "tdel:z:1", "tdm:abc:go", "tev:gone", "twin:gone"):
        chat.press(dead)
    chat.say("➕ Добавить")

    assert russian_among(said) == []
    assert "Which seasons have you watched?" in " ".join(said)
    assert any(text.startswith("🎬 Film · Want to watch\nDune · Dune: Part One\nYear: 2021") for text in said)


def test_the_test_event_menu_and_the_rules_check_in_english(tracker, said, telegram):
    language.choose(Language.EN)
    chat = Conversation(tracker)

    chat.say("🧪 Test event")
    chat.press("tchk:open")
    chat.press("twin:friday")
    chat.press("twin:work-morning")
    chat.press("tev:backup-failed-local")
    chat.press("tev:backup-failed-drive")
    chat.press("tev:web-login")
    chat.say("📋 Summary now")

    assert russian_among(said) == [] and russian_among(telegram.sent) == []
    assert any(text.startswith("🧪 Test event “Sign-in to the app”: 🔐 Sign-in to the app: Android, Chrome, today at 14:32")
               for text in telegram.sent)


def test_the_buttons_of_the_messages_are_in_the_language_of_now():
    with using(Language.EN):
        made = [
            *actions.event_actions("movie_released", 1, 2, {"meta_url": "https://example.com"}, released=True),
            *actions.wishlist_actions([(1, ""), (2, "Hades")]),
            actions.steam_action("730"),
            *actions.video_actions("game_released", "https://youtube.com/1", "https://youtube.com/2"),
        ]
    assert [a.label for a in made] == [
        "✅ Watched", "📄 Card", "🛒 Open in Meta store", "📄 Card", "🗑 Remove", "📄 Hades", "🗑 Remove", "🛒 Open on Steam",
        "🎬 Trailer", "🔍 Reviews",
    ]
    assert actions.steam_action("730").label == "🛒 Открыть в Steam"


# --- the list of variants ----------------------------------------------------------------------------------------------


def offer(**fields):
    values = dict(
        kind=TitleKind.GAME, external_id="1", name="Hades II", original_name="", released=ReleaseDate.parse("2027-Q4"),
        details="PC", poster=None,
    )
    return offer_cards.Offer(**{**values, **fields})


def test_the_list_of_variants_in_english():
    today = date(2026, 12, 25)
    offers = [
        offer(expansion=True),
        offer(released=ReleaseDate.parse("2027-02-12"), added=True),
        offer(released=ReleaseDate.parse(None), details=None),
    ]
    with using(Language.EN):
        rows = tuple(offer_cards.variant_row(n, one, today, None, None) for n, one in enumerate(offers))
        listed = VariantList(1, offer_cards.list_heading(offers, name_message=False), rows)
        text = inbox_list.list_text(listed)
        buttons = [b.text for row in inbox_list.list_markup(listed).inline_keyboard for b in row]
        assert offer_cards.list_heading(offers, True) == "Found:"
        assert offer_cards.list_heading([offer(corrected=True)], False) == "Did you mean:"
    assert text.startswith("Found in the post:\n\n1. 🎮 Hades II\nexpansion · coming in Q4 2027 · PC")
    assert "coming 12 February 2027 · PC · ✅ added" in text and "date not announced" in text
    assert buttons[-1] == "Done" and russian_among([text, *buttons]) == []
    assert offer_cards.variant_text(offers[0], today, True) == "🎮 Hades II\nдополнение · выйдет в 4 квартале 2027 · ПК · уже в списке"  # a kept «PC» reads in Russian


def test_the_words_of_an_item_of_the_inbox_in_both_languages():
    with using(Language.EN):
        words = [str(word) for word in (*MEDIA_WORDS.values(), *INBOX_REASONS.values())]
    assert russian_among(words) == [] and str(MEDIA_WORDS["photo"]) == "картинка"


# --- the reports ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("event_type, start", [
    (login_events.WEB_LOGIN, "🔐 Sign-in to the app: Android, Chrome, today at 14:05, address 203.0.113.5.\n"),
    (login_events.WEB_LOGIN_LOCKED, "⚠️ Sign-in to the app is locked for 15 minutes: 5 wrong passwords in a row. "),
])
def test_the_login_report_is_worded_in_the_language_of_its_send(event_type, start):
    payload = login_events.payload_of("Android, Chrome", "203.0.113.5", datetime(2026, 12, 25, 14, 5))
    now = datetime(2026, 12, 25, 14, 6)
    with using(Language.EN):
        english = login_events.queued_text(event_type, payload, datetime(2026, 12, 25, 14, 5), now)
    assert english.startswith(start) and not RUSSIAN.search(english)
    assert "сегодня в 14:05" in login_events.queued_text(event_type, payload, datetime(2026, 12, 25, 14, 5), now)


def test_the_device_of_a_report_is_named_in_the_language_of_now():
    yandex = "Mozilla/5.0 (Linux; Android 14) YaBrowser/24.1 Chrome/120.0 Safari/537.36"
    assert (device_words(yandex), device_words("")) == ("Android, Яндекс Браузер", "неизвестное устройство")
    with using(Language.EN):
        assert (device_words(yandex), device_words("")) == ("Android, Yandex Browser", "unknown device")


def stored_reports(tracker):
    with tracker._backups.ctx.session_factory() as session:
        return [e.payload for e in session.scalars(select(Event).where(Event.type == backup_events.BACKUP_FAILED))]


@pytest.mark.parametrize("chosen", list(Language))
def test_a_failed_copy_is_stored_in_both_languages_and_sent_in_the_one_of_now(tracker, telegram, chosen):
    language.choose(chosen)

    async def scenario():
        await tracker._backups._report_failure(OSError(errno.ENOSPC, "no space"))
        await tracker.deliver_pending(force=True)

    run(scenario())

    [payload] = stored_reports(tracker)
    assert payload["text"] == (
        "⚠️ Копия базы не сделана: на диске нет места. Копий базы на этом ПК пока нет. Попробую снова через час."
    )
    assert payload["en"]["text"] == (
        "⚠️ The backup was not made: no space on the disk. There are no backups on this PC yet. I will try again in an hour."
    )
    assert telegram.sent == [payload["en"]["text"] if chosen is Language.EN else payload["text"]]


def test_the_report_of_a_copy_that_did_not_go_to_google_drive_is_stored_in_both_languages(tracker, telegram):
    from app.tracker.drive_state import DriveState

    async def scenario():
        state = DriveState(last_success_at=datetime(2026, 12, 24, 16, 32))
        await tracker._backups.copies._report(backup_events.FULL, state)

    run(scenario())

    [payload] = stored_reports(tracker)
    assert payload["text"].startswith("⚠️ Копия в Google Drive не ушла: в Google Drive нет места. Последняя удачная — вчера")
    assert payload["en"]["text"].startswith(
        "⚠️ The backup did not go to Google Drive: there is no space in Google Drive. The last one that went: yesterday at "
    )
    assert not RUSSIAN.search(payload["en"]["text"])


def test_every_reason_of_a_drive_copy_has_its_english():
    with using(Language.EN):
        texts = [backup_events.drive_text(key, None) for key in backup_events.DRIVE_REASONS]
        texts.append(backup_events.local_text(backup_events.reason_of(ValueError()), "today at 10:00"))
        texts.append(backup_events.local_text(backup_events.reason_of(ValueError()), None, folder_read=False))
    assert russian_among(texts) == []


# --- the card, the trailers, the lists --------------------------------------------------------------------------------


def test_the_lines_of_a_card_that_only_the_bot_writes_are_english():
    parent = cards.ParentGame("The Witcher 3")
    card = cards.TitleCard(
        1, TitleKind.GAME, "Blood and Wine", "Blood and Wine", 2016, ["RPG"], TitleStatus.WANT, parent=parent,
        platforms=(cards.PlatformRow("pc", "PC", "31 May 2016", False),),
        russian=cards.RussianView("text — official", ()),
    )
    movie = cards.TitleCard(2, TitleKind.MOVIE, "Dune", "", None, [], TitleStatus.WANT)
    with using(Language.EN):
        assert cards.format_card(card) == (
            "🎮 Game · Want to play\nBlood and Wine\nExpansion of “The Witcher 3”\nYear: 2016\nGenres: RPG\n"
            "PC — 31 May 2016 (not marked)\nRussian: text — official"
        )
        assert cards.format_card(movie).endswith("In cinemas: not announced\nDigital release: not announced")
        films = tuple(cards.MovieLine(f"Film {n}", None, n > 0) for n in range(6))
        assert cards.franchise_movies_line(films[:1]) == "Films of the franchise: Film 0 — announced"
        assert cards.franchise_movies_line(films) == (
            "Films of the franchise (6), the latest: Film 1, Film 2, Film 3, Film 4, Film 5"
        )
        assert (cards.titles_word(1), cards.titles_word(5), cards.games_word(2)) == ("title", "titles", "2 games")
        words = [cards.status_word(TitleKind.MOVIE, status) for status in TitleStatus]
    assert russian_among(words) == []


def test_the_search_of_youtube_asks_in_the_language_of_now():
    assert videos.trailer_search("Silo", season=3).endswith("Silo+%D1%81%D0%B5%D0%B7%D0%BE%D0%BD+3+%D1%82%D1%80%D0%B5%D0%B9%D0%BB%D0%B5%D1%80")
    with using(Language.EN):
        assert videos.trailer_search("Silo", season=3).endswith("search_query=Silo+season+3+trailer")
        assert videos.trailer_search("Dune", 2021).endswith("search_query=Dune+2021+trailer")
        assert videos.reviews_search("Hades II").endswith("search_query=Hades+II+review")


@pytest.mark.parametrize("items, english", [
    ([], ""), (["A"], "A"), (["A", "B"], "A and B"), (["A", "B", "C"], "A, B and C"),
])
def test_an_english_list_ends_with_and(items, english):
    assert and_list(items) == english
