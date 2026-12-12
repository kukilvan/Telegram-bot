"""«Входящие»: taking in what the owner sends to the bot, the states of an item and its moves, the 12 hours, the list,
the count, closing and bringing back, and the list of variants of an item.

The query of an item (what «Найти» of the web searches by) is its first candidate in its normal form, taken in with the
item; none — the beginning of its text. The dictionary of the forms is loaded before the write session opens, so its
first load holds no write lock.

A message joins the newest item when it is the same album or a forward that follows its comment, within 2 seconds.

An inbox item is written before the bot answers anything (KI-9: a restart in the middle loses no post). Every change is
one write session (rule 9): «move the waiting ones and write the new one» together, «read the state, change it»
together. A done, not saved or removed item is closed (`inbox_choices.close`): it gets the state `removed`, which no
reader here sees, and is deleted an hour later by `expire`; until then `restore` puts it back into «Входящие». Its number
never comes back (`AUTOINCREMENT`). A waiting item with a variant added from it is closed, silently, by its 12 hours and
by a new item; one without goes to «Входящие» «без ответа» (5.4 of 9.2b). How the bot reads a Telegram message into an
`IncomingMessage` is the bot's (`app/bot/inbox_message.py`); this module gets it ready. The answers to an item — the pause, the analysis, the adds and
the end — are `inbox_answers`, which calls `offers`; the answer to the pause is marked (`answered_at`), so an item a
restart cut off from it is asked when the bot starts.

Whether the title of a variant is in the list, and its status, is read each time the list is shown (`variant_list`,
`Inbox.item`, `Inbox.items`): one query per kind present and one for the statuses, for all the items together
(`Pollers.listed`). An item read with text also carries the names its text looks like it names (`_names`, section 5 of
9.2c · 6): its candidates in their normal form but those its variants bear; no source is asked. The picture of its post
comes with its sizes only (`inbox_pictures`), one read for all the items.
"""

import asyncio
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.tracker import name_forms
from app.tracker.candidates import candidates, is_name_message, name_key, query_of
from app.tracker.context import CoreContext
from app.tracker.errors import UnknownInboxItem
from app.tracker.inbox_choices import close, closed_recently, delete_old, forget_choice, present
from app.tracker.inbox_pictures import pictures_of
from app.tracker.models import InboxEnding, InboxReason, InboxRecord, InboxState, TitleKind, TitleStatus
from app.tracker.moment_words import local_moment
from app.tracker.offer_cards import Offer, list_heading, variant_row
from app.tracker.results import (
    IncomingMessage, InboxEntry, InboxOutcome, InboxPicture, InboxReply, TakeIn, VariantList, VariantRow,
)
from app.tracker.settings_store import SettingsStore

if TYPE_CHECKING:
    from app.tracker.polling import Pollers

# (kind, external id) of a variant -> its title in the list and the status of that title
_Listed = Mapping[tuple[TitleKind, str], tuple[int, TitleStatus]]

JOIN_WITHIN = timedelta(seconds=2)  # a message joins the newest item at most this long after its last message (1.2)
WAIT_FOR = timedelta(hours=12)  # an item that waits longer than this from its arrival goes to «Входящие» (7.2)
MAX_TEXT = 10_000  # characters of the joined text that are kept
MAX_NAMES = 8  # names of an item the tab shows
_PARAGRAPH = "\n\n"  # between the texts of the joined messages


def _joins(item: InboxRecord, message: IncomingMessage, now: datetime) -> bool:
    """Whether `message` belongs to the newest item (1.2): within 2 seconds of its last message, and either the same
    album, or a forward that follows one message that was no forward (a comment: Telegram sends it first)."""
    if now - item.last_message_at > JOIN_WITHIN:
        return False
    same_album = message.media_group_id is not None and message.media_group_id == item.media_group_id
    after_comment = message.forwarded and not item.forwarded and item.media_group_id is None
    return same_album or after_comment


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _join(item: InboxRecord, message: IncomingMessage, now: datetime) -> None:
    """Add a message to the item: its text after the item's, its bold pieces, links and post link kept."""
    texts = [text for text in (item.text, message.text) if text.strip()]
    item.text = _PARAGRAPH.join(texts)[:MAX_TEXT]
    item.bold = _unique([*item.bold, *message.bold])
    item.links = _unique([*item.links, *message.links])
    item.media = item.media or message.media
    item.post_url = item.post_url or message.post_url
    item.forwarded = item.forwarded or message.forwarded
    item.media_group_id = item.media_group_id or message.media_group_id
    item.query = query_of(item.text, bold=tuple(item.bold), links=tuple(item.links), forwarded=item.forwarded)
    item.last_message_at = now


