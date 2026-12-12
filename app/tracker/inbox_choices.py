"""The end of an inbox item and the choice memory: closing an item with its row of `inbox_choices`, bringing it back, deleting it for good (spec 9.2c · 6, sections 6 and 7).

Every way an item ends goes through `close`: «Убрать» and «Готово» of the tab, «Добавить» and «Это оно» of the Поиск,
«Готово» and «🗑 Не сохранять» of the bot, the 12 hours and a new item. In the write session of the caller the item gets
the state `removed` and the memory its row: the post, what the rules found in it, its variants, the titles chosen. For an
hour the item can come back (`bring_back`, which deletes the row); then `delete_old` deletes it, and the row stays. A
removed item is gone for every reader: they ask `present`.

The memory is written for the later learning (idea 004) and nothing reads it yet. It holds the latest `MAX_CHOICES` rows,
goes into the copies of the database and not into the export.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.tracker.candidates import candidates
from app.tracker.context import PRIMARY_ROLE
from app.tracker.models import ExternalId, InboxChoice, InboxEnding, InboxRecord, InboxState, Title
from app.tracker.offer_cards import Offer

if TYPE_CHECKING:
    from app.tracker.polling import Pollers

KEPT_FOR = timedelta(hours=1)  # a removed item can be brought back this long after it was closed
MAX_CHOICES = 2_000  # rows of the memory; the oldest go when a new one is written
FROM_VARIANT, FROM_SEARCH = "variant", "search"  # `from` of a chosen title


def present(session: Session, item_id: int) -> InboxRecord | None:
    """The item; None when there is none or it is removed."""
    item = session.get(InboxRecord, item_id)
    return None if item is None or item.state == InboxState.REMOVED else item


def _chosen(kind: str, external_id: str, name: str, original_name: str, source: str, query: str) -> dict[str, Any]:
    return {
        "kind": kind, "external_id": external_id, "name": name, "original_name": original_name, "from": source,
        "query": query,
    }


def _chosen_variants(session: Session, offers: Sequence[Offer], pollers: "Pollers") -> list[dict[str, Any]]:
    """The variants added from the item whose titles are in the list now: one taken back by «×» is no choice."""
    added = [offer for offer in offers if offer.added]
    listed = pollers.listed(session, ((offer.kind, offer.external_id) for offer in added))
    return [
        _chosen(offer.kind.value, offer.external_id, offer.name, offer.original_name, FROM_VARIANT, "")
        for offer in added if (offer.kind, offer.external_id) in listed
    ]


def _found_in_search(session: Session, title_id: int, query: str) -> list[dict[str, Any]]:
    """The title of the list that closed the item in the Поиск, and what was searched; empty: it is gone already."""
    row = session.execute(
        select(Title, ExternalId.external_id)
        .join(ExternalId, (ExternalId.title_id == Title.id) & (ExternalId.role == PRIMARY_ROLE))
        .where(Title.id == title_id)
    ).first()
    if row is None:
        return []
    title, external_id = row
    return [_chosen(title.kind.value, external_id, title.name, title.original_name or "", FROM_SEARCH, query)]


def _ending(asked: InboxEnding, chosen: Sequence[dict[str, Any]]) -> InboxEnding:
    """What the row says of the end: with a title chosen it is `ADDED` («Это оно» stays itself); without one «Готово»
    of titles that all were taken back is as good as «Убрать»."""
    if chosen:
        return asked if asked == InboxEnding.THIS_ONE else InboxEnding.ADDED
    return asked if asked == InboxEnding.NOT_SAVED else InboxEnding.REMOVED


def close(
    session: Session, item: InboxRecord, pollers: "Pollers", now: datetime, asked: InboxEnding = InboxEnding.REMOVED,
    *, title_id: int | None = None, query: str = "",
) -> None:
    """The item is removed and its row of the memory written, in the write session given. `title_id` and `query`: the
    title that closed it in the Поиск and what was searched there."""
    offers = [Offer.read(raw) for raw in item.offers]
    chosen = _chosen_variants(session, offers, pollers)
    if title_id is not None:
        chosen += _found_in_search(session, title_id, query)
    found = candidates(item.text, bold=tuple(item.bold), links=tuple(item.links), forwarded=item.forwarded)
    session.add(InboxChoice(
        item_id=item.id,
        closed_at=now,
        ending=_ending(asked, chosen),
        text=item.text,
        bold=list(item.bold),
        links=list(item.links),
        forwarded=item.forwarded,
        post_url=item.post_url,
        kind=item.kind,
        candidates=[{"name": one.name, "weight": one.weight, "strong": one.strong} for one in found],
        offers=list(item.offers),
        chosen=chosen,
    ))
    item.state = InboxState.REMOVED
    item.closed_at = now
    session.flush()
    beyond = select(InboxChoice.item_id).order_by(InboxChoice.closed_at.desc(), InboxChoice.item_id.desc())
    session.execute(delete(InboxChoice).where(InboxChoice.item_id.in_(beyond.offset(MAX_CHOICES))))


def closed_recently(session: Session, item_id: int, now: datetime) -> InboxRecord | None:
    """A removed item that can still come back: closed less than an hour ago."""
    item = session.get(InboxRecord, item_id)
    if item is None or item.state != InboxState.REMOVED or item.closed_at <= now - KEPT_FOR:
        return None
    return item


def forget_choice(session: Session, item: InboxRecord) -> None:
    """The item comes back: it is closed no more, and its row of the memory goes."""
    item.closed_at = None
    session.execute(delete(InboxChoice).where(InboxChoice.item_id == item.id))


def delete_old(session: Session, now: datetime) -> None:
    """The items removed an hour ago or longer are deleted for good; their rows of the memory stay."""
    session.execute(
        delete(InboxRecord).where(InboxRecord.state == InboxState.REMOVED, InboxRecord.closed_at <= now - KEPT_FOR)
    )
