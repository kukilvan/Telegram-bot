"""The choice of the language in Settings (ticket 8.1.07, spec 2.4 and 5 of stage 8.1): the field, the save with and without
HTMX, the refusal, the choice kept over `.env` through a restart and a restore, the bot's new menu and its one silent
message, and the words that were kept as text in the language of an earlier day."""

import asyncio
import logging
import sqlite3
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import language
from app.bot.app_links import AppLinks
from app.bot.language_notice import LanguageNotice
from app.language import Language
from app.runtime import Health
from app.tracker import login_events
from app.tracker.core import SettingsChange, Tracker, shown_device
from app.tracker.db import create_session_factory
from app.tracker.models import SettingRecord
from app.tracker.platforms import shown_line
from app.web import create_web_app
from web_helpers import error_markup, notice_text, settings_section, without_icons

PASSWORD = "correct horse battery"
NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
HTMX = {"HX-Request": "true"}
LINKS = AppLinks("http://192.168.1.124:8080")


class Sender:
    async def send(self, message, actions=()):
        pass


def make_tracker(url="sqlite://"):
    return Tracker(create_session_factory(url), clock=lambda: NOW, sender=Sender(), sources={})


@pytest.fixture
def changes():
    return []


@pytest.fixture
def tracker():
    return make_tracker()


@pytest.fixture
def client(tracker, changes, tmp_path):
    health = Health()
    health.bot_running = health.scheduler_running = True
    app = create_web_app(
        health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker,
        on_language_change=lambda: changes.append(language.current()),
    )
    browser = TestClient(app, follow_redirects=False)
    assert browser.post("/login", data={"password": PASSWORD}).status_code == 303
    return browser


def stored(tracker):
    with tracker.session_factory() as session:
        record = session.get(SettingRecord, language.SETTING)
        return None if record is None else record.value


def save(client, value, headers=HTMX):
    return client.post("/settings/save/language", data={"language": value}, headers=headers)


# --- the field -------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("chosen, label, hint", [
    (Language.RU, "Язык · Language", "Кнопки и сообщения сменятся сразу, названия и описания тайтлов — сами, за несколько минут"),
    (Language.EN, "Language · Язык", "Buttons and messages change at once, names and descriptions of titles follow by themselves within minutes"),
])
def test_the_field_stands_first_in_its_section_and_names_each_language_in_its_own(client, chosen, label, hint):
    language.choose(chosen)

    section = settings_section(client.get("/settings?open=app").text, "app")

    assert section.index('name="language"') < section.index('class="sign-in-line"')
    assert label in section and hint in section
    selected = f'<option value="{chosen.value}" selected>'
    assert selected in section
    assert ">Русский</option>" in section and ">English</option>" in section


# --- the save --------------------------------------------------------------------------------------------------------


def test_a_change_with_htmx_sends_the_whole_page_anew_in_the_new_language(client, tracker, changes):
    answer = save(client, "en")

    assert answer.status_code == 200 and answer.headers["HX-Redirect"] == "/settings?open=app"
    assert stored(tracker) == "en" and language.current() is Language.EN and changes == [Language.EN]
    page = client.get(answer.headers["HX-Redirect"]).text
    assert '<html lang="en">' in page and notice_text(without_icons(page)) == "Saved"


def test_a_change_without_scripts_is_the_redirect_of_today(client, tracker, changes):
    answer = save(client, "en", headers=None)

    assert answer.status_code == 303 and answer.headers["location"] == "/settings?open=app"
    assert changes == [Language.EN]
    assert notice_text(without_icons(client.get(answer.headers["location"]).text)) == "Saved"


def test_the_language_that_is_on_already_tells_the_bot_nothing(client, tracker, changes):
    answer = save(client, "ru")

    assert answer.headers["HX-Redirect"] == "/settings?open=app" and stored(tracker) == "ru" and changes == []


def test_back_and_forth_tells_the_bot_each_time(client, changes):
    for value in ("en", "en", "ru"):
        save(client, value)

    assert changes == [Language.EN, Language.RU]


@pytest.mark.parametrize("chosen, said", [
    (Language.RU, "Язык: выберите язык из списка"), (Language.EN, "Language: choose a language from the list"),
])
@pytest.mark.parametrize("value", ["", "de", "RU"])
def test_a_value_not_in_the_list_is_refused_and_stores_nothing(client, tracker, changes, chosen, said, value):
    language.choose(chosen)

    with_htmx, without = save(client, value), save(client, value, headers=None)

    assert with_htmx.status_code == 200 and error_markup(said) in without_icons(with_htmx.text)
    assert without.status_code == 400 and error_markup(said) in without_icons(without.text)
    assert stored(tracker) is None and language.current() is chosen and changes == []


# --- kept over `.env`, through a restart and a restore -----------------------------------------------------------------


def test_the_choice_beats_env_after_a_restart_and_a_restore(tmp_path):
    database = tmp_path / "tracker.db"
    tracker = make_tracker(f"sqlite:///{database.as_posix()}")
    asyncio.run(tracker.save_settings(SettingsChange(language="en")))
    copy = tmp_path / "restored.db"
    with sqlite3.connect(database) as source, sqlite3.connect(copy) as target:
        source.backup(target)  # the base as a copy holds it and a restore puts it in place

    for base in (database, copy):
        language.choose(Language.RU)  # a new process
        assert language.start(base, "ru") is Language.EN, base


