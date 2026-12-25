"""The adding of the games of the Steam wishlist: the look-up in IGDB by packs, the outcome of each game, the messages.

Steps 2–5 of a check (spec 4.2 of stage 6.6), after `wishlist` has stored the reading. Every game is settled in a write
session of its own, its title and its row together, and the messages are queued together with `told`; so a stop at any
point loses nothing and repeats nothing: the next check goes on from the rows. Every session first asks whether the
profile is still the one of the check, and another one ends it without writing."""

import asyncio
import logging
from collections.abc import Callable
from datetime import timedelta
from typing import TYPE_CHECKING
from uuid import uuid4

from sqlalchemy.orm import Session

from app.providers.igdb import IgdbError
from app.providers.steam import MAX_ITEMS
from app.tracker import wishlist_events, wishlist_store
from app.tracker.context import CoreContext
from app.tracker.errors import SourceNotConfigured
from app.tracker.event_words import DetectedEvent, both, payload_of
from app.tracker.models import Title, TitleKind
from app.tracker.queue import EventQueue
from app.tracker.sources.igdb_wishlist import SteamMatch
from app.tracker.wishlist_models import WishlistGameRecord, WishlistOutcome, WishlistProblem, WishlistRecord

if TYPE_CHECKING:
    from app.tracker.polling import Pollers
    from app.tracker.titles import Titles

SPREAD = timedelta(minutes=1)  # the first poll of each next game of a run comes so much earlier


class ProfileChanged(Exception):
    """The owner saved another profile, or none, while the check ran: it writes nothing more."""


