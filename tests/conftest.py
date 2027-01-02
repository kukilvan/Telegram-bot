"""Shared test setup.

The tracker tests are about *what* is reported, not *when* it is delivered, and they run at arbitrary clock times.
So by default every window of the delivery rules is open there: no working days, no quiet hours. The tests of the
rules themselves (`test_tracker_delivery.py`) set their own rules and do not depend on the defaults. The country of the
stores is Israel there, whatever the zone: what a zone gives is `test_tracker_home_country.py`, which puts the real
`home_of` back.
"""

import sys
from datetime import time

import pytest
from fastapi.testclient import TestClient

from app import language
from app.tracker import delivery, home_country
from app.utils import secrets_mask


@pytest.fixture(autouse=True)
def secrets_not_remembered(monkeypatch):
    """The secrets are remembered once per run; a test that changes the environment starts with nothing remembered."""
    monkeypatch.setattr(secrets_mask, "_remembered", None)


@pytest.fixture(autouse=True)
def russian_put_back(monkeypatch):
    """The language is one value of the process: every test begins in Russian, whatever the one before it chose. Neither
    the `.env` nor the database of this PC has a say: an empty name in the environment is not filled from `.env`, and a
    test that starts the app (`app.main.run`) finds no database (from Windows the one of a running bot is not touched)."""
    monkeypatch.setenv("APP_LANGUAGE", "")
    if "app.main" in sys.modules:
        monkeypatch.setattr(sys.modules["app.main"], "database_file", lambda: None)
    language.choose(language.Language.RU)
    yield
    language.choose(language.Language.RU)


@pytest.fixture(autouse=True)
def delivery_windows_open(monkeypatch):
    monkeypatch.setattr(delivery, "DEFAULT_WORKDAYS", frozenset())
    monkeypatch.setattr(home_country, "home_of", lambda zone: home_country.Home("il", delivery.DEFAULT_WORKDAYS))
    monkeypatch.setattr(delivery, "DEFAULT_QUIET_FROM", time(0, 0))
    monkeypatch.setattr(delivery, "DEFAULT_QUIET_UNTIL", time(0, 0))


@pytest.fixture(autouse=True)
def web_tests_come_as_localhost(monkeypatch):
    """The web answers only under its own names (`app/web/hosts.py`), and the test client's default name `testserver` is
    not one of them: every test client comes as `localhost` unless the test names another address itself."""
    original = TestClient.__init__

    def init(self, app, base_url="http://localhost", *args, **kwargs):
        original(self, app, base_url, *args, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", init)


@pytest.fixture(autouse=True)
def login_reports_off(monkeypatch):
    """A login of a web test would send the login report (`app/web/login_report.py`) through the tracker's sender as a
    task that may or may not run before the test client's loop ends, and a test that counts messages would see it
    sometimes. So no report is made unless the test turns it on: `tests/test_web_login_report.py` overrides this fixture."""
    from app.web.login_report import LoginReporter

    async def nothing(self, *args, **kwargs):
        return None

    monkeypatch.setattr(LoginReporter, "_report", nothing)


@pytest.fixture(autouse=True)
def telegram_media_offline(monkeypatch):
    """The album of an inbox item (`answer_media_group`, `answer_photo` and their `Bot` calls) and «печатает…»
    (`send_chat_action`) would go to Telegram with the fake token of the bot tests. Here they go nowhere; a test that
    looks at them patches them again (`tests/test_bot_inbox_list.py`). So would the load of the picture of a post: here
    it gives an empty file, which the core does not keep."""
    from io import BytesIO

    from aiogram import Bot
    from aiogram.types import Message

    async def nowhere(self, *args, **kwargs):
        return None

    for owner, name in ((Message, "answer_media_group"), (Message, "answer_photo"), (Bot, "send_media_group"),
                        (Bot, "send_photo"), (Bot, "send_chat_action")):
        monkeypatch.setattr(owner, name, nowhere)

    async def empty_file(self, *args, **kwargs):
        return BytesIO()

    monkeypatch.setattr(Bot, "download", empty_file)
