"""The Steam wishlist of the owner: the profile saved from Settings, the check of the wishlist and its run in the background.

A check is a task this service holds, one at a time (spec 4 of stage 6.6): a save, the press «Проверить сейчас» and the
scheduler's job start it, or join the one that runs; nobody waits for it. A stop of the app cuts it at any point: every
step is one write session, and the next check goes on from the rows. Each write first compares the profile with the one the
check began with, so a check of a profile the owner has changed meanwhile writes nothing. Here are the profile, the run
and the reading; what becomes of the games read is `wishlist_adding`. Each check reads the Steam library first
(`library`, spec 4.2 of stage 6.7); a failure of one does not stop the other. The tracker only reads the wishlist
(ADR 0023). The log holds counts, never the profile."""

import asyncio
import logging
from datetime import datetime
from typing import TYPE_CHECKING

from app.language import Phrase
from app.providers.steam import SteamError
from app.tracker import wishlist_store
from app.tracker.context import CoreContext
from app.tracker.errors import SettingsField, SettingsRefused
from app.tracker.library import SteamLibrary
from app.tracker.settings_store import SettingsStore
from app.tracker.sources.steam_wishlist import Wish, profile_path
from app.tracker.wishlist_adding import WishlistAdding
from app.tracker.wishlist_models import WishlistProblem
from app.tracker.wishlist_rows import LibraryLine, WishlistBlock, library_line, wishlist_block

if TYPE_CHECKING:
    from app.tracker.sources.steam_wishlist import SteamWishlistSource

BAD_LINK = Phrase(
    "Профиль Steam: вставьте ссылку вида https://steamcommunity.com/id/… или https://steamcommunity.com/profiles/…",
    "Steam profile: paste a link like https://steamcommunity.com/id/… or https://steamcommunity.com/profiles/…",
)
NO_SUCH_PROFILE = Phrase("Профиль Steam не найден, проверьте ссылку", "Steam profile not found, check the link")
NOT_SAVED = Phrase(
    "Steam не ответил, профиль не сохранён. Попробуйте чуть позже",
    "Steam did not answer, the profile is not saved. Try a bit later",
)


