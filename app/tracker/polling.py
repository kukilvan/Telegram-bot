"""Polling: the pass over the titles whose check time has come, and the one table that says which poller serves a kind.

A failing source postpones only its own title; the others are still polled. After the titles, the poller of every kind
does its check at the end of the pass (the Steam prices of the games, their expansions and sequels); its failures join the «could not check» messages
of the pass. Database work runs in a worker thread, so a slow disk never freezes the bot. `Pollers.released` is the one
place that says which titles are out («Вышло») to whoever offers or takes a status mark.
"""

import asyncio
import logging
from collections.abc import Collection, Iterable, Mapping
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, false, or_, select

from app.tracker import failures, movie_events
from app.tracker import storage
from app.tracker.checks import POLLED_STATUSES, still_checked
from app.tracker.context import PRIMARY_ROLE, CoreContext
from app.tracker.feed_rows import FeedBasis
from app.tracker.list_releases import NOT_RELEASED
from app.tracker.models import ExternalId, SourceSnapshot, Title, TitleKind, TitleStatus
from app.tracker.moment_words import local_moment
from app.tracker.pollers.anime import AnimePoller
from app.tracker.pollers.base import DueTitle, Poller
from app.tracker.pollers.game import GamePoller
from app.tracker.pollers.movie import MoviePoller
from app.tracker.pollers.sequels import SequelPoller
from app.tracker.pollers.series import SeriesPoller
from app.tracker.queue import EventQueue
from app.tracker.results import PollReport
from app.tracker.settings_store import SettingsStore

# the only place that chooses the poller by the kind of title; a new kind is a new poller here and a row in `kinds`
POLLER_CLASSES: Mapping[TitleKind, type[Poller]] = {
    TitleKind.MOVIE: MoviePoller,
    TitleKind.SERIES: SeriesPoller,
    TitleKind.ANIME: AnimePoller,
    TitleKind.GAME: GamePoller,
}


