"""The owner's list: searching, adding and deleting titles and «Следить». What differs by kind (the first seasons, the
first check) is asked of the title's poller. The marks and statuses are in `statuses`, the rows and the card in `listing`.

A search and a lookup by the number of a link (the offers of «Входящие») go the same way (`look_up`): the failure of the
source is `SourceFailed`, and each record carries the title of the list it already is, that title's status and the words
of a release still to come by the owner's today («выйдет 18 дек», spec 9.2c · 5, 3.3), all read in one session."""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.tracker import sequel_events, storage
from app.tracker.context import PRIMARY_ROLE, CoreContext
from app.tracker.errors import (
    BadExternalId,
    NotWanted,
    SourceFailed,
    SourceNotConfigured,
    TitleNotFound,
    UnknownEvent,
    UnknownKind,
    UnknownTitle,
)
from app.tracker.models import ExternalId, Event, IssuedId, SourceSnapshot, Title, TitleKind, TitleStatus
from app.tracker.moment_words import local_moment, release_ahead
from app.tracker.results import AddResult, DeleteResult

if TYPE_CHECKING:
    from app.tracker.pollers.base import Poller
    from app.tracker.polling import Pollers

ISSUED_TITLES = "titles"  # the name of the row of `issued_ids` that keeps the last number of a title

# the number of a title in every source of `add_title` (TMDb, Shikimori, IGDB): a positive whole number written plainly;
# a leading zero is refused, as `007` would be stored as another id than `7` and add the same title twice
_EXTERNAL_ID = re.compile(r"[1-9][0-9]{0,17}")


def check_external_id(kind: TitleKind, external_id: str) -> None:
    """`BadExternalId` for a number that is no number of any source: the one check of `add_title` and the look."""
    if not _EXTERNAL_ID.fullmatch(external_id):
        raise BadExternalId(f"{kind}:{external_id!r}")


