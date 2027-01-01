"""What every kind of title does when it is added and when it is polled: one object per kind, one set of actions.

`snapshot_to_add`, `first_seasons` and `first_check` say what a new title starts with, `store_extras` keeps what only this kind has, `before_delete` remembers what must outlive a deleted title,
`known_ids` and `snapshot_ids` tell a title already in the list by the ids of the source, and `apply` compares a fresh
snapshot with the stored one, queues the events and stores the new state; `after_marks` applies, in the write session
of a press of the owner, what the press ends of the checks of the kind (a game: its price check); `end_of_pass` checks what is looked at for all
the titles of the kind at once, after the pass over the titles (the Steam prices of the games, their expansions and sequels and
Russian in them). What the owner reads is
asked of the poller too: `feed` cuts what comes out of all the titles of the kind and what came out in the days of
«Недавно» (the Feed keeps what came out before a title's baseline), `card_part` gives what a card
holds that depends on the kind, `preview_part` what the look («Просмотр») of a suggestion shows that depends on it (from
the snapshot of an add, nothing stored), `list_releases` whether the titles of the list are out (by the card's own rule) and
the day of their last release, `list_marks` the marks of the rows of the list and `list_tags` the words after their
names, `trailer_ids` the ids a trailer is asked by (an anime: those of the parts of the season), `texts_asks` what the
texts of titles are asked by after a change of the language,
`export_extras` the fields the JSON export adds to the titles of the kind; `offers_follow_ups` says whether the kind announces titles to follow. The core never asks «which kind is it?»: it asks the poller of the kind (the table is in `polling`).
"""

import logging
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Select, select

from app.tracker import seasons as season_logic
from app.tracker.asked_texts import TextsAsk
from app.tracker.cards import CardPart
from app.tracker.context import PRIMARY_ROLE, CoreContext
from app.tracker.event_words import payload_of
from app.tracker.feed_released import FeedParts
from app.tracker.feed_rows import FeedBasis, FeedTitle
from app.tracker.list_releases import NOT_RELEASED, Released
from app.tracker.models import ARCHIVE_STATUSES, ExternalId, SeasonRecord, Title, TitleKind, TitleStatus
from app.tracker.results import PreviewPart

# The seasons of many titles, title → its seasons in order (`Poller.read_seasons`)
type Seasons = Mapping[int, Sequence[season_logic.Season]]

if TYPE_CHECKING:
    from app.tracker.queue import EventQueue
    from app.tracker.settings_store import SettingsStore


@dataclass(frozen=True)
class DueTitle:
    id: int
    kind: TitleKind
    name: str
    external_id: str
    snapshot_source: str  # which of the title's snapshots is due: its release source or its sequel source
    sequels: bool  # True: an archived movie, checked only for sequels
    # True: the first check of the own source since «Вернуть в список»; what it finds is the baseline, except the facts
    # that happened after `restored_at` (KI-23)
    baseline: bool = False
    restored_at: datetime | None = None  # naive UTC: when the owner last brought the title back from the archive
    # set: the check runs only while the title's status is one of these (the Russian checks: «Хочу», «В процессе»;
    # their snapshots stay after the game leaves them, spec 3.2 of stage 9.1b)
    statuses: tuple[TitleStatus, ...] | None = None


