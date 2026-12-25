"""Delivery: sending what the queue holds to the owner, one message or one summary, and noting every attempt.

The rules (what goes out now, what waits, how a summary reads) are the pure functions of `delivery`; this module reads
the queue, sends through the sender and records what happened. A message that got old before it could go out (its
`expires_at` has come) leaves the queue unsent; its event stays. «Посмотрел» goes only under an event of a film that is
out at the moment of the pass (`Pollers.released`, asked once for the titles of the queue). The messages of their own of
a pass wait together for their trailers before the first one goes (`Trailers.for_events`, 3 s at most); a summary has none.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Any, NamedTuple

from sqlalchemy import delete, select

from app.tracker import delivery, login_events, price_events
from app.tracker.actions import (
    CARD, FOLDED_STEAM_LABEL, FOLLOW, META, STEAM, WATCHED, Action, event_actions, steam_action,
    video_actions, wishlist_actions,
)
from app.tracker.context import CoreContext, naive_utc
from app.tracker.event_words import worded
from app.tracker.models import DeliveryItem, DeliveryStatus, Event, Title
from app.tracker.results import DeliveryReport, SummaryResult
from app.tracker.settings_store import SettingsStore
from app.tracker.videos import reviews_search
from app.utils.secrets_mask import mask_secrets

if TYPE_CHECKING:
    from app.tracker.polling import Pollers
    from app.tracker.trailers import Trailers

MAX_SUMMARY_BUTTONS = 10  # buttons of the events inside a summary; «Следить» is shown whatever the limit
BUTTON_NAME_LIMIT = 30


class QueuedTitle(NamedTuple):
    """What the buttons need of a title of the queue: its name, and whether it is out at the moment of the pass."""

    name: str = ""
    released: bool = False


NO_TITLE = QueuedTitle()  # an event without a title, or its title is gone: not out


class DeliveryService:
    def __init__(self, ctx: CoreContext, settings: SettingsStore, pollers: "Pollers", trailers: "Trailers") -> None:
        self.ctx = ctx
        self.settings = settings
        self.pollers = pollers
        self.trailers = trailers

    async def deliver_pending(
        self, *, now: datetime | None = None, only: frozenset[int] | None = None, force: bool = False
    ) -> DeliveryReport:
        """Send what the delivery rules let out at this moment. A failed send stays queued; the rest still go out.

        Events that arrived while the bot had to be silent wait and go out in one summary. `force` sends everything
        one by one regardless of the rules; `only` limits the pass to these event ids; `now` stands in for the clock."""
        report = DeliveryReport()
        async with self.ctx.delivery_lock:
            moment = naive_utc(now or self.ctx.clock())
            rules, pending, titles = await asyncio.to_thread(self._load_queue, only, moment)
            if force:
                single, summary = pending, []
            else:
                single, summary = rules.due(pending, moment)
            # episodes are folded only inside a summary, discounts only outside it; failures of one source and reason
            # and the platforms of a game are folded everywhere
            units = delivery.fold(single, episodes=False, discounts=True)
            trailers = await self._trailers_of(units)
            for unit, trailer in zip(units, trailers):
                await self._send(unit.members, unit.text, _unit_actions(unit, titles, trailer), report)
            if summary:
                await self._send_summary(summary, moment, rules, report, titles)
        self.ctx.hour_log.add_delivery(report)
        return report

    async def _trailers_of(self, units: Sequence[delivery.Unit]) -> list[str]:
        """The address of «Трейлер» of each unit by the event whose buttons it shows; empty — no such button."""
        found = iter(await self.trailers.for_events([unit.lead for unit in units if unit.lead is not None]))
        return [next(found) if unit.lead is not None else "" for unit in units]

    async def summary_now(self) -> SummaryResult:
        """«Сводка сейчас»: everything waiting goes out in one summary at once, whatever the hour, and is marked delivered.
        What stands apart (a login report, the games added from the Steam wishlist) is no part of it: it goes out first
        as messages of its own (`delivery.stands_apart`)."""
        report = DeliveryReport()
        async with self.ctx.delivery_lock:
            moment = self.ctx.now()
            rules, pending, titles = await asyncio.to_thread(self._load_queue, None, moment)
            apart = [p for p in pending if delivery.stands_apart(p)]
            rest = [p for p in pending if not delivery.stands_apart(p)]
            for unit in delivery.fold(apart, episodes=False):
                await self._send(unit.members, unit.text, _unit_actions(unit, titles), report)
            if rest:
                await self._send_summary(rest, moment, rules, report, titles)
        self.ctx.hour_log.add_delivery(report)
        return SummaryResult(events=len(pending), delivered=bool(pending) and report.failed == 0)

    async def all_delivered(self, event_ids: frozenset[int]) -> bool:
        """Every one of these events has its queue entry, and each entry is delivered."""
        return await asyncio.to_thread(self._all_delivered, event_ids)

    def _all_delivered(self, event_ids: frozenset[int]) -> bool:
        with self.ctx.session_factory() as session:
            items = session.scalars(select(DeliveryItem).where(DeliveryItem.event_id.in_(event_ids))).all()
            return len(items) == len(event_ids) and all(item.status == DeliveryStatus.DELIVERED for item in items)

    def _load_queue(
        self, only: frozenset[int] | None, moment: datetime
    ) -> tuple[delivery.DeliveryRules, list[delivery.Pending], dict[int, QueuedTitle]]:
        """The rules, what waits in the queue and is not old at `moment`, and its titles as they are then. The old entries
        leave the queue here: neither a message, nor a summary, nor «Сводка сейчас» sends them."""
        rules, pending, titles = self._read_queue(only, moment)
        old = [p.item_id for p in pending if delivery.expired(p, moment)]
        if old:
            logging.info("queue items %s are old (the discount is over), they leave the queue unsent", old)
            with self.ctx.write_session() as session:
                session.execute(
                    delete(DeliveryItem).where(DeliveryItem.id.in_(old), DeliveryItem.status == DeliveryStatus.PENDING)
                )
                session.commit()
        return rules, [p for p in pending if p.item_id not in old], titles

    def _read_queue(
        self, only: frozenset[int] | None, moment: datetime
    ) -> tuple[delivery.DeliveryRules, list[delivery.Pending], dict[int, QueuedTitle]]:
        with self.ctx.session_factory() as session:
            rules = self.settings.rules(session)
            query = (
                select(DeliveryItem.id, DeliveryItem.created_at, Event)
                .join(Event, Event.id == DeliveryItem.event_id)
                .where(DeliveryItem.status == DeliveryStatus.PENDING)
                .order_by(DeliveryItem.id)
            )
            if only is not None:
                query = query.where(Event.id.in_(only))
            pending = [
                delivery.Pending(
                    item_id, event.id, event.type, event.title_id, _message_text(event, words, rules, moment), words, created
                )
                for item_id, created, event in session.execute(query)
                for words in (worded(event.payload),)  # in the language of now, whenever the event was found
            ]
            ids = {p.title_id for p in pending if p.title_id is not None}
            titles = session.scalars(select(Title).where(Title.id.in_(ids))).all() if ids else []
            released = self.pollers.released(session, titles, moment)
            return rules, pending, {t.id: QueuedTitle(t.name, released[t.id]) for t in titles}

    async def _send_summary(
        self,
        pending: list[delivery.Pending],
        moment: datetime,
        rules: delivery.DeliveryRules,
        report: DeliveryReport,
        titles: dict[int, QueuedTitle],
    ) -> None:
        units = delivery.fold(pending, episodes=True)
        for text, held in delivery.summary_messages(units, moment, rules):
            members = tuple(m for unit in held for m in unit.members)
            await self._send(members, text, self._summary_actions(held, titles), report)

    @staticmethod
    def _summary_actions(units: list[delivery.Unit], titles: dict[int, QueuedTitle]) -> list[Action]:
        """The buttons of the events inside a summary, each saying which title it is for."""
        actions: list[Action] = []
        shown: set[tuple[str, int]] = set()  # one button per action and title, however many events of it the summary holds
        for unit in units:
            lead = unit.lead
            if lead is None:
                continue
            about = titles.get(lead.title_id, NO_TITLE)
            title = _button_name(about.name)
            announced = lead.data.get("sequel_title") or title  # «Следить» is never cut, its name too (spec 6.5)
            for action in event_actions(
                lead.type, lead.event_id, lead.title_id, _button_data(unit), released=about.released
            ):
                if (action.name, action.arg) in shown:
                    continue
                shown.add((action.name, action.arg))
                name = announced if action.name == FOLLOW else title  # «Следить» names the announced game, the rest the event's title
                actions.append(replace(action, label=f"{action.label}: {name}") if name else action)
        # «Следить» is never cut: a sequel announcement has no card or list entry to follow from. The rest fill
        # what is left of the limit, «Посмотрел», then «Открыть в Steam», then «Открыть в магазине Meta», then
        # «Карточка», and are reached from «Мои тайтлы» if cut.
        follow = [a for a in actions if a.name == FOLLOW]
        rest = [a for name in (WATCHED, STEAM, META, CARD) for a in actions if a.name == name]
        return follow + rest[: max(0, MAX_SUMMARY_BUTTONS - len(follow))]

    async def finish_sends(self, timeout: float) -> bool:
        """Wait up to `timeout` seconds for the sends running now; True when none is left. The stop calls it before
        the session to Telegram closes."""
        running = set(self.ctx.sends)
        if not running:
            return True
        _, left = await asyncio.wait(running, timeout=timeout)
        for _ in left:
            logging.warning("остановка: отправка не закончилась за %g с — сообщение может прийти ещё раз", timeout)
        return not left

    async def _send(
        self, members: Sequence[delivery.Pending], message: str, actions: Sequence[Action], report: DeliveryReport
    ) -> None:
        """Send one message that settles all `members`; they are marked delivered only if the send succeeded.

        The send and the record of its outcome are one unit a cancel does not cut (KI-5): a task of its own, kept in
        `CoreContext.sends`. A cancel of the caller waits for its unit to end (the delivery lock still held, so no
        other pass reads its entries as pending), then goes on as a cancel: no further unit of the pass starts."""
        unit = asyncio.create_task(self._send_and_record([m.item_id for m in members], message, actions))
        self.ctx.sends.add(unit)
        unit.add_done_callback(self.ctx.sends.discard)
        try:
            delivered = await asyncio.shield(unit)
        except asyncio.CancelledError:
            await asyncio.wait({unit})
            raise
        if delivered:
            report.delivered += len(members)
        else:
            report.failed += len(members)

    async def _send_and_record(self, item_ids: list[int], message: str, actions: Sequence[Action]) -> bool:
        """The unit of `_send`: True when the send succeeded."""
        error: Exception | None = None
        try:
            await self.ctx.sender.send(message, actions)
        except Exception as exc:  # the sender is a network client: any failure means "try again later"
            error = exc
            logging.warning("delivery of queue items %s failed: %s", item_ids, repr(exc))
        await asyncio.to_thread(self._record_attempts, item_ids, error)
        return error is None

    def _record_attempts(self, item_ids: Sequence[int], error: Exception | None) -> None:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            for item_id in item_ids:
                item = session.get(DeliveryItem, item_id)
                if item is None:  # its title was deleted while the message was on its way: the entry is gone with it
                    continue
                item.attempts += 1
                if error is None:
                    item.status = DeliveryStatus.DELIVERED
                    item.last_error = None
                    item.delivered_at = now
                else:
                    item.last_error = mask_secrets(repr(error))[:500]
            session.commit()


def _message_text(event: Event, payload: dict[str, Any], rules: delivery.DeliveryRules, moment: datetime) -> str:
    """The text of a queued event as it goes out at `moment`; `payload`: its own, in the language of now. A login report is worded now, on the clock of the send in
    the zone of Settings; one that cannot be worded goes out as its type, like any event without a text."""
    if event.type not in login_events.TYPES:
        return delivery.format_event(event.type, payload)
    try:
        happened = login_events.moment_of(payload)
        local = rules.local(happened) if happened is not None else None
        return login_events.queued_text(event.type, payload, local, rules.local(moment))
    except (ValueError, TypeError) as exc:  # a moment that is no text is a TypeError: it must not stop the whole pass
        logging.warning("event %s cannot be worded, its type is sent: %r", event.id, exc)
        return event.type


def _button_name(name: str) -> str:
    """A title's name on a button, cut to `BUTTON_NAME_LIMIT`."""
    return name[: BUTTON_NAME_LIMIT - 1] + "…" if len(name) > BUTTON_NAME_LIMIT else name


