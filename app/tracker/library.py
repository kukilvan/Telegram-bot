"""The Steam library of the owner: the step of the wishlist's check that reads it, and its forgetting without a key.

The library has no check of its own (spec 4.2 of stage 6.7): `wishlist` calls `check` first and then goes on with the
wishlist, whatever became of the library. The step asks Steam and then writes in one session that first compares the
profile, so a check of a profile the owner has changed meanwhile writes nothing. A failure, a refused key and a hidden
library leave the games last read. A library whose games changed is stored together with what the purchase ends: the
session calls the press hook of the game poller (`Pollers.after_marks`), so a queued discount of a bought game goes with
it (spec 4.3). The key is the owner's (`STEAM_API_KEY`, ADR 0026); without it nothing is asked and a
library read before is forgotten. The log holds counts, never the profile or the key."""

import asyncio
import logging
from typing import TYPE_CHECKING

from app.providers.steam import SteamError, SteamKeyRefused
from app.tracker import wishlist_store
from app.tracker.context import CoreContext
from app.tracker.models import TitleKind
from app.tracker.wishlist_models import LibraryProblem, WishlistRecord

if TYPE_CHECKING:
    from app.tracker.polling import Pollers
    from app.tracker.sources.steam_library import SteamLibrarySource


class SteamLibrary:
    def __init__(self, ctx: CoreContext, source: "SteamLibrarySource | None", pollers: "Pollers") -> None:
        self.ctx = ctx
        self.source = source
        self.pollers = pollers

    @property
    def enabled(self) -> bool:
        """Whether there is a key to read the library with."""
        return self.source is not None and self.source.enabled

    def awaited(self, record: WishlistRecord) -> bool:
        """The library of the profile was neither read nor failed yet: the key has just appeared, or the profile."""
        return self.enabled and record.library_read_at is None and record.library_problem is None

    async def check(self, profile: str) -> None:
        """Read the library of `profile` and store it, or why it was not read. Never raises: the wishlist comes next."""
        try:
            if not self.enabled:
                await self.forget_without_key()
                return
            try:
                games = await self.source.library(profile)
            except SteamKeyRefused as exc:
                logging.warning("steam library: the key is refused: %r", exc)
                await asyncio.to_thread(self._store_problem, profile, LibraryProblem.KEY)
            except SteamError as exc:
                logging.warning("steam library: not read: %r", exc)
                await asyncio.to_thread(self._store_problem, profile, LibraryProblem.STEAM)
            else:
                await asyncio.to_thread(self._store, profile, games)
        except Exception:
            logging.exception("steam library: the check broke")
            await self._broke(profile)

    async def forget_without_key(self) -> None:
        """Without a key the library read before is forgotten: everything is as if it had never been read."""
        if not self.enabled:
            await asyncio.to_thread(self._forget)

    def _store(self, profile: str, games: frozenset[str] | None) -> None:
        if games is None:
            logging.info("steam library: Steam does not show it")
            self._store_problem(profile, LibraryProblem.HIDDEN)
            return
        with self.ctx.write_session() as session:
            record = wishlist_store.followed(session, profile)
            if record is None:
                return
            reading = wishlist_store.store_library(session, record, games, self.ctx.now())
            if reading.new or reading.gone:
                self.pollers.after_marks(session, TitleKind.GAME)
            session.commit()
        logging.info("steam library: %s games, %s new, %s gone", *reading)

    def _store_problem(self, profile: str, problem: LibraryProblem) -> None:
        with self.ctx.write_session() as session:
            record = wishlist_store.followed(session, profile)
            if record is not None:
                record.library_problem = problem
                session.commit()

    async def _broke(self, profile: str) -> None:
        try:
            await asyncio.to_thread(self._store_problem, profile, LibraryProblem.STEAM)
        except Exception:
            logging.exception("steam library: the failure is not stored")

    def _forget(self) -> None:
        with self.ctx.session_factory() as session:  # every beat without a key: nothing is written unless there is what
            if not wishlist_store.has_library(session):
                return
        with self.ctx.write_session() as session:
            wishlist_store.forget_library(session)
            session.commit()
        logging.info("steam library: forgotten, there is no key")
