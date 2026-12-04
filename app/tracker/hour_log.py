"""The hourly line of the log: what the polling passes and the deliveries did since the previous line.

A polling pass writes it at its end (spec 1.2 of part 9.2a): the first pass after the start at once, then the first
pass at least an hour after the previous line. The counts live in memory: what came after the last line is not written
at a stop.
"""

import logging
from datetime import datetime, timedelta, timezone

from app.tracker.results import DeliveryReport, PollReport

LINE_EVERY = timedelta(hours=1)


class HourLog:
    def __init__(self, started: datetime) -> None:
        """`started` is the moment the count begins, naive UTC like every moment here."""
        self._written: datetime | None = None  # when the previous line was written; None — none yet, the first is due
        self._count_from(started)

    def add_pass(self, report: PollReport) -> None:
        """A polling pass that ended."""
        self._passes += 1
        self._polls.polled += report.polled
        self._polls.failed += report.failed
        self._polls.events += report.events
        self._polls.notices += report.notices

    def add_delivery(self, report: DeliveryReport) -> None:
        """A delivery pass of any sender: the job, «Сводка сейчас», a send at once of the web."""
        self._deliveries.delivered += report.delivered
        self._deliveries.failed += report.failed

    def write_if_due(self, now: datetime) -> None:
        """Write the line when it is due and start the counts again. A clock moved back only makes the line wait."""
        if self._written is not None and now - self._written < LINE_EVERY:
            return
        since = self._since.replace(tzinfo=timezone.utc).astimezone()  # the zone of the process, as the log's own times
        logging.info(
            "polling since %s: %d passes, %d titles checked, %d failed, %d events, %d failure notices; "
            "delivery: %d sent, %d failed",
            since.strftime("%H:%M"), self._passes, self._polls.polled, self._polls.failed, self._polls.events,
            self._polls.notices, self._deliveries.delivered, self._deliveries.failed,
        )
        self._written = now
        self._count_from(now)

    def _count_from(self, moment: datetime) -> None:
        self._since = moment
        self._passes = 0
        self._polls = PollReport()
        self._deliveries = DeliveryReport()