def _unit_actions(unit: delivery.Unit, titles: dict[int, QueuedTitle], trailer: str = "") -> list[Action]:
    """The buttons of a message of its own: of its lead, with «Трейлер» (`trailer`, its address) and «Обзоры» before the
    links to the stores; folded discounts have a link to Steam a game, in the order of their lines, up to
    `MAX_SUMMARY_BUTTONS`, and no card; folded games of the Steam wishlist have a row a game."""
    if unit.discounts:
        games = price_events.steam_ids(m.data for m in unit.members)[:MAX_SUMMARY_BUTTONS]
        return [steam_action(steam_id, f"{FOLDED_STEAM_LABEL}: {_button_name(name)}") for name, steam_id in games]
    if unit.new_games:
        return wishlist_actions([(m.title_id, _button_name(m.data["name"])) for m in unit.members])
    item = unit.lead
    if item is None:
        return []
    about = titles.get(item.title_id, NO_TITLE)
    actions = event_actions(item.type, item.event_id, item.title_id, _button_data(unit), released=about.released)
    stores = next((place for place, action in enumerate(actions) if action.url is not None), len(actions))
    return [*actions[:stores], *video_actions(item.type, trailer, reviews_search(about.name)), *actions[stores:]]


def _button_data(unit: delivery.Unit) -> dict[str, Any]:
    """The payload the buttons of a unit with a lead are made from: the lead's, with the Meta store address of any
    member (a game folded over several platforms is led by the first of them, ПК, which has none)."""
    meta_url = next((m.data["meta_url"] for m in unit.members if m.data.get("meta_url")), None)
    return {**unit.lead.data, "meta_url": meta_url} if meta_url else unit.lead.data
