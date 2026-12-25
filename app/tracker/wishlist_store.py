"""The rows of the Steam wishlist and library in a session of the caller: the profile with its last readings, and the games of both.

No commit here: the caller opened the session and ends it. Every write of a check goes through `followed`, which gives the
state only while the profile is still the one the check began with (spec 4.3 of stage 6.6). `mark` is how the rest of the
core says that the owner added or deleted a game (4.5)."""

from collections.abc import Collection, Sequence
from datetime import datetime, timedelta
from typing import NamedTuple

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app.tracker.game_rows import WishMarks
from app.tracker.sources.steam_wishlist import Wish
from app.tracker.wishlist_models import (
    LibraryGameRecord, LibraryProblem, WishlistGameRecord, WishlistOutcome, WishlistProblem, WishlistRecord,
)

CHECK_EVERY = timedelta(hours=6)
RETRY_AFTER = timedelta(minutes=30)  # after a failure, as the price check
ASK_AGAIN = timedelta(days=7)  # a game IGDB does not know is looked up once a week

_LIBRARY_FAILED = (LibraryProblem.STEAM, LibraryProblem.KEY)  # worth another try soon; a hidden library is not

ONLY = 1  # the number of the one row of `steam_wishlist`


class Reading(NamedTuple):
    """What a reading changed, for the log."""

    count: int  # the games of the wishlist, or of the library
    new: int  # those never seen before (in the library: not in its last reading)
    gone: int  # those that left it since the last reading


def state(session: Session) -> WishlistRecord | None:
    """The profile followed and its last reading; None: no profile."""
    return session.get(WishlistRecord, ONLY)


def marks(session: Session) -> WishMarks | None:
    """The games of the wishlist by both numbers, for the card and the Список; None until a wishlist was read once for the
    profile followed (spec 4.4): they then look as without a profile. A hidden wishlist or a failure after a reading
    leaves the rows, so the marks stay."""
    record = state(session)
    if record is None or record.read_at is None:
        return None
    query = select(WishlistGameRecord.appid, WishlistGameRecord.igdb_id).where(WishlistGameRecord.present.is_(True))
    rows = session.execute(query).all()
    return WishMarks(frozenset(row.appid for row in rows), frozenset(row.igdb_id for row in rows if row.igdb_id))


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
    """No profile: its state goes and every game but those the owner deleted, which stay remembered (spec 4.5).
    The library goes with it (spec 4.2 of stage 6.7)."""
    declined = WishlistGameRecord.outcome == WishlistOutcome.DECLINED
    session.execute(delete(WishlistGameRecord).where(or_(WishlistGameRecord.outcome.is_(None), ~declined)))
    session.execute(update(WishlistGameRecord).values(present=False, told=True))  # nobody's wishlist has them now
    session.execute(delete(LibraryGameRecord))
    session.execute(delete(WishlistRecord))
    session.expire_all()


def store_reading(session: Session, record: WishlistRecord, wishes: Sequence[Wish], now: datetime) -> Reading:
    """The wishlist as just read: each game gets a row or its row is marked present, the others are marked absent; the
    moment and the count are stored. The check stays due until its end (`end_check`): one cut by a stop of the app goes
    on at the first beat after the start."""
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
    record.next_check_at = now
    record.problem = None
    return Reading(len(wishes), new, len(gone))


def end_check(record: WishlistRecord, problem: WishlistProblem | None, now: datetime) -> None:
    """The check ended, with `problem` or as it should: the next one is in 6 hours, in 30 minutes after a failure of Steam
    or IGDB, or when the library, read first, failed or its key was refused. The games and the last reading stay as they
    were."""
    failed = problem in (WishlistProblem.STEAM, WishlistProblem.IGDB) or record.library_problem in _LIBRARY_FAILED
    record.problem = problem
    record.next_check_at = now + (RETRY_AFTER if failed else CHECK_EVERY)


def waiting(session: Session, now: datetime) -> list[str]:
    """The Steam numbers to look up: in the wishlist and new, or not found when last asked a week ago or more. The oldest
    wish first, so the newest one is on top of «Сначала новые»."""
    row = WishlistGameRecord
    not_found = and_(row.outcome == WishlistOutcome.MISSED, or_(row.asked_at.is_(None), row.asked_at <= now - ASK_AGAIN))
    query = select(row.appid).where(row.present.is_(True), or_(row.outcome.is_(None), not_found))
    return list(session.scalars(query.order_by(row.wished_at, row.appid)))


def left(session: Session) -> int:
    """The games of the wishlist nothing has become of yet."""
    query = select(func.count()).select_from(WishlistGameRecord)
    return session.scalar(query.where(WishlistGameRecord.present.is_(True), WishlistGameRecord.outcome.is_(None))) or 0


def settled(session: Session) -> list[WishlistGameRecord]:
    """The rows with an outcome, the oldest wish first."""
    query = select(WishlistGameRecord).where(WishlistGameRecord.outcome.is_not(None))
    return list(session.scalars(query.order_by(WishlistGameRecord.wished_at, WishlistGameRecord.appid)))


def mark(session: Session, outcome: WishlistOutcome, igdb_id: str | None, steam_id: str | None) -> None:
    """The owner added (`listed`) or deleted (`declined`) the game of these numbers: its rows say so, whether it is in
    the wishlist now or has left it. No row, nothing to remember."""
    ours = [WishlistGameRecord.igdb_id == igdb_id] if igdb_id else []
    ours += [WishlistGameRecord.appid == steam_id] if steam_id else []
    if ours:
        values = {"outcome": outcome, "told": True} | ({"igdb_id": igdb_id} if igdb_id else {})
        session.execute(update(WishlistGameRecord).where(or_(*ours)).values(**values))


# --- the library ---


def library_games(session: Session) -> frozenset[str]:
    """The games of the library as last read, by their Steam numbers; empty: none is read (`game_rows.bought`)."""
    return frozenset(session.scalars(select(LibraryGameRecord.appid)))


def store_library(session: Session, record: WishlistRecord, games: Collection[str], now: datetime) -> Reading:
    """The library as just read, by the Steam numbers: replaced whole when it differs from the stored one. The check goes
    on with the wishlist, so it stays due until its end: one cut by a stop of the app begins anew after the start."""
    before = library_games(session)
    after = set(games)
    if after != before:
        session.execute(delete(LibraryGameRecord))
        if after:
            session.execute(insert(LibraryGameRecord), [{"appid": appid} for appid in sorted(after)])
    record.library_count = len(after)
    record.library_read_at = now
    record.library_problem = None
    record.next_check_at = min(record.next_check_at, now)
    return Reading(len(after), len(after - before), len(before - after))


def has_library(session: Session) -> bool:
    """Whether anything of a library is stored: a reading or a problem."""
    record = state(session)
    return record is not None and (record.library_read_at is not None or record.library_problem is not None)


def forget_library(session: Session) -> None:
    """The library was never read: its games go, the wishlist stays."""
    session.execute(delete(LibraryGameRecord))
    session.execute(update(WishlistRecord).values(library_count=None, library_read_at=None, library_problem=None))