class SteamWishlist:
    def __init__(
        self, ctx: CoreContext, settings: SettingsStore, source: "SteamWishlistSource | None", adding: WishlistAdding,
        library: SteamLibrary,
    ) -> None:
        self.ctx = ctx
        self.settings = settings
        self.adding = adding
        self.library = library
        self.source = source
        self._task: asyncio.Task[None] | None = None  # the check that runs, or the last one
        self._again = False  # the profile was saved while a check ran: one more check follows it

    # --- the profile ---

    async def save_profile(self, text: str) -> None:
        """The link typed in «Профиль Steam»; empty: the wishlist is no longer followed. The profile followed already
        starts nothing. `SettingsRefused`: nothing stored, the old profile stays."""
        if not text.strip():
            await asyncio.to_thread(self._unfollow)
            return
        path = profile_path(text)
        if path is None:
            raise _refused(str(BAD_LINK))
        current = await asyncio.to_thread(self._profile)
        if current is not None and path == f"profiles/{current}":  # its page was asked when it was saved
            return
        profile = await self._number(path)
        if await asyncio.to_thread(self._follow, profile):
            self._start(again=True)

    async def _number(self, path: str) -> str:
        if self.source is None:
            raise _refused(str(NOT_SAVED))
        try:
            profile = await self.source.profile(path)
        except SteamError as exc:
            logging.warning("steam wishlist: the profile is not saved: %r", exc)
            raise _refused(str(NOT_SAVED)) from exc
        if profile is None:
            raise _refused(str(NO_SUCH_PROFILE))
        return profile

    def _profile(self) -> str | None:
        with self.ctx.session_factory() as session:
            record = wishlist_store.state(session)
            return None if record is None else record.profile

    def _follow(self, profile: str) -> bool:
        with self.ctx.write_session() as session:
            changed = wishlist_store.follow(session, profile, self.ctx.now())
            session.commit()
            return changed

    def _unfollow(self) -> None:
        with self.ctx.write_session() as session:
            wishlist_store.unfollow(session)
            session.commit()

    # --- what Settings show ---

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def block(self) -> WishlistBlock:
        running = self.running  # before the read: a check that ends meanwhile is seen by the next question of the page
        return await asyncio.to_thread(self._block, running)

    def _block(self, running: bool) -> WishlistBlock:
        with self.ctx.session_factory() as session:
            record = wishlist_store.state(session)
            if record is None:
                return WishlistBlock()
            rules = self.settings.rules(session)
            now = rules.local(self.ctx.now())
            read_at = None if record.read_at is None else rules.local(record.read_at)
            library = LibraryLine()
            if self.library.enabled:
                library_at = None if record.library_read_at is None else rules.local(record.library_read_at)
                library = library_line(record.library_count, library_at, record.library_problem, now=now)
            return wishlist_block(
                record.profile, record.count, read_at, record.problem, now=now, library=library,
                running=running or self.library.awaited(record),  # its check begins within a minute
                connected=record.connected_at is not None, left=wishlist_store.left(session),
            )

    # --- the check ---

    async def check_now(self) -> None:
        """«Проверить сейчас»; without a profile nothing starts."""
        if await asyncio.to_thread(self._profile) is not None:
            self._start()

    async def check_due(self) -> None:
        """The scheduler's job, once a minute: a short look into the database, and a check when its time has come. Without
        a key a library read before is forgotten here."""
        if self.running:
            return
        await self.library.forget_without_key()
        if await asyncio.to_thread(self._is_due):
            self._start()

    def _is_due(self) -> bool:
        with self.ctx.session_factory() as session:
            record = wishlist_store.state(session)
            return record is not None and (record.next_check_at <= self.ctx.now() or self.library.awaited(record))

    def _start(self, again: bool = False) -> None:
        """Start a check, or join the one that runs; `again`: that one began with another profile, one more follows."""
        if self.source is None:
            return
        if self.running:
            self._again = self._again or again
            return
        self._task = asyncio.create_task(self._run(), name="steam-wishlist")

    async def _run(self) -> None:
        while True:
            self._again = False
            await self._check()
            if not self._again:  # no wait between this and the end of the task: a save sees one or the other
                return

    async def _check(self) -> None:
        profile: str | None = None
        try:
            profile = await asyncio.to_thread(self._profile)
            if profile is None:
                return
            await self.library.check(profile)
            wishes = await self.source.wishlist(profile)
            if await asyncio.to_thread(self._store, profile, wishes):
                await self.adding.run(profile)
        except SteamError as exc:
            logging.warning("steam wishlist: not read: %r", exc)
            await self._failed(profile)
        except Exception:  # a bug: nobody waits for the task, so it is told here
            logging.exception("steam wishlist: the check broke")
            await self._failed(profile)

    def _store(self, profile: str, wishes: tuple[Wish, ...] | None) -> bool:
        """The reading, or that the wishlist is hidden; whether there is a reading to go on with."""
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            record = wishlist_store.followed(session, profile)
            if record is None:
                return False
            if wishes is None:
                wishlist_store.end_check(record, WishlistProblem.HIDDEN, now)
                logging.info("steam wishlist: Steam does not show it")
            else:
                reading = wishlist_store.store_reading(session, record, wishes, now)
                logging.info("steam wishlist: %s games, %s new, %s gone", *reading)
            session.commit()
            return wishes is not None

    async def _failed(self, profile: str | None) -> None:
        if profile is None:
            return
        try:
            await asyncio.to_thread(self._store_failure, profile, self.ctx.now())
        except Exception:  # the check stays due and is tried again in a minute
            logging.exception("steam wishlist: the failure is not stored")

    def _store_failure(self, profile: str, now: datetime) -> None:
        with self.ctx.write_session() as session:
            record = wishlist_store.followed(session, profile)
            if record is not None:
                wishlist_store.end_check(record, WishlistProblem.STEAM, now)
                session.commit()


def _refused(text: str) -> SettingsRefused:
    return SettingsRefused(SettingsField.STEAM_PROFILE, text)
