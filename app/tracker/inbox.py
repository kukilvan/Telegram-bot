"""«Входящие»: taking in what the owner sends to the bot, the states of an item and its moves, the 12 hours, the list,
the count, deleting and the list of variants of an item.

The query of an item (what «Найти» of the web searches by) is its first candidate in its normal form, taken in with the
item; none — the beginning of its text. The dictionary of the forms is loaded before the write session opens, so its
first load holds no write lock.

A message joins the newest item when it is the same album or a forward that follows its comment, within 2 seconds.

An inbox item is written before the bot answers anything (KI-9: a restart in the middle loses no post). Every change is
one write session (rule 9): «move the waiting ones and write the new one» together, «read the state, change it»
together. A done, not saved or removed item is deleted; its number never comes back (`AUTOINCREMENT`). A waiting item
with a variant added from it is deleted, silently, by its 12 hours and by a new item; one without goes to «Входящие»
«без ответа» (5.4 of 9.2b). How the bot reads a Telegram message into an `IncomingMessage` is the bot's
(`app/bot/inbox_message.py`); this module gets it ready. The answers to an item — the pause, the analysis, the adds and
the end — are `inbox_answers`, which calls `offers`; the answer to the pause is marked (`answered_at`), so an item a
restart cut off from it is asked when the bot starts.

Whether the title of a variant is in the list is read each time the list is shown (`variant_list`, `Inbox.item`,
`Inbox.items`): one query per kind present, through the reader of the kind (`Pollers.reader_of`). An item read with text
and no kind also carries the names its text looks like it names (`_names`, 7.3 of 9.2b): the candidates a search would
take, in their normal form; no source is asked.
"""

import asyncio
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta, tzinfo
from typing import TYPE_CHECKING

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.tracker import name_forms
from app.tracker.candidates import candidates, is_name_message, name_key, query_of
from app.tracker.context import CoreContext
from app.tracker.errors import UnknownInboxItem
from app.tracker.models import InboxReason, InboxRecord, InboxState, TitleKind
from app.tracker.moment_words import local_moment
from app.tracker.offer_cards import Offer, list_heading, variant_lines, variant_text
from app.tracker.offers import searched
from app.tracker.results import IncomingMessage, InboxEntry, InboxOutcome, InboxReply, TakeIn, VariantList, VariantRow
from app.tracker.settings_store import SettingsStore

if TYPE_CHECKING:
    from app.tracker.polling import Pollers

_Listed = Mapping[tuple[TitleKind, str], int]  # (kind, external id) of a variant -> its title in the list

JOIN_WITHIN = timedelta(seconds=2)  # a message joins the newest item at most this long after its last message (1.2)
WAIT_FOR = timedelta(hours=12)  # an item that waits longer than this from its arrival goes to «Входящие» (7.2)
MAX_TEXT = 10_000  # characters of the joined text that are kept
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
    """A variant was added from the item: «Готово», its 12 hours and a new item delete it."""
    return any(offer.added for offer in offers_of(item))


def _listed(session: Session, pollers: "Pollers", offers: Iterable[Offer]) -> _Listed:
    """The titles in the list of these variants: one query per kind present (every kind has a reader)."""
    wanted: dict[TitleKind, set[str]] = {}
    for offer in offers:
        wanted.setdefault(offer.kind, set()).add(offer.external_id)
    listed: dict[tuple[TitleKind, str], int] = {}
    for kind, numbers in wanted.items():
        for number, title_id in pollers.reader_of(kind).known_ids(session, sorted(numbers)).items():
            listed[(kind, number)] = title_id
    return listed


def _rows(offers: Sequence[Offer], listed: _Listed, today: date) -> tuple[VariantRow, ...]:
    rows = []
    for number, offer in enumerate(offers):
        title_id = listed.get((offer.kind, offer.external_id))
        in_list = title_id is not None
        rows.append(VariantRow(
            number, variant_text(offer, today, in_list), offer.name, offer.poster, offer.added, in_list, title_id,
            offer.kind, variant_lines(offer, today),
        ))
    return tuple(rows)


def today_of(ctx: CoreContext, settings: SettingsStore, session: Session) -> date:
    """The owner's today: the zone read in the session where it is needed (rule 2)."""
    return local_moment(ctx.now(), settings.time_zone(session)).date()


def variant_list(session: Session, item: InboxRecord, pollers: "Pollers", today: date) -> VariantList:
    """The list of variants of the item as it stands, the titles in the list read now."""
    offers = offers_of(item)
    heading = list_heading(offers, is_name_message(item.text, forwarded=item.forwarded))
    return VariantList(item.id, heading, _rows(offers, _listed(session, pollers, offers), today))


