"""The answers to an inbox item: the end of its pause, the analysis by its links or by the kind the owner chose, the
list of variants and the adds from it (spec 1.3, 2.3 of stage 6.4; 5 of 9.2b).

The searches (`offers`) take seconds and run outside any session; what they found is written in one write session
that reads the item again (rule 9): an item removed meanwhile is UnknownInboxItem. An item a new post moved to
«Входящие» meanwhile still gets its list after a kind press (7.4 of 6.4), but none at the end of its pause: its
variants are stored, the tab shows them (KI-87). An item in «Входящие» keeps its state: it never becomes `waiting`
again (7.3). An add goes as on the web (`Titles.add_title`), then marks the variant `added` in a write session that
reads the item again; the item stays where it is, several variants can be added from it. An item a variant was added
from keeps its list: a second analysis (two kind presses at once) stores nothing over it (review 9.2b, F1). The list the
bot sends gets the links «трейлер» after its variants are stored (`_with_trailers`, 3 s for all of them; 7.2 of part 2 of
9.2e); the tab asks for none.
"""

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import date
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.language import Language
from app.tracker.candidate_links import SourceLink, source_links
from app.tracker.candidates import Candidate, candidates, is_name_message, language_of, years
from app.tracker.context import CoreContext
from app.tracker.errors import SourceFailed, SourceNotConfigured, TitleNotFound, UnknownInboxItem
from app.tracker.inbox import existing, has_added, move, offers_of, today_of, variant_list
from app.tracker.inbox_choices import present
from app.tracker.models import InboxReason, InboxRecord, InboxState, TitleKind
from app.tracker.offer_ranking import new_from
from app.tracker.offers import Found, OfferSearch
from app.tracker.offer_cards import Offer, with_added
from app.tracker.results import AddResult, InboxOutcome, InboxReply, VariantList
from app.tracker.settings_store import SettingsStore
from app.tracker.trailers import BOT_SECONDS

if TYPE_CHECKING:
    from app.tracker.polling import Pollers
    from app.tracker.titles import Titles
    from app.tracker.trailers import Trailers

_REASONS = {  # the analysis without an offer: why the item went to «Входящие», and what the bot says
    InboxOutcome.NOT_FOUND: InboxReason.NOT_FOUND,
    InboxOutcome.SOURCE_FAILED: InboxReason.SOURCE_FAILED,
    InboxOutcome.NOT_CONNECTED: InboxReason.NOT_CONNECTED,
}


@dataclass(frozen=True)
class _Look:
    """What the analysis of an item reads of it."""

    has_text: bool
    links: tuple[SourceLink, ...]
    candidates: tuple[Candidate, ...]
    name_message: bool
    years: tuple[int, ...]
    new_since: date
    language: Language | None  # the post is searched in it; None — in the language of now


def _without_offer(found: Found) -> InboxOutcome:
    if found.not_connected:
        return InboxOutcome.NOT_CONNECTED
    return InboxOutcome.SOURCE_FAILED if found.failed else InboxOutcome.NOT_FOUND