class Poller:
    """`source`: the kind's own release source, None — the core has none (the poller still serves what the owner
    reads). The sources only a kind has (the Steam prices of a game) go to its own poller (`polling.Pollers`)."""

    def __init__(
        self,
        kind: TitleKind,
        source: Any,
        ctx: CoreContext,
        settings: "SettingsStore",
        queue: "EventQueue",
    ) -> None:
        self.kind = kind
        self.source = source
        self.ctx = ctx
        self.settings = settings
        self.queue = queue

    # --- adding a title ---

    async def snapshot_to_add(self, external_id: str) -> Any:
        """The snapshot a new title is made of; None when the source has nothing at this id. Most kinds take the one of
        the polling; a game asks Steam for its texts too, only here (spec 4.4 of part 6.1)."""
        return await self.source.snapshot(external_id)

    def first_seasons(self, snapshot: Any, now: datetime) -> Sequence[season_logic.Season]:
        """The seasons to store with a new title."""
        return ()

    def first_check(
        self, session, seasons: Sequence[season_logic.Season], state: dict[str, Any], now: datetime
    ) -> datetime | None:
        """When the first poll is due; the snapshot taken at adding is the baseline it compares against. `session` is the
        write session of adding: what the rule reads of the settings (a game: the country of the stores) is read there."""
        raise NotImplementedError

    def store_extras(self, session, title_id: int, records: dict[int, SeasonRecord], snapshot: Any) -> None:
        """What only this kind keeps beside the seasons (an anime's source entries and franchise films; a
        game: its platforms, and that it is in the list for the Steam wishlist)."""

    def before_delete(self, session, title_id: int) -> None:
        """In the write session that deletes the title, before it goes: what the kind remembers of a deleted title outside
        its rows (a game: that the Steam wishlist must not bring it back). Nothing for most kinds."""

    # --- knowing a title again ---

    def known_ids(self, session, ids: Iterable[str]) -> dict[str, int]:
        """Which of these ids of the source name a title of this kind that is in the list: id → the title's number, in
        one read. An id that names two titles (the source joined two chains) gives the smaller number. A kind the core
        has no source for knows none (KI-100): whose ids they are is the source's to say."""
        wanted = set(ids)
        if not wanted or self.source is None:
            return {}
        found: dict[str, int] = {}
        for external_id, title_id in session.execute(self._known(wanted)):
            found[external_id] = min(title_id, found.get(external_id, title_id))
        return found

    def _known(self, wanted: set[str]) -> Select:
        """(id, title) pairs of the titles these ids name. A movie and a series are known by their own id."""
        return select(ExternalId.external_id, ExternalId.title_id).where(
            ExternalId.source == self.source.source_key,
            ExternalId.role == PRIMARY_ROLE,
            ExternalId.external_id.in_(wanted),
        )

    def snapshot_ids(self, snapshot: Any) -> set[str]:
        """Every id of the source a fresh snapshot names: a title known by any of them is the title of the snapshot."""
        return {snapshot.external_id}

    # --- what the owner reads ---

    def _active(self) -> Select:
        """The numbers of the titles of this kind that are not in the archive: whose dates the feed shows."""
        return select(Title.id).where(Title.kind == self.kind, Title.status.not_in(ARCHIVE_STATUSES))

    def read_seasons(self, session, titles: Sequence[Title]) -> Seasons | None:
        """What both `feed` and `list_releases` read of these titles (all of this kind), for one asking of the two
        (`Listing`: the Список): the seasons of a series or an anime. None — the kind has no seasons, or nothing that both
        read."""
        return None

    def feed(
        self, session, shown: Mapping[int, FeedTitle], basis: FeedBasis, now: datetime, seasons: Seasons | None = None
    ) -> FeedParts:
        """What comes out from `basis.today` on (`pieces`) and what the schedule says came out by `now` (naive UTC) in
        the days of «Недавно» (`outs`; the Feed keeps what came out before a title's baseline and is not in the log), of
        all the titles of this kind that are not in the archive (`shown`: how their rows show them), in a number of reads
        that does not grow with the number of titles — one read for both. Nothing for a kind without dates. `seasons`:
        what `read_seasons` gave, of these titles and maybe of others; None — read here."""
        return FeedParts()

    def card_part(self, session, title: Title) -> CardPart:
        """What the card of the title holds that depends on its kind."""
        return CardPart()

    def preview_part(self, session, snapshot: Any, today: date) -> PreviewPart:
        """What the look of a suggestion shows that depends on the kind, from the snapshot of an add (`snapshot_to_add`)
        on the owner's `today`; `session` reads the settings the part needs (a game: the country of the stores) and
        nothing is written. None of it for a kind without dates."""
        return PreviewPart()

    def export_extras(self, session, title_ids: Collection[int]) -> dict[int, dict[str, Any]]:
        """The fields the JSON export adds to the objects of these titles (all of this kind), title → fields, in a number
        of reads that does not grow with the number of titles (a game: `expansion_of`); a title with none is left out."""
        return {}

    def list_releases(
        self, session, titles: Sequence[Title], basis: FeedBasis, seasons: Seasons | None = None
    ) -> dict[int, Released]:
        """For these titles (all of this kind, in the archive too): whether each is out — exactly when its card is
        `released` (one function per kind serves both) — and the day of its last release by `basis.today`, in a number
        of reads that does not grow with the number of titles. A kind without dates: not out, no day. `seasons`: what
        `read_seasons` gave, of these titles; None — read here."""
        return {title.id: NOT_RELEASED for title in titles}

    def trailer_ids(self, session, own_id: str, season_id: int | None, part: int | None = None) -> tuple[str, ...]:
        """What the source is asked by for the trailer of a title of this kind (`trailers`): its own id there. `season_id`:
        the record of the season the trailer is of; None — a kind without seasons, or none is known. `part`: the number
        of the one part of the season it is of (an anime, whose parts have entries of their own); None — all of it."""
        return (own_id,)

    def texts_asks(self, session, titles: Sequence[Title], own_ids: Mapping[int, str]) -> list[TextsAsk]:
        """What the source is asked by for the texts of these titles (all of this kind, `own_ids`: title → its id in the
        source), in their order and in a number of reads that does not grow with them."""
        return [TextsAsk(title.id, own_ids[title.id]) for title in titles]

    @staticmethod
    def _ids_of(titles: Sequence[Title]) -> Select:
        """The numbers of these titles as a select, for the readers of many titles at once (`storage.own_states_of`)."""
        return select(Title.id).where(Title.id.in_([title.id for title in titles]))

    def list_marks(self, session, titles: Sequence[Title]) -> dict[int, str]:
        """The marks at the right of the rows of these titles (all of this kind), title → text; a title with none is
        left out. Read in a number of reads that does not grow with the number of titles (a game: its Steam discount)."""
        return {}

    def list_wishable(self, session, titles: Sequence[Title]) -> set[int]:
        """Which of these titles (all of this kind) «can be wished» in Steam (spec 7 of stage 6.6): the rows of the filter
        «Нет в вишлисте Steam», the same as the cards with «В желаемое Steam», in a number of reads that does not grow
        with the number of titles. Only a game can be."""
        return set()

    def list_tags(self, session, titles: Sequence[Title]) -> dict[int, str]:
        """The words after the name of the rows of these titles (all of this kind), title → text; a title with none is
        left out. Read in a number of reads that does not grow with the number of titles (a game: «дополнение»)."""
        return {}

    @property
    def offers_follow_ups(self) -> bool:
        """Whether titles of this kind announce titles to follow (a game: its expansions and the games of its series,
        while the core has the source of that check). A kind with a sequel source offers them too, by `Pollers.follows`."""
        return False

    # --- a press of the owner ---

    def after_marks(self, session, title_ids: Collection[int] | None) -> None:
        """In the write session of a press that can end a check of the titles `title_ids` (None — every title of the
        kind: a save of Settings): what the press ends goes at once, by the same rule the check reconciles by (a game:
        the price snapshots of the games no longer for prices, spec 3.1 of stage 9.1b). Nothing for most kinds."""

    # --- polling a title ---

    def apply(self, due: DueTitle, snapshot: Any) -> int:
        """Compare the fresh snapshot with the stored one, queue events, store the new state. Returns the events found."""
        raise NotImplementedError

    async def end_of_pass(self) -> list[tuple[DueTitle, Exception]]:
        """The check at the end of a polling pass, of all the titles of the kind at once (a game: its prices, spec 4.2 of
        part 6.2, and its expansions and sequels, spec 5 of stage 6.3); the other kinds have none. Returns the titles that could not be checked, for the «could not check»
        messages of the pass."""
        return []

    def record_all(self, due: DueTitle, events: Iterable[Any], previous_look: datetime | None = None) -> int:
        """Queue the detected events of a title; returns how many were new. An event whose fact an earlier version of
        its key already queued after `previous_look` is not queued again. Each one is queued only while the title is
        still checked by this check (`EventQueue.record`, KI-22). The first check after «Вернуть в список» queues only
        the facts that happened after the return (`happened_at` later than `restored_at`, KI-23): what happened while
        the title was in the archive, and what has no moment, is the baseline, as when it is added."""
        if due.baseline:
            events = [event for event in events if _after_return(event, due.restored_at)]
        found = 0
        for event in events:
            earlier = getattr(event, "earlier_key", None)
            if earlier is not None and previous_look is not None and self.queue.queued_since(earlier, previous_look):
                continue
            if self.queue.record(event.type, payload_of(event), event.dedup_key, title_id=due.id, due=due) is not None:
                found += 1
        if due.baseline:
            logging.info("title %s: first check after return, recorded as the baseline; %d queued", due.id, found)
        return found


def _after_return(event: Any, restored_at: datetime | None) -> bool:
    happened_at = getattr(event, "happened_at", None)
    return happened_at is not None and restored_at is not None and happened_at > restored_at