def _new_item(message: IncomingMessage, now: datetime) -> InboxRecord:
    text = message.text if message.text.strip() else ""
    return InboxRecord(
        state=InboxState.WAITING,
        text=text[:MAX_TEXT],
        media=message.media,
        bold=_unique(list(message.bold)),
        links=_unique(list(message.links)),
        post_url=message.post_url,
        forwarded=message.forwarded,
        media_group_id=message.media_group_id,
        query=query_of(
            text[:MAX_TEXT], bold=tuple(message.bold), links=tuple(message.links), forwarded=message.forwarded
        ),
        offers=[],
        received_at=now,
        last_message_at=now,
    )


def move(item: InboxRecord, reason: InboxReason, now: datetime) -> None:
    """To «Входящие» with this reason; an item that is there already only gets the new reason."""
    item.state = InboxState.INBOX
    item.reason = reason
    item.moved_at = item.moved_at or now


def offers_of(item: InboxRecord) -> list[Offer]:
    return [Offer.read(raw) for raw in item.offers]


def has_added(item: InboxRecord) -> bool:
    """A variant was added from the item: «Готово», its 12 hours and a new item close it."""
    return any(offer.added for offer in offers_of(item))


def _listed(session: Session, pollers: "Pollers", offers: Iterable[Offer]) -> _Listed:
    """The titles in the list of these variants, with their statuses."""
    return pollers.listed(session, ((offer.kind, offer.external_id) for offer in offers))


def _rows(offers: Sequence[Offer], listed: _Listed, today: date) -> tuple[VariantRow, ...]:
    return tuple(
        variant_row(number, offer, today, *listed.get((offer.kind, offer.external_id), (None, None)))
        for number, offer in enumerate(offers)
    )


def today_of(ctx: CoreContext, settings: SettingsStore, session: Session) -> date:
    """The owner's today: the zone read in the session where it is needed (rule 2)."""
    return local_moment(ctx.now(), settings.time_zone(session)).date()


def _heading(item: InboxRecord, offers: Sequence[Offer]) -> str:
    return list_heading(offers, is_name_message(item.text, forwarded=item.forwarded))


def variant_list(session: Session, item: InboxRecord, pollers: "Pollers", today: date) -> VariantList:
    """The list of variants of the item as it stands, the titles in the list read now."""
    offers = offers_of(item)
    return VariantList(item.id, _heading(item, offers), _rows(offers, _listed(session, pollers, offers), today))


def _names(item: InboxRecord, offers: Sequence[Offer]) -> tuple[str, ...]:
    """What the text of an item looks like it names, the likeliest first: its candidates in their normal form, each once,
    at most `MAX_NAMES`, without those that are the name or the original name of one of its variants."""
    if not item.text.strip():
        return ()
    shown = {name_key(name) for offer in offers for name in (offer.name, offer.original_name)}
    names: dict[str, str] = {}  # name key -> the first writing with it
    for candidate in candidates(item.text, bold=tuple(item.bold), links=tuple(item.links), forwarded=item.forwarded):
        name = name_forms.normal(candidate.name)
        if name_key(name) not in shown:
            names.setdefault(name_key(name), name)
    return tuple(names.values())[:MAX_NAMES]


