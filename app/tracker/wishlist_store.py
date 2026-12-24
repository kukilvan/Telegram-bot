"""The rows of the Steam wishlist in a session of the caller: the profile with its last reading, and the games seen in it.

No commit here: the caller opened the session and ends it. Every write of a check goes through `followed`, which gives the
state only while the profile is still the one the check began with (spec 4.3 of stage 6.6)."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import NamedTuple

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.tracker.sources.steam_wishlist import Wish
from app.tracker.wishlist_models import WishlistGameRecord, WishlistOutcome, WishlistProblem, WishlistRecord

ONLY = 1  # the number of the one row of `steam_wishlist`


class Reading(NamedTuple):
    """What a reading changed, for the log."""

    count: int  # the games of the wishlist
    new: int  # those never seen before
    gone: int  # those that left it since the last reading


def state(session: Session) -> WishlistRecord | None:
    """The profile followed and its last reading; None: no profile."""
    return session.get(WishlistRecord, ONLY)


def followed(session: Session, profile: str) -> WishlistRecord | None:
    """The state while `profile` is the one followed; None: another one is, or none."""
    record = state(session)
    return record if record is not None and record.profile == profile else None


def follow(session: Session, profile: str, now: datetime) -> bool:
    """Follow `profile` from now on, its check due at once. False: it is followed already, nothing changed."""
    if followed(session, profile) is not None:
        return False
    unfollow(session)
    session.add(WishlistRecord(id=ONLY, profile=profile, next_check_at=now))
    return True


def unfollow(session: Session) -> None:
    """No profile: its state goes and every game but those the owner deleted, which stay remembered (spec 4.5)."""
    declined = WishlistGameRecord.outcome == WishlistOutcome.DECLINED
    session.execute(delete(WishlistGameRecord).where(or_(WishlistGameRecord.outcome.is_(None), ~declined)))
    session.execute(update(WishlistGameRecord).values(present=False))  # nobody's wishlist has them now
    session.execute(delete(WishlistRecord))
    session.expire_all()


def store_reading(
    session: Session, record: WishlistRecord, wishes: Sequence[Wish], now: datetime, again: timedelta
) -> Reading:
    """The wishlist as just read: each game gets a row or its row is marked present, the others are marked absent; the
    moment, the count and the next check, after `again`, are stored."""
    rows = {row.appid: row for row in session.scalars(select(WishlistGameRecord))}
    here = {row.appid for row in rows.values() if row.present}
    new = 0
    for wish in wishes:
        row = rows.get(wish.appid)
        if row is None:
            new += 1
            session.add(WishlistGameRecord(appid=wish.appid, wished_at=wish.wished_at or now, present=True, told=False))
            continue
        row.present = True
        row.wished_at = wish.wished_at or row.wished_at
    gone = here - {wish.appid for wish in wishes}
    for appid in gone:
        rows[appid].present = False
    record.count = len(wishes)
    record.read_at = now
    record.next_check_at = now + again
    record.problem = None
    return Reading(len(wishes), new, len(gone))


def store_problem(record: WishlistRecord, problem: WishlistProblem, now: datetime, again: timedelta) -> None:
    """The check ended with `problem`; the games and the last reading stay as they were."""
    record.problem = problem
    record.next_check_at = now + again
