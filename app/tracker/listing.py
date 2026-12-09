"""What the owner reads of the list: its rows, the numbers of the whole list and the card of a title. The part of a card
that depends on the kind (a film's dates, the seasons, a game's platforms, prices, expansions and sequels) is given by the
poller of the kind, and so are the mark of a row (a game's discount) and the word after its name (an expansion). The card
also carries the title's id in its kind's own source (`SourceRef`), for the link to its page on the web, and the moment
of its status (`status_since`), for the status note.

A row of the list also says whether the title is out (`released`, by the rule of its card: `Poller.list_releases`) and
names its next release — the first piece the Лента has of it (`Poller.feed`), worded by `list_releases` (`when`,
`when_rough`); «По выходу» orders by them (spec 9.2c · 4, section 4). The zone, the break between parts and today are read
once per asking, and every kind is asked once: the reads do not grow with the titles."""

import asyncio
from collections.abc import Callable, Collection
from datetime import datetime, timezone
from fractions import Fraction
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from app.tracker import list_releases, scores
from app.tracker import sequel_events, storage
from app.tracker.cards import SequelsView, SourceRef, TitleCard, sequel_view
from app.tracker.genres import chosen_key as chosen_genre_key
from app.tracker.genres import keys_of as genre_keys
from app.tracker.genres import merge as merge_genres
from app.tracker.text import by_name
from app.tracker.text import key as text_key
from app.tracker.context import CoreContext
from app.tracker.feed_rows import FeedBasis, FeedTitle, Piece
from app.tracker.list_releases import Released
from app.tracker.models import ARCHIVE_STATUSES, SeasonRecord, SourceSnapshot, Title, TitleKind, TitleStatus
from app.tracker.moment_words import local_moment
from app.tracker.results import ListOrder, Overview, TitleSummary
from app.tracker.settings_store import SettingsStore

if TYPE_CHECKING:
    from app.tracker.pollers.base import Poller
    from app.tracker.polling import Pollers


def _exact(view: scores.ScoreView | None) -> int | Fraction | None:
    """The exact value that orders the rows by score: the own score, else the exact average; None: none shown."""
    if view is None:
        return None
    return view.own if view.own is not None else view.average