def _entry(
    item: InboxRecord, offers: Sequence[Offer], listed: _Listed, today: date, tz: tzinfo, picture: InboxPicture | None
) -> InboxEntry:
    return InboxEntry(
        id=item.id,
        state=item.state,
        reason=item.reason,
        kind=item.kind,
        text=item.text,
        media=item.media,
        bold=tuple(item.bold),
        links=tuple(item.links),
        post_url=item.post_url,
        forwarded=item.forwarded,
        query=item.query,
        received_at=item.received_at,
        moved_at=item.moved_at,
        variants=_rows(offers, listed, today),
        heading=_heading(item, offers) if offers else "",
        names=_names(item, offers),
        tz=tz,
        picture=picture,
    )


def existing(session: Session, item_id: int) -> InboxRecord:
    """The item, in the session given; UnknownInboxItem when it is gone (resolved, not saved or removed)."""
    item = present(session, item_id)
    if item is None:
        raise UnknownInboxItem(item_id)
    return item


def _stop_waiting(items: Iterable[InboxRecord], session: Session, pollers: "Pollers", now: datetime) -> int:
    """Items that no longer wait: one with an added variant is closed, the others go to «Входящие» «без ответа».
    Returns how many went there."""
    moved = 0
    for item in items:
        if has_added(item):
            close(session, item, pollers, now)
        else:
            move(item, InboxReason.NO_ANSWER, now)
            moved += 1
    return moved