# --- the bot -----------------------------------------------------------------------------------------------------------


class FakeBot:
    def __init__(self, fail=()):
        self.calls = []
        self.fail = fail

    async def set_my_commands(self, commands):
        self.calls.append(("commands", [c.description for c in commands]))
        if "commands" in self.fail:
            raise ConnectionError("no network")

    async def send_message(self, chat_id, text, reply_markup=None, disable_notification=None):
        rows = [[b.text for b in row] for row in reply_markup.keyboard]
        self.calls.append(("message", chat_id, text, rows, disable_notification))
        if "message" in self.fail:
            raise ConnectionError("no network")


def told(notice):
    async def run():
        notice.changed()
        await asyncio.gather(*notice._telling)

    asyncio.run(run())


@pytest.mark.parametrize("chosen, links, text, rows, command", [
    (Language.EN, None, "I write in English now. The menu under the chat has changed too.",
     [["📚 My titles"], ["📋 Summary now"], ["🧪 Test event"]], "Summary now"),
    (Language.EN, LINKS, "I write in English now. The menu under the chat has changed too.", [["📋 Summary now"]],
     "Summary now"),
    (Language.RU, LINKS, "Теперь я пишу по-русски. Меню под чатом тоже сменилось.", [["📋 Сводка сейчас"]],
     "Сводка сейчас"),
])
def test_the_bot_sets_its_menu_anew_and_sends_one_silent_message(chosen, links, text, rows, command):
    language.choose(chosen)
    bot = FakeBot()

    told(LanguageNotice(bot, 42, links))

    assert bot.calls == [("commands", [command]), ("message", 42, text, rows, True)]


@pytest.mark.parametrize("fail", [("commands",), ("message",), ("commands", "message")])
def test_telegram_silent_is_a_line_in_the_log_and_nothing_more(caplog, fail):
    bot = FakeBot(fail)

    with caplog.at_level(logging.WARNING):
        told(LanguageNotice(bot, 42))

    assert [call[0] for call in bot.calls] == ["commands", "message"]  # each tried once
    assert len([r for r in caplog.records if r.getMessage().startswith("language:")]) == len(fail)


def test_a_slow_answer_to_a_change_does_not_outlive_the_next_one():
    class SlowBot(FakeBot):
        """The first request is answered after the second one would be."""

        asked = 0

        async def set_my_commands(self, commands):
            self.asked += 1
            await asyncio.sleep(0.05 if self.asked == 1 else 0)
            await super().set_my_commands(commands)

    async def run(bot):
        notice = LanguageNotice(bot, 42, LINKS)
        for chosen in (Language.EN, Language.RU):
            language.choose(chosen)
            notice.changed()
            await asyncio.sleep(0.01)  # the first request is on its way
        await asyncio.gather(*notice._telling)

    bot = SlowBot()
    asyncio.run(run(bot))

    assert [call[1] for call in bot.calls if call[0] == "commands"][-1] == ["Сводка сейчас"]
    assert bot.calls[-1][2:4] == ("Теперь я пишу по-русски. Меню под чатом тоже сменилось.", [["📋 Сводка сейчас"]])


def test_a_change_overtaken_before_its_turn_is_not_told():
    async def run(bot):
        notice = LanguageNotice(bot, 42, LINKS)
        for chosen in (Language.EN, Language.RU):
            language.choose(chosen)
            notice.changed()
        await asyncio.gather(*notice._telling)

    bot = FakeBot()
    asyncio.run(run(bot))

    assert [call[0] for call in bot.calls] == ["commands", "message"] and bot.calls[0][1] == ["Сводка сейчас"]


def test_without_a_bot_the_change_is_only_a_line_in_the_log(caplog):
    with caplog.at_level(logging.WARNING):
        LanguageNotice(None, 42).changed()

    assert "no bot" in caplog.text


# --- words kept as text ------------------------------------------------------------------------------------------------


def test_the_words_of_a_device_and_of_platforms_read_in_the_language_of_now():
    for chosen, device, line in (
        (Language.EN, "iPhone, Yandex Browser", "PC, PS5, Meta Quest"),
        (Language.RU, "iPhone, Яндекс Браузер", "ПК, PS5, Meta Quest"),
    ):
        language.choose(chosen)
        for kept in ("iPhone, Яндекс Браузер", "iPhone, Yandex Browser"):
            assert shown_device(kept) == device
        for kept in ("ПК, PS5, Meta Quest", "PC, PS5, Meta Quest"):
            assert shown_line(kept) == line
    assert shown_line(None) is None
    language.choose(Language.EN)
    assert shown_device("неизвестное устройство") == "unknown device"


def test_a_login_report_that_waits_names_the_device_in_the_language_of_its_send():
    moment = datetime(2026, 12, 25, 14, 5)
    payload = login_events.payload_of("iPhone, Яндекс Браузер", None, moment)
    language.choose(Language.EN)

    text = login_events.queued_text(login_events.WEB_LOGIN, payload, moment, moment)

    assert "iPhone, Yandex Browser" in text and "Яндекс" not in text