def _names(item: InboxRecord) -> tuple[str, ...]:
    """What the text of an item without a kind looks like it names (7.3 of 9.2b): the candidates a search would take
    (4.1; the companies are not asked about — a page asks no source), in their normal form, each once."""
    if item.kind is not None or not item.text.strip():
        return ()
    found = candidates(item.text, bold=tuple(item.bold), links=tuple(item.links), forwarded=item.forwarded)
    names: dict[str, str] = {}  # name key -> the first writing with it
    for candidate in searched(found):
        name = name_forms.normal(candidate.name)
        names.setdefault(name_key(name), name)
    return tuple(names.values())


def _entry(item: InboxRecord, variants: tuple[VariantRow, ...], tz: tzinfo) -> InboxEntry:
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
        variants=variants,
        names=_names(item),
        tz=tz,
    )


def existing(session: Session, item_id: int) -> InboxRecord:
    """The item, in the session given; UnknownInboxItem when it is gone (resolved, not saved or removed)."""
    item = session.get(InboxRecord, item_id)
    if item is None:
        raise UnknownInboxItem(item_id)
    return item


def _stop_waiting(items: Iterable[InboxRecord], session: Session, now: datetime) -> int:
    """Items that no longer wait: one with an added variant is deleted, the others go to «Входящие» «без ответа».
    Returns how many went there."""
    moved = 0
    for item in items:
        if has_added(item):
            session.delete(item)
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
            newest = session.scalars(select(InboxRecord).order_by(InboxRecord.id.desc()).limit(1)).first()
            if newest is not None and _joins(newest, message, now):
                _join(newest, message, now)
                session.commit()
                return TakeIn(newest.id, joined=True, moved=0)
            waiting = session.scalars(select(InboxRecord).where(InboxRecord.state == InboxState.WAITING))
            moved = _stop_waiting(list(waiting), session, now)
            item = _new_item(message, now)
            session.add(item)
            session.flush()
            item_id = item.id
            session.commit()
        return TakeIn(item_id, joined=False, moved=moved)

    # --- deleting and expiry --------------------------------------------------------------------

    async def end(self, item_id: int) -> InboxReply:
        """The last button of the bot's list (5.3 of 9.2b): an item with added variants is deleted («Готово», `DONE`
        with their count); one without goes to «Входящие» «не выбрано» («Ничего из этого»), an item there already
        only gets the reason. UnknownInboxItem when it is gone."""
        return await asyncio.to_thread(self._end, item_id)

    def _end(self, item_id: int) -> InboxReply:
        with self.ctx.write_session() as session:
            item = existing(session, item_id)
            kind, count = item.kind, sum(offer.added for offer in offers_of(item))
            if count:
                session.delete(item)
            else:
                move(item, InboxReason.NOT_CHOSEN, self.ctx.now())
            session.commit()
        if count:
            return InboxReply(InboxOutcome.DONE, kind, count=count)
        return InboxReply(InboxOutcome.NOT_CHOSEN, kind)

    async def forget(self, item_id: int) -> bool:
        """Delete the item. False: there was none (resolved, not saved or removed already)."""
        return await asyncio.to_thread(self._delete, item_id)

    def _delete(self, item_id: int) -> bool:
        with self.ctx.write_session() as session:
            deleted = session.execute(delete(InboxRecord).where(InboxRecord.id == item_id)).rowcount
            session.commit()
        return bool(deleted)

    async def expire(self) -> int:
        """Items that waited 12 hours from their arrival go to «Входящие» «без ответа», silently; one with an added
        variant is deleted. Returns how many stopped waiting."""
        return await asyncio.to_thread(self._expire)

    def _expire(self) -> int:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            overdue = list(session.scalars(
                select(InboxRecord).where(
                    InboxRecord.state == InboxState.WAITING, InboxRecord.received_at <= now - WAIT_FOR
                )
            ))
            _stop_waiting(overdue, session, now)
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
            item = session.get(InboxRecord, item_id)
            if item is None:
                return None
            tz = self.settings.time_zone(session)  # read here, where it is needed (coding standard 2)
            today = local_moment(self.ctx.now(), tz).date()
            return _entry(item, variant_list(session, item, self.pollers, today).rows, tz)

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
            return [_entry(item, _rows(offers[item.id], listed, today), tz) for item in items]

    async def count(self) -> int:
        """How many items are in «Входящие»: the number of the menu of the web."""
        return await asyncio.to_thread(self._count)

    def _count(self) -> int:
        with self.ctx.session_factory() as session:
            return session.scalar(
                select(func.count()).select_from(InboxRecord).where(InboxRecord.state == InboxState.INBOX)
            ) or 0