class Inbox:
    def __init__(self, ctx: CoreContext, settings: SettingsStore, pollers: "Pollers") -> None:
        self.ctx = ctx
        self.settings = settings
        self.pollers = pollers

    # --- taking in ------------------------------------------------------------------------------

    async def take_in(self, message: IncomingMessage) -> TakeIn:
        return await asyncio.to_thread(self._take_in, message)

    def _take_in(self, message: IncomingMessage) -> TakeIn:
        name_forms.load()  # the query of the item needs it: a first load must not hold the write lock
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            newest = session.scalars(
                select(InboxRecord).where(InboxRecord.state != InboxState.REMOVED).order_by(InboxRecord.id.desc()).limit(1)
            ).first()
            if newest is not None and _joins(newest, message, now):
                _join(newest, message, now)
                session.commit()
                return TakeIn(newest.id, joined=True, moved=0)
            waiting = session.scalars(select(InboxRecord).where(InboxRecord.state == InboxState.WAITING))
            moved = _stop_waiting(list(waiting), session, self.pollers, now)
            item = _new_item(message, now)
            session.add(item)
            session.flush()
            item_id = item.id
            session.commit()
        return TakeIn(item_id, joined=False, moved=moved)

    # --- closing, coming back and expiry ----------------------------------------------------------

    async def end(self, item_id: int) -> InboxReply:
        """The last button of the bot's list (5.3 of 9.2b): an item with added variants is closed («Готово», `DONE`
        with their count); one without goes to «Входящие» «не выбрано» («Ничего из этого»), an item there already
        only gets the reason. UnknownInboxItem when it is gone."""
        return await asyncio.to_thread(self._end, item_id)

    def _end(self, item_id: int) -> InboxReply:
        with self.ctx.write_session() as session:
            item = existing(session, item_id)
            kind, count = item.kind, sum(offer.added for offer in offers_of(item))
            if count:
                close(session, item, self.pollers, self.ctx.now())
            else:
                move(item, InboxReason.NOT_CHOSEN, self.ctx.now())
            session.commit()
        if count:
            return InboxReply(InboxOutcome.DONE, kind, count=count)
        return InboxReply(InboxOutcome.NOT_CHOSEN, kind)

    async def forget(
        self, item_id: int, ending: InboxEnding, *, title_id: int | None = None, query: str = ""
    ) -> bool:
        """Close the item; `title_id` and `query`: the title that closed it in the Поиск and what was searched. False:
        there was none (resolved, not saved or removed already)."""
        return await asyncio.to_thread(self._forget, item_id, ending, title_id, query)

    def _forget(self, item_id: int, ending: InboxEnding, title_id: int | None, query: str) -> bool:
        with self.ctx.write_session() as session:
            item = present(session, item_id)
            if item is None:
                return False
            close(session, item, self.pollers, self.ctx.now(), ending, title_id=title_id, query=query)
            session.commit()
        return True

    async def restore(self, item_id: int) -> bool:
        """Put a closed item back into «Входящие» with its reason, within an hour of its closing; its row of the choice
        memory goes. True: the item is in the tab now (also when it was there all along)."""
        return await asyncio.to_thread(self._restore, item_id)

    def _restore(self, item_id: int) -> bool:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            item = closed_recently(session, item_id, now)
            if item is None:
                item = present(session, item_id)
                return item is not None and item.state == InboxState.INBOX
            forget_choice(session, item)
            move(item, item.reason or InboxReason.NO_ANSWER, now)  # one closed in the chat had no reason yet
            session.commit()
        return True

    async def expire(self) -> int:
        """Items that waited 12 hours from their arrival go to «Входящие» «без ответа», silently; one with an added
        variant is closed. Items closed an hour ago are deleted for good. Returns how many stopped waiting."""
        return await asyncio.to_thread(self._expire)

    def _expire(self) -> int:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            overdue = list(session.scalars(
                select(InboxRecord).where(
                    InboxRecord.state == InboxState.WAITING, InboxRecord.received_at <= now - WAIT_FOR
                )
            ))
            _stop_waiting(overdue, session, self.pollers, now)
            delete_old(session, now)
            session.commit()
        return len(overdue)

    async def unanswered(self) -> list[int]:
        """The items that wait with no answer to their pause (a restart in the middle of it, KI-57) and came within
        the last 12 hours, oldest first: the bot asks about them when it starts."""
        return await asyncio.to_thread(self._unanswered)

    def _unanswered(self) -> list[int]:
        now = self.ctx.now()
        with self.ctx.session_factory() as session:
            return list(session.scalars(
                select(InboxRecord.id)
                .where(
                    InboxRecord.state == InboxState.WAITING, InboxRecord.answered_at.is_(None),
                    InboxRecord.received_at > now - WAIT_FOR,
                )
                .order_by(InboxRecord.received_at, InboxRecord.id)
            ))

    # --- reading --------------------------------------------------------------------------------

    async def item(self, item_id: int) -> InboxEntry | None:
        return await asyncio.to_thread(self._item, item_id)

    def _item(self, item_id: int) -> InboxEntry | None:
        """As the list of the web reads it: the bot reads whether a pressed variant is added or in the list before it
        answers (rule 8), the tab draws the item again after an add."""
        with self.ctx.session_factory() as session:
            item = present(session, item_id)
            if item is None:
                return None
            tz = self.settings.time_zone(session)  # read here, where it is needed (coding standard 2)
            today = local_moment(self.ctx.now(), tz).date()
            offers = offers_of(item)
            picture = pictures_of(session, [item_id]).get(item_id)
            return _entry(item, offers, _listed(session, self.pollers, offers), today, tz, picture)

    async def items(self) -> list[InboxEntry]:
        """The items in «Входящие» (not the waiting one: it is in the chat), the newest arrival first, with the owner's
        time zone for their dates."""
        return await asyncio.to_thread(self._items)

    def _items(self) -> list[InboxEntry]:
        with self.ctx.session_factory() as session:
            items = list(session.scalars(
                select(InboxRecord)
                .where(InboxRecord.state == InboxState.INBOX)
                .order_by(InboxRecord.received_at.desc(), InboxRecord.id.desc())
            ))
            tz = self.settings.time_zone(session)  # read here, where it is needed (coding standard 2)
            today = local_moment(self.ctx.now(), tz).date()
            offers = {item.id: offers_of(item) for item in items}
            listed = _listed(session, self.pollers, (offer for kept in offers.values() for offer in kept))
            pictures = pictures_of(session, list(offers))
            return [_entry(item, offers[item.id], listed, today, tz, pictures.get(item.id)) for item in items]

    async def count(self) -> int:
        """How many items are in «Входящие»: the number of the menu of the web."""
        return await asyncio.to_thread(self._count)

    def _count(self) -> int:
        with self.ctx.session_factory() as session:
            return session.scalar(
                select(func.count()).select_from(InboxRecord).where(InboxRecord.state == InboxState.INBOX)
            ) or 0