class Listing:
    def __init__(self, ctx: CoreContext, settings: SettingsStore, pollers: "Pollers") -> None:
        self.ctx = ctx
        self.settings = settings
        self.pollers = pollers

    async def list_titles(
        self,
        kind: TitleKind | None = None,
        statuses: Collection[TitleStatus] | None = None,
        order: ListOrder | None = None,
        query: str | None = None,
        genre: str | None = None,
    ) -> list[TitleSummary]:
        """The rows of the list. `kind` None: every kind; `statuses` None: every status (an empty set: no row); `query`:
        a part of the name or of the original name (case and «ё» do not matter; empty: no search); `genre`: a merged
        genre as `genres` names it. Without an `order` the titles come as they were added, the first one first (the
        bot's list)."""
        return await asyncio.to_thread(self._list_titles, kind, statuses, order, query, genre)

    async def genres(self, kind: TitleKind | None = None, statuses: Collection[TitleStatus] | None = None) -> list[str]:
        """The merged genres of the titles under these filters, by name in alphabetical order."""
        return await asyncio.to_thread(self._genres, kind, statuses)

    @staticmethod
    def _select(kind: TitleKind | None, statuses: Collection[TitleStatus] | None):
        query = select(Title)
        if kind is not None:
            query = query.where(Title.kind == kind)
        if statuses is not None:
            query = query.where(Title.status.in_(list(statuses)))
        return query

    def _genres(self, kind: TitleKind | None, statuses: Collection[TitleStatus] | None) -> list[str]:
        with self.ctx.session_factory() as session:
            lists = list(session.scalars(self._select(kind, statuses).with_only_columns(Title.genres)))
        return merge_genres(lists)

    def _list_titles(
        self,
        kind: TitleKind | None,
        statuses: Collection[TitleStatus] | None,
        order: ListOrder | None,
        query: str | None,
        genre: str | None,
    ) -> list[TitleSummary]:
        selected = self._select(kind, statuses)
        if order == ListOrder.ADDED:
            selected = selected.order_by(Title.added_at.desc(), Title.id.desc())
        else:
            selected = selected.order_by(Title.id)
        with self.ctx.session_factory() as session:
            titles = list(session.scalars(selected))
            titles = self._matching(titles, query, genre)
            views = self._scores(session, titles)  # one reading for every row, not one for each title
            marks = self._of_kinds(titles, lambda poller, own: poller.list_marks(session, own))
            tags = self._of_kinds(titles, lambda poller, own: poller.list_tags(session, own))
            tz = self.settings.time_zone(session)  # read here, where it is needed (coding standard 2)
            now = self.ctx.now()
            basis = FeedBasis(tz, self.settings.part_gap(session), local_moment(now, tz).date())
            released: dict[int, Released] = self._of_kinds(
                titles, lambda poller, own: poller.list_releases(session, own, basis)
            )
            upcoming = self._upcoming(session, titles, basis, now)
        if order == ListOrder.NAME:
            titles.sort(key=lambda t: by_name(t.name, t.id))
        elif order == ListOrder.ARCHIVED:
            titles.sort(key=lambda t: (t.status_changed_at, t.id), reverse=True)
        elif order == ListOrder.SCORE:
            titles.sort(key=lambda t: (t.status_changed_at, t.id), reverse=True)  # the order of the same scores
            scored = sorted((t for t in titles if _exact(views[t.id]) is not None), key=lambda t: _exact(views[t.id]), reverse=True)
            titles = scored + [t for t in titles if _exact(views[t.id]) is None]
        elif order == ListOrder.RELEASE:
            last = {t.id: released.get(t.id, list_releases.NOT_RELEASED).last_day for t in titles}
            titles.sort(key=lambda t: list_releases.release_key(upcoming.get(t.id), last[t.id], t.name, t.id))
        summaries = []
        for t in titles:
            when, rough = list_releases.pill(upcoming.get(t.id), basis.today)
            summaries.append(TitleSummary(
                t.id, t.kind, t.name, t.year, t.status, t.poster_path,
                views[t.id].shown if views[t.id] else None, bool(views[t.id] and views[t.id].by_seasons),
                marks.get(t.id, ""), tags.get(t.id, ""),
                released=released.get(t.id, list_releases.NOT_RELEASED).out, when=when, when_rough=rough,
            ))
        return summaries

    def _upcoming(self, session, titles: list[Title], basis: FeedBasis, now: datetime) -> dict[int, Piece]:
        """The next release of each listed title that is not in the archive: its first piece of the Лента. The poller of
        each kind cuts the pieces once, for all its titles (`Poller.feed`); a title in the archive has none, as in the
        Лента. `now`: naive UTC."""
        shown: dict[TitleKind, dict[int, FeedTitle]] = {}
        for t in titles:
            if t.status not in ARCHIVE_STATUSES:
                shown.setdefault(t.kind, {})[t.id] = FeedTitle(t.id, t.kind, t.name, t.poster_path)
        pieces: list[Piece] = []
        for kind, of_kind in shown.items():
            pieces += self.pollers.reader_of(kind).feed(session, of_kind, basis, now).pieces
        return list_releases.next_releases(pieces)

    @staticmethod
    def _matching(titles: list[Title], query: str | None, genre: str | None) -> list[Title]:
        needle = text_key(query.strip()) if query else ""
        wanted = chosen_genre_key(genre) if genre else ""
        if needle:
            titles = [t for t in titles if needle in text_key(t.name) or needle in text_key(t.original_name or "")]
        if wanted:
            titles = [t for t in titles if wanted in genre_keys(t.genres)]
        return titles

    def _of_kinds[Said](
        self, titles: list[Title], ask: Callable[["Poller", list[Title]], dict[int, Said]]
    ) -> dict[int, Said]:
        """What the poller of each kind among the titles says of its rows (`ask`: its `list_marks`, the marks at the right,
        its `list_tags`, the words after the name, or its `list_releases`, whether each is out), one asking per kind."""
        said: dict[int, Said] = {}
        for kind in {t.kind for t in titles}:
            said.update(ask(self.pollers.reader_of(kind), [t for t in titles if t.kind == kind]))
        return said

    @staticmethod
    def _scores(session, titles: list[Title]) -> dict[int, scores.ScoreView | None]:
        """The score each title shows, from one reading of the seasons of all of them."""
        seasons: dict[int, list[tuple[bool, int | None]]] = {}
        rows = session.execute(
            select(SeasonRecord.title_id, SeasonRecord.watched, SeasonRecord.score).where(
                SeasonRecord.title_id.in_([t.id for t in titles])
            )
        )
        for title_id, watched, score in rows:
            seasons.setdefault(title_id, []).append((watched, score))
        return {t.id: scores.visible(t, seasons.get(t.id, [])) for t in titles}

    async def overview(self) -> Overview:
        return await asyncio.to_thread(self._overview)

    def _overview(self) -> Overview:
        with self.ctx.session_factory() as session:
            count = session.scalar(select(func.count(Title.id))) or 0
            # only a successful check writes `observed_at`, so a failed one does not move it. The empty state «Посмотрел»
            # stores for the sequel check before its source has answered (`Sequels.checked`) is no check (KI-10)
            last = session.scalar(
                select(func.max(SourceSnapshot.observed_at)).where(func.json(SourceSnapshot.state) != "{}")
            )
            tz = self.settings.time_zone(session)  # read here, where it is needed (coding standard 2)
        local = last.replace(tzinfo=timezone.utc).astimezone(tz) if last is not None else None
        return Overview(count, local)

    async def title_card(self, title_id: int) -> TitleCard | None:
        return await asyncio.to_thread(self._title_card, title_id)

    def _title_card(self, title_id: int) -> TitleCard | None:
        with self.ctx.session_factory() as session:
            title = session.get(Title, title_id)
            if title is None:
                return None
            part = self.pollers.reader_of(title.kind).card_part(session, title)
            return TitleCard(
                id=title.id,
                kind=title.kind,
                name=title.name,
                original_name=title.original_name,
                year=title.year,
                genres=list(title.genres),
                status=title.status,
                poster_path=title.poster_path,
                overview=title.overview or "",
                sequels=self._sequels(session, title),
                score=self._scores(session, [title])[title.id],
                source=self._source(session, title, part.source_url),
                status_since=title.status_changed_at,
                **part.fields(),
            )

    def _source(self, session, title: Title, url: str) -> SourceRef | None:
        """The title's id in its kind's own source and the page that source gave (`url`, may be empty); None — the core has
        no source for the kind or the title no id there."""
        key = self.pollers.source_key_of(title.kind)
        external_id = storage.own_id(session, title.id, key) if key is not None else None
        return SourceRef(key, external_id, url) if key is not None and external_id is not None else None

    def _sequels(self, session, title: Title) -> SequelsView | None:
        """The sequels of a watched title whose sequel check is on (a movie), with the ones the list already has."""
        key = self.pollers.sequel_key_of(title.kind)
        snapshot = storage.sequel_snapshot(session, title.id, key) if title.status == TitleStatus.WATCHED else None
        if snapshot is None:
            return None
        sequels = sequel_events.Sequels.from_state(snapshot.state)
        listed = self.pollers.of(title.kind).known_ids(session, (part.id for part in sequels.parts))
        return sequel_view(sequels, sequels.checked, listed)