class Pollers:
    """The pollers of the kinds the core has a source for, and the sequel pollers of the kinds that have a sequel source.
    The sources of the Steam prices, of the follow-up check, of the Steam languages and of ZoG go to the game poller only.
    What the owner reads (the feed, the card) is asked of the poller of any kind, with a source or without: it reads
    only the database."""

    def __init__(
        self,
        ctx: CoreContext,
        settings: SettingsStore,
        queue: EventQueue,
        sources: Mapping[TitleKind, Any],
        sequel_sources: Mapping[TitleKind, Any],
        price_source: Any = None,
        follow_up_source: Any = None,
        language_source: Any = None,
        zog_source: Any = None,
    ) -> None:
        # the owner's zone and break between parts: for `released` and for a reader of the suggestions
        self.settings = settings
        # the sources only one kind has go to the poller of that kind alone
        own_sources: Mapping[TitleKind, Mapping[str, Any]] = {
            TitleKind.GAME: {
                "price_source": price_source, "follow_up_source": follow_up_source, "language_source": language_source,
                "zog_source": zog_source,
            },
        }
        self._every = {
            kind: poller_class(kind, sources.get(kind), ctx, settings, queue, **own_sources.get(kind, {}))
            for kind, poller_class in POLLER_CLASSES.items()
        }
        self._release = {kind: self._every[kind] for kind in sources}
        self._sequels = {
            kind: SequelPoller(kind, source, ctx, settings, queue, release_source=sources.get(kind))
            for kind, source in sequel_sources.items()
        }

    def of(self, kind: TitleKind) -> Poller:
        """The poller of the kind's own release. KeyError when the core has no source for the kind."""
        return self._release[kind]

    def reader_of(self, kind: TitleKind) -> Poller:
        """The poller of the kind for what the owner reads; every kind has one, whether the core has its source or not."""
        return self._every[kind]

    def listed(
        self, session, wanted: Iterable[tuple[TitleKind, str]]
    ) -> dict[tuple[TitleKind, str], tuple[int, TitleStatus]]:
        """Which of these records of the sources (kind, id) are titles of the list: the number and the status of each, in
        a number of reads that does not grow with the records (one per kind, one for the statuses)."""
        ids: dict[TitleKind, set[str]] = {}
        for kind, external_id in wanted:
            ids.setdefault(kind, set()).add(external_id)
        found = {
            (kind, external_id): title_id
            for kind, numbers in ids.items()
            for external_id, title_id in self.reader_of(kind).known_ids(session, numbers).items()
        }
        if not found:
            return {}
        query = select(Title.id, Title.status).where(Title.id.in_(set(found.values())))
        statuses = {title_id: status for title_id, status in session.execute(query)}
        return {key: (title_id, statuses[title_id]) for key, title_id in found.items() if title_id in statuses}

    def released(self, session, titles: Iterable[Title], now: datetime) -> dict[int, bool]:
        """«Вышло»: whether each of these titles is out, by the rule of its card (`Poller.list_releases`), title → yes or
        no. The one place the Лента, the messages and the status marks ask. `now` (naive UTC) gives the owner's day; an
        episode is out by the clock of the core. The number of reads grows with the kinds, not with the titles. A kind
        whose reading fails is not out, with a warning: a button must not stop a delivery or the Лента."""
        of_kinds: dict[TitleKind, list[Title]] = {}
        for title in titles:
            of_kinds.setdefault(title.kind, []).append(title)
        if not of_kinds:
            return {}
        tz = self.settings.time_zone(session)  # read here, where it is needed (coding standard 2)
        basis = FeedBasis(tz, self.settings.part_gap(session), local_moment(now, tz).date())
        out: dict[int, bool] = {}
        for kind, own in of_kinds.items():
            try:
                releases = self.reader_of(kind).list_releases(session, own, basis)
            except Exception as exc:
                logging.warning("whether the %s titles are out cannot be read: %r", kind.value, exc)
                releases = {}
            out.update({title.id: releases.get(title.id, NOT_RELEASED).out for title in own})
        return out

    def every(self) -> list[Poller]:
        """The poller of every kind, one each: the checks at the end of a pass are asked of them."""
        return list(self._every.values())

    def sequels_of(self, kind: TitleKind) -> SequelPoller | None:
        return self._sequels.get(kind)

    def follows(self, kind: TitleKind) -> bool:
        """Whether titles of this kind announce titles to follow: the kind has a sequel source (a movie), or its poller
        offers follow-ups (a game, while the core has the source of its follow-up check). The one place that says it."""
        return kind in self._sequels or self._every[kind].offers_follow_ups

    def source_key_of(self, kind: TitleKind) -> str | None:
        """The key of the kind's own release source (`tmdb_movie`, `shikimori`, `igdb`…); None — the core has none."""
        poller = self._release.get(kind)
        return poller.source.source_key if poller is not None else None

    def sequel_key_of(self, kind: TitleKind) -> str | None:
        """The key of the snapshot of the kind's sequel check; None — the kind has none. The one place that says which
        snapshot of a title is its sequel check: any other snapshot (the prices of a game) is not."""
        poller = self._sequels.get(kind)
        return poller.source.source_key if poller is not None else None

    def sequel_keys(self) -> list[tuple[TitleKind, str]]:
        """Every (kind, key of its sequel snapshot)."""
        return [(kind, poller.source.source_key) for kind, poller in self._sequels.items()]

    def after_marks(self, session, kind: TitleKind | None = None, title_ids: Collection[int] | None = None) -> None:
        """The press hook, in the write session of the press: the poller of `kind` applies what the press ends of its
        checks of `title_ids` (`Poller.after_marks`); `kind` None — the poller of every kind, for all their titles (the
        save of Settings: «Мои платформы» without PC ends every price check at once)."""
        for poller in self.every() if kind is None else [self._every[kind]]:
            poller.after_marks(session, None if kind is None else title_ids)

    def for_due(self, due: DueTitle) -> Poller:
        return self._sequels[due.kind] if due.sequels else self._release[due.kind]