class InboxAnswers:
    def __init__(
        self, ctx: CoreContext, settings: SettingsStore, pollers: "Pollers", titles: "Titles", trailers: "Trailers",
        imdb_source: Any = None, company_source: Any = None,
    ) -> None:
        self.ctx = ctx
        self.settings = settings
        self.pollers = pollers
        self.titles = titles
        self.trailers = trailers
        self.search = OfferSearch(titles, pollers, imdb_source, company_source)

    # --- the pause ------------------------------------------------------------------------------

    async def pause_over(self, item_id: int) -> InboxReply:
        """An item with links of sources is looked up by them, no question; one they give nothing for goes on as one
        without links: «Что это?», or «нет текста» without text. An item that stopped waiting during the lookups gets
        no answer (KI-87)."""
        look = await asyncio.to_thread(self._pause_look, item_id)
        if isinstance(look, InboxReply):
            return look
        if look.links:
            found = await self.search.by_links(
                look.links, look.candidates, years=look.years, new_since=look.new_since, language=look.language
            )
            try:
                if found.offers:
                    name = found.offers[0].name
                    return await self._answer(item_id, found.kind, found, name, waiting=True)
                if found.not_connected:
                    return await self._answer(item_id, None, found, None, waiting=True)
            except UnknownInboxItem:  # removed on the web while the links were looked up
                return InboxReply(InboxOutcome.NOTHING)
        if look.has_text:
            return await asyncio.to_thread(self._ask, item_id)
        return await asyncio.to_thread(self._no_text, item_id)

    def _ask(self, item_id: int) -> InboxReply:
        """«Что это?» for an item that still waits, marked answered (KI-57: not asked again after a restart); nothing for
        one removed on the web or moved to «Входящие» by a newer message meanwhile (review 9.1d, F2)."""
        with self.ctx.write_session() as session:
            item = present(session, item_id)
            if item is None or item.state != InboxState.WAITING:
                return InboxReply(InboxOutcome.NOTHING)
            item.answered_at = item.answered_at or self.ctx.now()
            session.commit()
        return InboxReply(InboxOutcome.ASK)

    def _pause_look(self, item_id: int) -> _Look | InboxReply:
        with self.ctx.write_session() as session:
            item = present(session, item_id)
            if item is None or item.state != InboxState.WAITING:
                return InboxReply(InboxOutcome.NOTHING)
            look = self._look(session, item)
            if not look.links and not look.has_text:
                move(item, InboxReason.NO_TEXT, self.ctx.now())
                session.commit()
                return InboxReply(InboxOutcome.NO_TEXT)
            return look

    def _no_text(self, item_id: int) -> InboxReply:
        with self.ctx.write_session() as session:
            item = present(session, item_id)
            if item is None:
                return InboxReply(InboxOutcome.NOTHING)
            move(item, InboxReason.NO_TEXT, self.ctx.now())
            session.commit()
        return InboxReply(InboxOutcome.NO_TEXT)

    def _look(self, session: Session, item: InboxRecord) -> _Look:
        found = candidates(item.text, bold=tuple(item.bold), links=tuple(item.links), forwarded=item.forwarded)
        return _Look(
            has_text=bool(item.text.strip()),
            links=source_links(item.text, tuple(item.links)),
            candidates=tuple(found),
            name_message=is_name_message(item.text, forwarded=item.forwarded),
            years=years(item.text),
            new_since=new_from(self._today(session)),
            language=language_of(item.text, forwarded=item.forwarded),
        )

    def _today(self, session: Session) -> date:
        return today_of(self.ctx, self.settings, session)

    # --- the kind ---------------------------------------------------------------------------------

    async def answer_kind(self, item_id: int, kind: TitleKind) -> InboxReply:
        """The analysis of the links of the kind (looked up again) and the name candidates in the source of the kind.
        UnknownInboxItem when the item is gone."""
        look = await asyncio.to_thread(self._read_look, item_id)
        found = await self.search.by_kind(
            kind, look.candidates, links=look.links, name_message=look.name_message, years=look.years,
            new_since=look.new_since, language=look.language,
        )
        return await self._answer(item_id, kind, found, None)

    def _read_look(self, item_id: int) -> _Look:
        with self.ctx.session_factory() as session:
            return self._look(session, existing(session, item_id))

    async def _answer(
        self, item_id: int, kind: TitleKind | None, found: Found, query: str | None, waiting: bool = False
    ) -> InboxReply:
        """`_finish`, and its list for the bot gets its links."""
        reply = await asyncio.to_thread(self._finish, item_id, kind, found, query, waiting)
        return replace(reply, variants=await self._with_trailers(reply.variants)) if reply.variants else reply

    async def _with_trailers(self, variants: VariantList) -> VariantList:
        """Each variant with the address of its «трейлер»; a source that is slow or fails leaves the search."""
        subjects = [self.trailers.record(row.kind, row.external_id, row.button, row.year) for row in variants.rows]
        found = await self.trailers.links(subjects, BOT_SECONDS)
        return replace(variants, rows=tuple(replace(row, trailer=one) for row, one in zip(variants.rows, found)))

    def _finish(
        self, item_id: int, kind: TitleKind | None, found: Found, query: str | None, waiting: bool = False
    ) -> InboxReply:
        """Store what the analysis found and say it: the list of variants, or the item goes to «Входящие» with the
        reason. `waiting`: the end of the pause, which says nothing of an item that no longer waits (KI-87)."""
        with self.ctx.write_session() as session:
            item = existing(session, item_id)
            if not has_added(item):  # a second analysis (two kind presses) keeps the list a variant was added from
                item.kind = kind or item.kind
                item.offers = [offer.stored() for offer in found.offers]
                item.query = query or item.query
            if waiting and item.state != InboxState.WAITING:  # a newer post moved it during the lookups
                session.commit()
                return InboxReply(InboxOutcome.NOTHING)
            if item.offers:
                item.answered_at = item.answered_at or self.ctx.now()  # the list answers the pause (KI-57)
                variants = variant_list(session, item, self.pollers, self._today(session))
                session.commit()
                return InboxReply(InboxOutcome.VARIANTS, item.kind, variants=variants)
            outcome = _without_offer(found)
            move(item, _REASONS[outcome], self.ctx.now())
            session.commit()
        return InboxReply(outcome, kind)

    # --- an add ---------------------------------------------------------------------------------------

    async def add_offer(self, item_id: int, number: int) -> InboxReply:
        """The title of variant `number` is added as on the web; the variant is marked added, the item stays where it
        is. UnknownInboxItem when the item is gone before the add."""
        offer = await asyncio.to_thread(self._offer, item_id, number)
        if offer is None:
            return InboxReply(InboxOutcome.DEAD)
        try:
            added = await self.titles.add_title(offer.kind, offer.external_id)
        except (SourceNotConfigured, KeyError):  # no keys, or no source of the kind at all (KI-100)
            return InboxReply(InboxOutcome.ADD_NOT_CONNECTED, offer.kind)
        except TitleNotFound:
            return InboxReply(InboxOutcome.GONE_FROM_SOURCE, offer.kind)
        except SourceFailed as exc:
            logging.warning("adding a variant of an inbox item failed: %r", exc.__cause__ or exc)
            return InboxReply(InboxOutcome.ADD_FAILED, offer.kind)
        return await asyncio.to_thread(self._mark_added, item_id, offer, added)

    def _offer(self, item_id: int, number: int) -> Offer | None:
        with self.ctx.session_factory() as session:
            offers = offers_of(existing(session, item_id))
        return offers[number] if 0 <= number < len(offers) else None

    def _mark_added(self, item_id: int, offer: Offer, added: AddResult) -> InboxReply:
        """`IN_LIST` when the title was in the list already: the variant is marked added too (the owner wanted it
        here). The variant is found by its record, not its place: a list stored meanwhile may order it otherwise. An
        item removed meanwhile: the answer without a list."""
        outcome = InboxOutcome.ADDED if added.created else InboxOutcome.IN_LIST
        kind = offer.kind
        with self.ctx.write_session() as session:
            item = present(session, item_id)
            if item is None:
                return InboxReply(outcome, kind, title_id=added.title_id, name=added.name)
            offers = offers_of(item)
            place = next(
                (at for at, kept in enumerate(offers) if (kept.kind, kept.external_id) == (kind, offer.external_id)), -1
            )
            item.offers = [kept.stored() for kept in with_added(offers, place)]
            variants = variant_list(session, item, self.pollers, self._today(session))
            session.commit()
        return InboxReply(outcome, kind, variants=variants, title_id=added.title_id, name=added.name)
