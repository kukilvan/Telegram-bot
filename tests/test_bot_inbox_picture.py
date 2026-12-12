"""The picture of a post in the bot (spec 9.2c · 6, 8.1): which file of a message is taken (`picture_of`, without a bot), and
its load beside the answers through a real `Dispatcher` and the real core: kept, the first of an album, a failed, a slow
and a hanging load that change nothing in the answers, the masked line of the log, the stop."""

import asyncio
import logging
import time
from io import BytesIO

import pytest
from aiogram import Bot
from aiogram.types import Animation, Document, PhotoSize, Sticker, Video, VideoNote, Voice

from app.bot import inbox_handlers
from app.bot.inbox_message import MAX_FILE, picture_of
from app.tracker.core import InboxPicture
from app.utils.logging_config import MaskingFormatter
import test_bot_inbox
from test_bot_inbox import PAUSE, messages, pause, talk
from test_bot_inbox_message import message

# the fixtures of the conversation
clients, tracker = test_bot_inbox.clients, test_bot_inbox.tracker
short_pause, telegram = test_bot_inbox.short_pause, test_bot_inbox.telegram

JPEG = b"\xff\xd8\xff\xe0 "


def size(name, width, height, file_size=50_000):
    return PhotoSize(file_id=name, file_unique_id=name, width=width, height=height, file_size=file_size)


SIZES = [size("s", 90, 51), size("m", 320, 180), size("x", 800, 450), size("y", 1280, 720)]


def video(**fields):
    return Video(file_id="v", file_unique_id="v", width=1920, height=1080, duration=9, **fields)


# --- which file --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fields, file_id, picture",
    [
        ({"photo": SIZES}, "x", InboxPicture(800, 450)),
        ({"photo": [size("s", 51, 90), size("t", 450, 801)]}, "s", InboxPicture(51, 90)),
        ({"photo": [SIZES[0], SIZES[1], size("x", 800, 450, MAX_FILE + 1)]}, "m", InboxPicture(320, 180)),
        ({"photo": [size("x", 800, 450, MAX_FILE)]}, "x", InboxPicture(800, 450)),
        ({"photo": [size("x", 800, 450, None)]}, "x", InboxPicture(800, 450)),
        ({"photo": [size("z", 2560, 1440), SIZES[3]]}, "y", InboxPicture(1280, 720)),
        ({"video": video(cover=SIZES, thumbnail=size("t", 320, 180))}, "x", InboxPicture(800, 450, video=True)),
        ({"video": video(thumbnail=size("t", 320, 180))}, "t", InboxPicture(320, 180, video=True)),
        ({"video": video(cover=[], thumbnail=size("t", 320, 180))}, "t", InboxPicture(320, 180, video=True)),
        (
            {
                "animation": Animation(
                    file_id="a", file_unique_id="a", width=1, height=1, duration=1, thumbnail=size("t", 320, 180)
                ),
                "document": Document(file_id="a", file_unique_id="a", thumbnail=size("t", 320, 180)),
            },
            "t", InboxPicture(320, 180, video=True),
        ),
        (
            {"document": Document(file_id="d", file_unique_id="d", thumbnail=size("t", 320, 180))},
            "t", InboxPicture(320, 180),
        ),
    ],
    ids=["800", "the longer side", "a large file", "the limit", "no size said", "none fits", "a cover", "no cover",
         "an empty cover", "an animation", "a file"],
)
def test_the_file_of_a_picture(fields, file_id, picture):
    found = picture_of(message(**fields))

    assert (found.file_id, found.picture) == (file_id, picture)


@pytest.mark.parametrize(
    "fields",
    [
        {"text": "https://example.com"},
        {"video": video()},
        {"document": Document(file_id="d", file_unique_id="d")},
        {"sticker": Sticker(
            file_id="s", file_unique_id="s", type="regular", width=1, height=1, is_animated=False, is_video=False,
            thumbnail=size("t", 100, 100),
        )},
        {"voice": Voice(file_id="o", file_unique_id="o", duration=1)},
        {"video_note": VideoNote(file_id="n", file_unique_id="n", length=1, duration=1, thumbnail=size("t", 100, 100))},
    ],
    ids=["text", "a video without a frame", "a file without one", "sticker", "voice", "round"],
)
def test_a_message_without_a_picture(fields):
    assert picture_of(message(**fields)) is None


# --- the load ----------------------------------------------------------------------------------------