class Polling:
    def __init__(self, ctx: CoreContext, queue: EventQueue, pollers: Pollers) -> None:
        self.ctx = ctx
        self.queue = queue
        self.pollers = pollers

    async def poll_due(self) -> PollReport:
        """Look at every title whose check time has come and queue the events found."""
        report = PollReport()
        broken: list[tuple[DueTitle, Exception]] = []
        async with self.ctx.poll_lock:
            for due in await asyncio.to_thread(self._due_titles):
                await self._poll_one(due, report, broken)
            for poller in self.pollers.every():
                await self._end_of_pass(poller, report, broken)
            if broken:
                await self._tell_owner_about(broken, report)
            self.ctx.hour_log.add_pass(report)
            self.ctx.hour_log.write_if_due(self.ctx.now())
        return report

    def _due_titles(self) -> list[DueTitle]:
        now = self.ctx.now()
        with self.ctx.session_factory() as session:
            # a title's own source is the one of its primary id; the snapshot of the sequel source of its kind is its
            # sequel check, and any other snapshot is none of this pass's
            own = SourceSnapshot.source == ExternalId.source
            sequel_check = or_(
                false(), *(and_(Title.kind == kind, SourceSnapshot.source == key) for kind, key in self.pollers.sequel_keys())
            )
            # the own source's first check since «Вернуть в список»: the stored look is older than the return
            baseline = and_(own, Title.restored_at.is_not(None), SourceSnapshot.observed_at < Title.restored_at)
            rows = session.execute(
                select(
                    Title.id, Title.kind, Title.name, ExternalId.external_id, SourceSnapshot.source, sequel_check, baseline,
                    Title.restored_at,
                )
                .join(SourceSnapshot, SourceSnapshot.title_id == Title.id)
                .join(
                    ExternalId,
                    (ExternalId.title_id == Title.id) & (ExternalId.role == PRIMARY_ROLE),
                )
                .where(
                    or_(
                        and_(
                            own,
                            Title.kind.in_(tuple(POLLER_CLASSES)),
                            Title.status.in_(POLLED_STATUSES),
                            Title.tracking_enabled.is_(True),
                        ),
                        and_(sequel_check, Title.status == TitleStatus.WATCHED),
                    ),
                    (SourceSnapshot.next_check_at.is_(None)) | (SourceSnapshot.next_check_at <= now),
                )
                .order_by(Title.id)
            )
            return [
                DueTitle(title_id, kind, name, external_id, source, bool(sequels), bool(first_after_return), restored_at)
                for title_id, kind, name, external_id, source, sequels, first_after_return, restored_at in rows
            ]

    async def _poll_one(self, due: DueTitle, report: PollReport, broken: list[tuple[DueTitle, Exception]]) -> None:
        try:
            poller = self.pollers.for_due(due)
            snapshot = await poller.source.snapshot(due.external_id)
            if snapshot is None:
                raise failures.TitleGone(f"{due.kind}:{due.external_id} is no longer known to the source")
            found = await asyncio.to_thread(poller.apply, due, snapshot)
        except Exception as exc:  # one broken title or source must not stop the pass
            if not await asyncio.to_thread(self._still_checked, due):
                # nothing broke: the title was deleted, or its check stopped («Бросил», «Вернуть в список»)
                logging.info("title %s or its check was removed while it was polled", due.id)
                return
            logging.warning("polling title %s failed: %s", due.id, repr(exc))
            report.failed += 1
            broken.append((due, exc))
            try:
                await asyncio.to_thread(self._postpone, due, movie_events.RETRY_AFTER_FAILURE)
            except Exception as postpone_exc:  # even a failed postponement leaves the other titles to the pass
                logging.warning("postponing title %s failed: %s", due.id, repr(postpone_exc))
            return
        report.polled += 1
        report.events += found

    async def _end_of_pass(self, poller: Poller, report: PollReport, broken: list[tuple[DueTitle, Exception]]) -> None:
        try:
            failed = await poller.end_of_pass()
        except Exception:  # a bug in the check must not hide the pass: the titles are checked already
            logging.exception("the check at the end of the pass of the %s titles failed", poller.kind)
            return
        report.failed += len(failed)
        broken += failed

    def _still_checked(self, due: DueTitle) -> bool:
        """Whether the title is still checked by this check (`checks.still_checked`): a failure of a title deleted,
        dropped or brought back meanwhile is no failure."""
        with self.ctx.session_factory() as session:
            return still_checked(session, due)

    async def _tell_owner_about(self, broken: list[tuple[DueTitle, Exception]], report: PollReport) -> None:
        try:
            report.notices = await asyncio.to_thread(self.queue.queue_failure_notices, broken)
        except Exception as exc:  # a notice that cannot be stored must not hide the pass; the next failure tries again
            logging.warning("queueing failure notices failed: %s", repr(exc))

    def _postpone(self, due: DueTitle, delay: timedelta) -> None:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            storage.stored_snapshot(session, due.id, due.snapshot_source).next_check_at = now + delay
            session.commit()
