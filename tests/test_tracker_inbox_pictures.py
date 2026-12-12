"""The pictures of the posts of «Входящие» in the core (spec 9.2c · 6, 8.2): what is kept and what is not, the first one
wins, the sizes without the content, the picture that goes with its item and comes back with it."""

import asyncio
import logging
from datetime import timedelta

import pytest
from sqlalchemy import event, select

from app.tracker.core import InboxPicture, IncomingMessage
from app.tracker.inbox_pictures import MAX_BYTES
from app.tracker.models import InboxPictureRecord
from inbox_fakes import NOW, Clients, tracker_on

JPEG = b"\xff\xd8\xff\xe0 picture"
OTHER = b"\xff\xd8\xff\xe0 another"
SIZES = InboxPicture(800, 450)


def run(coro):
    return asyncio.run(coro)


class Clock:
    now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def tracker(clock):
    return tracker_on(Clients(), clock=clock)


def in_the_tab(tracker, text="Пост"):
    """An item in «Входящие»."""
    item = run(tracker.take_in(IncomingMessage(text=text, forwarded=True))).item_id
    run(tracker.end_inbox_item(item))
    return item


def stored(tracker):
    with tracker.session_factory() as session:
        return list(session.scalars(select(InboxPictureRecord.item_id)))


def test_a_picture_is_kept_with_its_sizes(tracker):
    item = in_the_tab(tracker)
    assert run(tracker.inbox_item(item)).picture is None and run(tracker.inbox_picture(item)) is None

    run(tracker.keep_inbox_picture(item, InboxPicture(320, 180, video=True), JPEG))

    assert run(tracker.inbox_item(item)).picture == InboxPicture(320, 180, video=True)
    assert [entry.picture for entry in run(tracker.inbox_items())] == [InboxPicture(320, 180, video=True)]
    assert run(tracker.inbox_picture(item)) == JPEG


def test_the_first_picture_of_an_item_stays(tracker):
    item = in_the_tab(tracker)

    run(tracker.keep_inbox_picture(item, SIZES, JPEG))
    run(tracker.keep_inbox_picture(item, InboxPicture(1, 1, video=True), OTHER))

    assert run(tracker.inbox_picture(item)) == JPEG and run(tracker.inbox_item(item)).picture == SIZES


def test_two_pictures_at_once_keep_one(tmp_path):
    tracker = tracker_on(Clients(), url=f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    item = in_the_tab(tracker)

    async def both():
        await asyncio.gather(*(tracker.keep_inbox_picture(item, SIZES, content) for content in (JPEG, OTHER)))

    run(both())

    assert stored(tracker) == [item] and run(tracker.inbox_picture(item)) in (JPEG, OTHER)


@pytest.mark.parametrize(
    "content", [b"", b"\x89PNG\r\n", b"<html>", JPEG + bytes(MAX_BYTES)], ids=["empty", "png", "html", "large"]
)
def test_what_is_no_jpeg_or_too_large_is_not_kept_and_the_log_says_so(tracker, caplog, content):
    item = in_the_tab(tracker)

    with caplog.at_level(logging.WARNING):
        run(tracker.keep_inbox_picture(item, SIZES, content))

    assert stored(tracker) == [] and f"the picture of inbox item {item} is not kept" in caplog.text


def test_a_jpeg_of_exactly_the_limit_is_kept(tracker):
    item = in_the_tab(tracker)

    run(tracker.keep_inbox_picture(item, SIZES, JPEG.ljust(MAX_BYTES, b"x")))

    assert stored(tracker) == [item]


def test_an_item_that_is_gone_gets_no_picture(tracker):
    run(tracker.keep_inbox_picture(77, SIZES, JPEG))

    assert stored(tracker) == [] and run(tracker.inbox_picture(77)) is None


def test_the_picture_of_a_removed_item_is_hidden_comes_back_with_it_and_goes_with_it(tracker, clock):
    item = in_the_tab(tracker)
    run(tracker.keep_inbox_picture(item, SIZES, JPEG))

    run(tracker.forget_inbox_item(item))
    assert run(tracker.inbox_picture(item)) is None

    assert run(tracker.restore_inbox_item(item)) and run(tracker.inbox_picture(item)) == JPEG

    run(tracker.forget_inbox_item(item))
    clock.now += timedelta(minutes=61)
    run(tracker.expire_inbox())
    assert stored(tracker) == []


def test_the_page_reads_no_content_and_asks_once_for_all_its_items(tracker):
    for number in range(4):
        run(tracker.keep_inbox_picture(in_the_tab(tracker, f"Пост {number}"), SIZES, JPEG))
    seen = []

    def note(connection, cursor, statement, *rest):
        seen.append(statement)

    engine = tracker.session_factory.kw["bind"]
    event.listen(engine, "before_cursor_execute", note)
    try:
        entries = run(tracker.inbox_items())
    finally:
        event.remove(engine, "before_cursor_execute", note)

    [asked] = [statement for statement in seen if "inbox_pictures" in statement]
    assert "content" not in asked and [entry.picture for entry in entries] == [SIZES] * 4