class Titles:
    def __init__(self, ctx: CoreContext, pollers: "Pollers") -> None:
        self.ctx = ctx
        self.pollers = pollers

    # --- adding ---------------------------------------------------------------------------------

    async def search(self, kind: TitleKind, query: str, english: bool = False, expansions: bool = False) -> list[Any]:
        """Suggestions for `query` from the source of this kind, each with the number of its title when the title is in
        the list already (found after the source answered, in one read). `english`: the English names of a source that
        `searches_in_english` (the typo of an inbox item, KI-61); `expansions`: the expansions and updates too, from a
        source that `searches_expansions` (IGDB, the search of an inbox item). Raises KeyError for an unknown kind,
        SourceNotConfigured when the source has no keys and SourceFailed when it fails."""
        source = self.pollers.of(kind).source
        if english:
            return await self.look_up(source, lambda: source.suggest(query, english=True))
        if expansions and getattr(source, "searches_expansions", False):
            return await self.look_up(source, lambda: source.suggest(query, expansions=True))
        return await self.look_up(source, lambda: source.suggest(query))

    async def look_up(self, source: Any, ask: Callable[[], Awaitable[list[Any]]]) -> list[Any]:
        """What `ask` gets from `source` (a search, or a lookup by the number of a link), each suggestion with the
        number and the status of its title when the title is in the list already, by the poller of the suggestion's own
        kind (an IMDb id may name a series), and the words of its release when it is still to come. SourceNotConfigured
        passes; any other failure is SourceFailed of the source."""
        try:
            suggestions = await ask()
        except SourceNotConfigured:
            raise
        except Exception as exc:
            raise SourceFailed(source.source_key) from exc
        if not suggestions:
            return suggestions
        known, today = await asyncio.to_thread(self._known_suggestions, suggestions)
        return [
            replace(s, title_id=t, status=status, ahead=release_ahead(s.released, today))
            for s in suggestions
            for t, status in [known.get((s.kind, s.external_id), (None, None))]
        ]

    def _known_suggestions(
        self, suggestions: list[Any]
    ) -> tuple[dict[tuple[TitleKind, str], tuple[int, TitleStatus]], date]:
        """The titles of the list the suggestions are, with their statuses, and the owner's today: one session, a
        number of reads that does not grow with the suggestions (one per kind, one for the statuses, one for the zone)."""
        with self.ctx.session_factory() as session:
            today = local_moment(self.ctx.now(), self.pollers.settings.time_zone(session)).date()  # rule 2
            return self.pollers.listed(session, ((s.kind, s.external_id) for s in suggestions)), today

    async def add_title(self, kind: TitleKind, external_id: str) -> AddResult:
        """Put a search result into the list with status «Хочу», or open the title that is already there: the one the
        id names, or the one any id of the fresh snapshot names (an anime by any entry of its chain, KI-2). A number that
        is no number of any source is a `BadExternalId`: nothing is asked of a source and nothing stored (KI-42)."""
        check_external_id(kind, external_id)
        poller = self.pollers.of(kind)
        known = await asyncio.to_thread(self._known_ids, poller, [external_id])
        if external_id in known:
            return AddResult(known[external_id], created=False)
        source = poller.source
        try:
            snapshot = await poller.snapshot_to_add(external_id)
        except SourceNotConfigured:
            raise
        except Exception as exc:
            raise SourceFailed(source.source_key) from exc
        if snapshot is None:
            raise TitleNotFound(f"{source.source_key}:{external_id}")
        return await asyncio.to_thread(self._store_title, kind, snapshot)

    def _known_ids(self, poller: "Poller", ids: list[str]) -> dict[str, int]:
        with self.ctx.session_factory() as session:
            return poller.known_ids(session, ids)

    def _store_title(self, kind: TitleKind, snapshot: Any) -> AddResult:
        with self.ctx.write_session() as session:
            result = self.store(session, kind, snapshot)
            if result.created:
                session.commit()
            return result

    def store(self, session: Session, kind: TitleKind, snapshot: Any, earlier: timedelta = timedelta()) -> AddResult:
        """The title of `snapshot` put into the list in a write session; the caller commits. The one way a title is added:
        by the owner and from the Steam wishlist. `earlier`: the first poll comes so much before its time, but not
        before half of its interval, so many titles added at once are not polled in one minute ever after."""
        now = self.ctx.now()
        poller = self.pollers.of(kind)
        source_key = poller.source.source_key
        # the same title may have been added by a second request while this one waited for the source, or long ago
        # under another id of the snapshot: the write session holds the database, so what is seen here stays true
        # until the commit
        known = sorted(set(poller.known_ids(session, poller.snapshot_ids(snapshot)).values()))
        if known:
            if len(known) > 1:
                logging.warning(
                    "%s:%s names the titles %s; the first one is opened", source_key, snapshot.external_id, known
                )
            return AddResult(known[0], created=False)
        title = Title(
            id=self._next_number(session),
            kind=kind,
            name=snapshot.name,
            original_name=snapshot.original_name,
            year=snapshot.year,
            genres=list(snapshot.genres),
            poster_path=snapshot.poster_path,
            overview=snapshot.overview,
            status=TitleStatus.WANT,
            tracking_enabled=True,
            added_at=now,
            status_changed_at=now,
        )
        session.add(title)
        session.flush()
        session.add(
            ExternalId(title_id=title.id, source=source_key, external_id=snapshot.external_id, role=PRIMARY_ROLE)
        )
        state = snapshot.state()
        seasons = poller.first_seasons(snapshot, now)
        first_check = poller.first_check(session, seasons, state, now)
        if first_check is not None and earlier:
            first_check -= min(earlier, (first_check - now) / 2)
        session.add(
            SourceSnapshot(
                title_id=title.id,
                source=source_key,
                state=state,
                observed_at=now,
                next_check_at=first_check,  # the snapshot taken now is the baseline; the first poll compares against it
            )
        )
        records = storage.store_seasons(session, title.id, seasons)
        poller.store_extras(session, title.id, records, snapshot)
        storage.refresh_status(session, title, now)
        return AddResult(title.id, created=True, name=title.name)

    @staticmethod
    def _next_number(session: Session) -> int:
        """The number of a new title, the one place that gives it: above the last one given (`issued_ids`) and above
        every title there is (a title a test or a hand wrote straight into the table), so a deleted title's number never
        comes back (KI-24). A missing row is made again from the titles. Taken in the write session, which holds the
        database, and kept in the same commit."""
        top = session.scalar(select(func.max(Title.id))) or 0
        issued = session.get(IssuedId, ISSUED_TITLES)
        if issued is None:
            issued = IssuedId(name=ISSUED_TITLES, last_id=top)
            session.add(issued)
        issued.last_id = max(issued.last_id, top) + 1
        return issued.last_id

    # --- deleting -------------------------------------------------------------------------------

    async def delete_title(self, title_id: int) -> DeleteResult:
        """Remove a title and everything that belongs to it, in one transaction: all of it or nothing."""
        return await asyncio.to_thread(self._delete_title, title_id)

    async def take_out_title(self, title_id: int) -> DeleteResult:
        """«Убрать» under a message of the Steam wishlist: the same deletion, only while the title is in «Хочу поиграть»
        (an old message must not delete a game with progress and a score in one press); else `NotWanted`."""
        return await asyncio.to_thread(self._delete_title, title_id, True)

    def _delete_title(self, title_id: int, wanted_only: bool = False) -> DeleteResult:
        with self.ctx.write_session() as session:
            found = session.execute(
                select(Title.name, Title.kind, Title.status).where(Title.id == title_id)
            ).first()
            if found is None:
                raise UnknownTitle(title_id)
            name, kind, status = found
            if wanted_only and status != TitleStatus.WANT:  # read in the write session: it cannot change before the delete
                raise NotWanted(title_id)
            self.pollers.reader_of(kind).before_delete(session, title_id)
            # the database cascades: seasons, ids, snapshots, events, and the queue entries of those events
            removed = session.execute(delete(Title).where(Title.id == title_id)).rowcount
            if not removed:  # deleted by someone else since the name was read
                session.rollback()
                raise UnknownTitle(title_id)
            session.commit()
            return DeleteResult(name)

    # --- sequels --------------------------------------------------------------------------------

    async def follow(self, kind: str, external_id: str) -> AddResult:
        """«Следить» under an announcement or at a row of a card: the title joins the list as «Хочу» — a sequel of a film,
        an expansion or a game of the series (an IGDB id of any type goes through `add_title`). Pressing twice opens it.
        The button names the title, so it works even when the announcement or the game it came from is gone. UnknownKind
        for a kind that announces nothing (`Pollers.follows`)."""
        try:
            title_kind = TitleKind(kind)  # `kind` is text from a button or a stored event
        except ValueError:
            raise UnknownKind(kind) from None
        if not self.pollers.follows(title_kind):
            raise UnknownKind(kind)
        return await self.add_title(title_kind, external_id)

    async def follow_sequel(self, event_id: int) -> AddResult:
        """The same for an old button, which holds only the number of the announcement: works while the event exists."""
        kind, sequel_id = await asyncio.to_thread(self._announced_sequel, event_id)
        return await self.follow(kind, sequel_id)

    def _announced_sequel(self, event_id: int) -> tuple[str, str]:
        with self.ctx.session_factory() as session:
            event = session.get(Event, event_id)
            if event is None or event.type != sequel_events.SEQUEL_ANNOUNCED:
                raise UnknownEvent(event_id)
            return event.payload["kind"], event.payload["sequel_id"]