@pytest.fixture
def files(monkeypatch):
    """The files asked of Telegram; each is a JPEG that names itself."""
    asked = []

    async def download(self, file, *args, **kwargs):
        asked.append(file)
        return BytesIO(JPEG + file.encode())

    monkeypatch.setattr(Bot, "download", download)
    return asked


def kept(tracker, item=1):
    return asyncio.run(tracker.inbox_picture(item))


def test_the_picture_of_a_post_is_kept(tracker, telegram, files):
    talk(tracker, lambda chat: chat.say(caption="Новый трейлер Hades II", photo=SIZES))

    assert files == ["x"] and kept(tracker) == JPEG + b"x"
    assert asyncio.run(tracker.inbox_item(1)).picture == InboxPicture(800, 450)
    assert [text for _, text, _ in messages(telegram)] == ["Что это?"]


def test_a_text_loads_nothing(tracker, telegram, files):
    talk(tracker, lambda chat: chat.say("Дюна"))

    assert files == [] and kept(tracker) is None


def test_an_album_keeps_the_first_picture_also_after_its_answer(tracker, telegram, files):
    async def scenario(chat):
        await chat.say(caption="Альбом", photo=[size("a", 800, 450)], media_group_id="g")
        await pause(0.3)
        await chat.say(photo=[size("b", 800, 450)], media_group_id="g")
        await pause(3)  # «Что это?» is said: a message joined now starts no pause
        await chat.say(photo=[size("c", 800, 450)], media_group_id="g")

    talk(tracker, scenario)

    assert files == ["a", "b", "c"] and kept(tracker) == JPEG + b"a" and kept(tracker, 2) is None


def test_the_picture_of_a_message_joined_after_the_answer_is_kept(tracker, telegram, files):
    async def scenario(chat):
        await chat.say(caption="Альбом", video=video(), media_group_id="g")  # a video without a frame
        await pause(3)
        await chat.say(photo=[size("b", 800, 450)], media_group_id="g")

    talk(tracker, scenario)

    assert kept(tracker) == JPEG + b"b"


def test_a_failed_load_is_one_masked_line_and_the_post_is_answered_as_ever(tracker, telegram, monkeypatch, caplog):
    token = "123456789:AAExampleExampleExampleExampleExample"
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)

    async def download(self, file, *args, **kwargs):
        raise ConnectionError(f"404, url='https://api.telegram.org/file/bot{token}/photos/1.jpg'")

    monkeypatch.setattr(Bot, "download", download)
    with caplog.at_level(logging.WARNING):
        talk(tracker, lambda chat: chat.say(caption="Пост", photo=SIZES))

    [record] = [record for record in caplog.records if "no picture for inbox item 1" in record.getMessage()]
    line = MaskingFormatter("%(message)s").format(record)
    assert "ConnectionError" in line and token not in line and "AAExample" not in line
    assert [text for _, text, _ in messages(telegram)] == ["Что это?"] and kept(tracker) is None


def test_a_load_that_hangs_holds_no_answer_and_is_given_up(tracker, telegram, monkeypatch, caplog):
    seen = {}

    async def download(self, file, *args, **kwargs):
        await asyncio.sleep(60)

    async def scenario(chat):
        before = time.perf_counter()
        await chat.say(caption="Пост", photo=SIZES)
        seen["taken in"] = time.perf_counter() - before
        await pause(2)
        seen["said"] = [text for _, text, _ in messages(telegram)]
        seen["log"] = caplog.text
        await pause(3)

    monkeypatch.setattr(Bot, "download", download)
    monkeypatch.setattr(inbox_handlers, "PICTURE_SECONDS", PAUSE * 4)
    with caplog.at_level(logging.WARNING):
        talk(tracker, scenario)

    assert seen["taken in"] < 5 and seen["said"] == ["Что это?"] and "no picture" not in seen["log"]
    assert "no picture for inbox item 1: TimeoutError()" in caplog.text


def test_the_stop_cancels_a_load(tracker, telegram, monkeypatch, caplog):
    ended = []

    async def download(self, file, *args, **kwargs):
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            ended.append(file)
            raise

    monkeypatch.setattr(Bot, "download", download)
    with caplog.at_level(logging.WARNING):
        talk(tracker, lambda chat: chat.say(caption="Пост", photo=SIZES))  # its loop ends with the load in the middle

    assert ended == ["x"] and "no picture" not in caplog.text and kept(tracker) is None
