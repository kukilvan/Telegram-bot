"""The pause of «Русский язык» while the app speaks English: the row `russian_pause` of the settings table and the withdrawal of the undelivered messages about Russian.

Spec 7 of stage 8.2. The row is `{"from": moment or null, "until": moment or null}`, naive UTC, ISO 8601: `from` — since
when the app speaks English (null while it speaks Russian), `until` — when the last pause longer than a day ended. A
check of a game stored before `until` only records what is there, so months of news do not come in one evening; `until`
stays after a short pause, so a game not looked at since a long one is still such a game. The row is no setting of the
owner's and is not in the export (`export_all`).

`follow` is the one writer, in a write session of the caller: in the save of Settings that changes the language
(`Translation.change`) and at the start, for a language changed by `.env` or by a restored base (`Tracker.follow_language`).
Called again in the same language it changes nothing. A spoiled row counts as none, with a line in the log.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import select

from app.language import Language
from app.tracker import russian_events
from app.tracker.models import DeliveryItem, DeliveryStatus, Event, SettingRecord
from app.tracker.queue import EventQueue

SETTING = "russian_pause"
LONG = timedelta(days=1)  # a pause longer than this makes the next check of each game the reference point


def follow(session, language: Language, now: datetime) -> None:
    """The pause is brought in line with `language` (`now`: naive UTC), and in English the undelivered messages about
    Russian are withdrawn, their dedup keys free again. The caller commits."""
    since, until = _read(session)
    if language is Language.RU:
        if since is None:
            return
        _write(session, None, now if now - since > LONG else until)
        return
    if since is None:
        _write(session, now, until)
    _withdraw(session)


def paused(session) -> bool:
    """The app speaks English by the row: nothing about Russian is queued or stored. Read in the write session that
    queues, so a save that committed meanwhile is seen."""
    return _read(session)[0] is not None


def ended(session) -> datetime | None:
    """When the last pause longer than a day ended; None — there was none."""
    return _read(session)[1]


def _read(session) -> tuple[datetime | None, datetime | None]:
    record = session.get(SettingRecord, SETTING)
    if record is None:
        return None, None
    try:
        since, until = (
            datetime.fromisoformat(moment) if moment is not None else None
            for moment in (record.value["from"], record.value["until"])
        )
    except (ValueError, TypeError, KeyError) as spoiled:
        logging.warning("the row %s is not valid, no pause is counted: %r", SETTING, spoiled)
        return None, None
    return since, until


def _write(session, since: datetime | None, until: datetime | None) -> None:
    value = {"from": since.isoformat() if since else None, "until": until.isoformat() if until else None}
    record = session.get(SettingRecord, SETTING)
    if record is None:
        session.add(SettingRecord(key=SETTING, value=value))
    else:
        record.value = value
    session.flush()


def _withdraw(session) -> None:
    query = (
        select(Event.title_id)
        .join(DeliveryItem, DeliveryItem.event_id == Event.id)
        .where(
            Event.title_id.is_not(None), Event.type.in_(russian_events.TYPES),
            DeliveryItem.status == DeliveryStatus.PENDING,
        )
        .distinct()
    )
    for title_id in list(session.scalars(query)):
        logging.info("title %s: the app speaks English, its undelivered Russian events go", title_id)
        EventQueue.withdraw(session, title_id, russian_events.TYPES)
