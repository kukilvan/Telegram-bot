"""The quieter log and the hourly line (spec 1 of part 9.2a): the level of APScheduler, `HourLog`, what polling and
delivery add to it."""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.hour_log import HourLog
from app.tracker.results import DeliveryReport, PollReport
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.utils.logging_config import setup_logging

START = datetime(2026, 12, 4, 13, 33, tzinfo=timezone.utc)
FIRST = START + timedelta(minutes=1)


def since(moment: datetime) -> str:
    return moment.astimezone().strftime("%H:%M")  # the zone of the process, as the times of the log


def lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith("polling since")]


@pytest.fixture(autouse=True)
def info_log(caplog):
    caplog.set_level(logging.INFO)


# --- the level of APScheduler ---


def test_setup_logging_leaves_only_warnings_and_errors_of_apscheduler(tmp_path):
    root = logging.getLogger()
    scheduler = logging.getLogger("apscheduler")
    handlers, root_level, level = list(root.handlers), root.level, scheduler.level
    try:
        with patch("app.utils.logging_config.LOG_DIR", tmp_path):
            setup_logging(level="INFO")
        assert scheduler.level == logging.WARNING
        job = logging.getLogger("apscheduler.executors.default")
        assert not job.isEnabledFor(logging.INFO)  # «Running job …», «… executed successfully»
        assert job.isEnabledFor(logging.WARNING)  # «Run time of job … was missed», a job that raised
        assert logging.getLogger("httpx").isEnabledFor(logging.INFO)  # the other loggers stay as they are
    finally:
        scheduler.setLevel(level)
        root.setLevel(root_level)
        for handler in root.handlers[:]:
            if handler not in handlers:
                handler.close()
                root.removeHandler(handler)


# --- the line itself ---


def moment(**after) -> datetime:
    return FIRST.replace(tzinfo=None) + timedelta(**after)


def test_the_first_line_is_due_at_once_then_one_an_hour_with_the_sums_since_it(caplog):
    log = HourLog(START.replace(tzinfo=None))
    log.add_delivery(DeliveryReport(delivered=1))
    log.add_pass(PollReport(polled=12, failed=0, events=1, notices=0))
    log.write_if_due(moment())

    assert lines(caplog) == [
        f"polling since {since(START)}: 1 passes, 12 titles checked, 0 failed, 1 events, 0 failure notices; "
        "delivery: 1 sent, 0 failed"
    ]
    assert [(r.levelno, r.name) for r in caplog.records] == [(logging.INFO, "root")]
    caplog.clear()

    log.add_pass(PollReport(polled=2, failed=1, events=3, notices=1))
    log.add_delivery(DeliveryReport(delivered=2, failed=1))
    log.write_if_due(moment(minutes=30))
    log.add_pass(PollReport(polled=1, failed=2))
    log.add_delivery(DeliveryReport(failed=4))
    log.write_if_due(moment(minutes=59, seconds=59))
    assert lines(caplog) == []

    log.add_pass(PollReport(polled=1))
    log.write_if_due(moment(hours=1))
    assert lines(caplog) == [
        f"polling since {since(FIRST)}: 3 passes, 4 titles checked, 3 failed, 3 events, 1 failure notices; "
        "delivery: 2 sent, 5 failed"
    ]
    caplog.clear()

    log.add_pass(PollReport())
    log.write_if_due(moment(hours=2))
    assert lines(caplog) == [
        f"polling since {since(FIRST + timedelta(hours=1))}: 1 passes, 0 titles checked, 0 failed, 0 events, "
        "0 failure notices; delivery: 0 sent, 0 failed"
    ]


def test_a_clock_moved_back_an_hour_makes_the_line_wait_and_loses_nothing(caplog):
    log = HourLog(START.replace(tzinfo=None))
    log.add_pass(PollReport(polled=1))
    log.write_if_due(moment())
    caplog.clear()

    for after in (timedelta(hours=-1), timedelta(0), timedelta(minutes=59)):
        log.add_pass(PollReport(polled=1))
        log.write_if_due(moment() + after)
    assert lines(caplog) == []

    log.add_pass(PollReport(polled=1))
    log.write_if_due(moment(hours=1))
    assert lines(caplog) == [
        f"polling since {since(FIRST)}: 4 passes, 4 titles checked, 0 failed, 0 events, 0 failure notices; "
        "delivery: 0 sent, 0 failed"
    ]


# --- what polling and delivery add ---


class Clock:
    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now


class Sender:
    def __init__(self):
        self.failing = False

    async def send(self, message, actions=()):
        if self.failing:
            raise ConnectionError("telegram is down")


class Movies:
    source_key = "tmdb_movie"

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        return MovieSnapshot(
            external_id=external_id, name="Дюна", original_name="Dune", year=2021, genres=[],
            theatrical_date=date(2021, 9, 15),
        )


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def sender():
    return Sender()


@pytest.fixture
def tracker(clock, sender):
    return Tracker(create_session_factory("sqlite://"), clock=clock, sender=sender, sources={"movie": Movies()})


def test_a_polling_pass_adds_its_report_and_writes_the_line(tracker, clock, caplog):
    async def scenario():
        await tracker.add_title("movie", "438631")
        clock.now = START + timedelta(days=30)  # the title is due
        return await tracker.poll_due()

    report = asyncio.run(scenario())

    assert report.polled == 1
    assert lines(caplog) == [
        f"polling since {since(START)}: 1 passes, 1 titles checked, 0 failed, {report.events} events, "
        "0 failure notices; delivery: 0 sent, 0 failed"
    ]


def test_every_delivery_pass_is_counted_a_failed_send_as_failed(tracker, sender, caplog):
    async def scenario():
        await tracker.record_event("test", {"text": "первое"}, dedup_key="1")
        sender.failing = True
        await tracker.deliver_pending(force=True)  # the job and the sends at once of the web
        sender.failing = False
        await tracker.summary_now()  # «Сводка сейчас»
        await tracker.poll_due()

    asyncio.run(scenario())

    assert lines(caplog) == [
        f"polling since {since(START)}: 1 passes, 0 titles checked, 0 failed, 0 events, 0 failure notices; "
        "delivery: 1 sent, 1 failed"
    ]


def test_a_pass_that_failed_as_a_whole_is_not_counted(tracker, caplog):
    async def scenario():
        with patch.object(tracker._polling, "_due_titles", side_effect=RuntimeError("no database")):
            with pytest.raises(RuntimeError):
                await tracker.poll_due()
        await tracker.poll_due()

    asyncio.run(scenario())

    assert [line.split(": ")[1].split(",")[0] for line in lines(caplog)] == ["1 passes"]
