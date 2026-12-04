"""Recording the login report: the event of a login or of a lock, with its facts, in the delivery queue.

The web hands over the facts (type, device in words, public address or None, the moment, the unique part of the key);
the payload keeps them and no text: the delivery words the report when it reads it for a send (`login_events.queued_text`).
Recording is all this does: sending at once is the caller's background task (`Tracker.deliver_pending` with `force` and
`only`), so a login never waits for Telegram. A report that fails to send stays queued and goes out at the next delivery
pass, whatever the rules (KI-73).
"""

from datetime import datetime

from app.tracker import login_events
from app.tracker.context import naive_utc
from app.tracker.login_events import WEB_LOGIN, WEB_LOGIN_LOCKED  # re-exported by the facade
from app.tracker.queue import EventQueue


__all__ = ["LoginReports", "WEB_LOGIN", "WEB_LOGIN_LOCKED"]


class LoginReports:
    def __init__(self, queue: EventQueue) -> None:
        self.queue = queue

    async def record(
        self, event_type: str, unique: str, device: str, address: str | None, moment: datetime
    ) -> int | None:
        """Queue the report of a fact. `moment` is aware. Returns the id of the event, or None when this fact (`unique`:
        the `sid` of a login, the end of a lock) was reported already. An `event_type` that is no report is a `ValueError`."""
        if event_type not in login_events.TYPES:
            raise ValueError(event_type)
        payload = login_events.payload_of(device, address, naive_utc(moment))
        return await self.queue.record_event(event_type, payload, login_events.dedup_key(event_type, unique))