class WishlistAdding:
    def __init__(self, ctx: CoreContext, pollers: "Pollers", titles: "Titles") -> None:
        self.ctx = ctx
        self.pollers = pollers
        self.titles = titles

    async def run(self, profile: str) -> None:
        """Look up the games of the wishlist that wait for it, add them, tell the owner and end the check."""
        try:
            try:
                problem = await self._add(profile)
            except ProfileChanged:
                raise
            except Exception:  # a bug: the games settled so far stay, the rest are tried again as after a failure
                logging.exception("steam wishlist: the adding broke")
                problem = WishlistProblem.IGDB
            await asyncio.to_thread(self._end, profile, problem)
        except ProfileChanged:
            logging.info("steam wishlist: the profile was changed during the check")

    # --- the games ---

    async def _add(self, profile: str) -> WishlistProblem | None:
        """Settle every waiting game; what stopped it, or None."""
        waiting = await asyncio.to_thread(self._waiting, profile)
        if not waiting:
            return None
        try:
            source = self.pollers.of(TitleKind.GAME).source
        except KeyError:  # the core has no source of games
            return WishlistProblem.NO_KEYS
        added = 0
        for start in range(0, len(waiting), MAX_ITEMS):
            pack = waiting[start:start + MAX_ITEMS]
            try:
                found = await source.snapshots_by_steam(pack)
            except SourceNotConfigured:
                return WishlistProblem.NO_KEYS
            except IgdbError as exc:
                logging.warning("steam wishlist: IGDB did not answer, %d games wait: %r", len(waiting) - start, exc)
                return WishlistProblem.IGDB
            for app_id in pack:
                outcome = await asyncio.to_thread(self._settle, profile, app_id, found[app_id], SPREAD * (added + 1))
                added += outcome is WishlistOutcome.ADDED
        logging.info("steam wishlist: %d games looked up, %d added", len(waiting), added)
        return None

    def _waiting(self, profile: str) -> list[str]:
        with self.ctx.session_factory() as session:
            _followed(session, profile)
            return wishlist_store.waiting(session, self.ctx.now())

    def _settle(self, profile: str, app_id: str, match: SteamMatch, earlier: timedelta) -> WishlistOutcome | None:
        """What becomes of one game, stored with its title. A game that cannot be stored is `missed`, so it is tried
        again in a week and does not stop the others. None: the owner added or deleted it meanwhile."""
        try:
            with self.ctx.write_session() as session:
                row = _open_row(session, profile, app_id)
                if row is not None:
                    self._store(session, row, match, earlier)
                    session.commit()
                return row and row.outcome
        except ProfileChanged:
            raise
        except Exception:
            logging.exception("steam wishlist: the game %s is not stored", app_id)
        with self.ctx.write_session() as session:
            row = _open_row(session, profile, app_id)
            if row is not None:
                self._store(session, row, SteamMatch(match.name), earlier)
                session.commit()
            return row and row.outcome

    def _store(self, session: Session, row: WishlistGameRecord, match: SteamMatch, earlier: timedelta) -> None:
        row.asked_at = self.ctx.now()
        row.name = match.name[:500] if match.name else row.name
        if not match.snapshots:
            row.outcome = WishlistOutcome.MISSED
            return
        poller = self.pollers.of(TitleKind.GAME)
        known = poller.known_ids(session, [snapshot.external_id for snapshot in match.snapshots])
        snapshot = next((s for s in match.snapshots if s.external_id in known), match.snapshots[0])
        result = self.titles.store(session, TitleKind.GAME, snapshot, earlier)
        row.igdb_id = snapshot.external_id
        row.outcome = WishlistOutcome.ADDED if result.created else WishlistOutcome.LISTED
        row.told = not result.created  # a game missed before and told so is news when it is found

    # --- the end of the check ---

    def _end(self, profile: str, problem: WishlistProblem | None) -> None:
        """The messages of what is not told yet and the moment of the next check, in one write session."""
        with self.ctx.write_session() as session:
            record = _followed(session, profile)
            if record.connected_at is not None:
                self._tell_new(session)
            elif not wishlist_store.left(session):  # else the message waits, so there is one for the whole wishlist
                self._tell_connected(session, record)
            wishlist_store.end_check(record, problem, self.ctx.now())
            session.commit()

    def _tell_connected(self, session: Session, record: WishlistRecord) -> None:
        rows = wishlist_store.settled(session)
        here = [row.outcome for row in rows if row.present]
        self._queue(session, wishlist_events.CONNECTED, lambda: wishlist_events.connected_text(
            sum(row.outcome is WishlistOutcome.ADDED for row in rows),  # one that left the wishlist since is in the list
            here.count(WishlistOutcome.LISTED),
            here.count(WishlistOutcome.DECLINED),
            [_name(row) for row in rows if row.present and row.outcome is WishlistOutcome.MISSED],
        ))
        record.connected_at = self.ctx.now()
        for row in rows:
            row.told = True

    def _tell_new(self, session: Session) -> None:
        rows = [row for row in wishlist_store.settled(session) if not row.told]
        added = [row for row in rows if row.outcome is WishlistOutcome.ADDED]
        igdb_ids = [row.igdb_id for row in added]
        titles = self.pollers.reader_of(TitleKind.GAME).known_ids(session, igdb_ids)
        for row in added:
            title = session.get(Title, titles.get(row.igdb_id, 0))
            if title is not None:  # else it is gone in a way that left no mark: nothing to tell
                self._queue(session, wishlist_events.ADDED, lambda: wishlist_events.added_text(title.name), title)
        if missed := [row for row in rows if row.present and row.outcome is WishlistOutcome.MISSED]:
            self._queue(session, wishlist_events.MISSED, lambda: wishlist_events.missed_text([_name(r) for r in missed]))
        for row in rows:
            row.told = True

    def _queue(self, session: Session, type: str, text: Callable[[], str], title: Title | None = None) -> None:
        """`text` writes the message in the language of now; both languages are stored. The key is always new: `told` and
        `connected_at`, written in this session, keep a fact from being told twice."""
        key = f"wishlist:{type}:{uuid4().hex}"
        [event] = both(lambda: [DetectedEvent(type, key, text(), {} if title is None else {"name": title.name})])
        EventQueue.enqueue(session, type, payload_of(event), key, None if title is None else title.id, self.ctx.now())


def _followed(session: Session, profile: str) -> WishlistRecord:
    """The state of the connection the check began with. The adding runs only after a stored reading, so a state never
    read is a new connection: the same profile, cleared and saved again meanwhile."""
    record = wishlist_store.followed(session, profile)
    if record is None or record.read_at is None:
        raise ProfileChanged
    return record


def _open_row(session: Session, profile: str, app_id: str) -> WishlistGameRecord | None:
    """The row of a game that still waits; None: the owner added or deleted the game since the check began."""
    _followed(session, profile)
    row = session.get(WishlistGameRecord, app_id)
    return row if row is not None and row.outcome in (None, WishlistOutcome.MISSED) else None


def _name(row: WishlistGameRecord) -> str:
    return wishlist_events.shown_name(row.name, row.appid)
