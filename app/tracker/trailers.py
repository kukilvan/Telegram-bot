"""Which trailer a title has: the season the owner watches next, the asking of its source, the answers kept for a day.

The card is drawn from the memory alone (`for_card`): the found video, or the search of YouTube while the source has not
been asked. The page then asks for the address (`link`), which waits for the source; the messages of the bot ask for
several titles together (`links`). An answer of a source, «none» included, is kept in memory for a day by what was asked
(`TrailerAsk`); a failure is not kept. A source without the method `trailers`, or without its keys, has no trailers: the
search, and nothing is asked. Nothing here raises because of a source (spec 5 of part 2 of 9.2e).
"""

import asyncio
import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.tracker import storage, videos
from app.tracker.cards import CardVideos
from app.tracker.context import CoreContext
from app.tracker.errors import SourceNotConfigured
from app.tracker.failures import reason_of
from app.tracker.kinds import KINDS
from app.tracker.models import SeasonRecord, Title, TitleKind
from app.tracker.seasons import SeasonMark
from app.tracker.videos import TrailerAsk, TrailerSubject

if TYPE_CHECKING:
    from app.tracker.polling import Pollers

KEPT_FOR = timedelta(days=1)
CARD_SECONDS = 10.0  # how long the card's button waits for its address


@dataclass(frozen=True)
class _Kept:
    until: datetime
    video_id: str | None  # None: the source has no trailer


def next_season(marks: Mapping[int, SeasonMark]) -> int | None:
    """The number of the season the owner watches next: the lowest without their mark; all marked — the last one. An
    announced season counts like any other. None — the title has no seasons. `marks`: the mark of every season."""
    return next((number for number in sorted(marks) if not marks[number].watched), max(marks, default=None))


class Trailers:
    def __init__(self, ctx: CoreContext, pollers: "Pollers") -> None:
        self.ctx = ctx
        self.pollers = pollers
        self._kept: Mapping[TrailerAsk, _Kept] = {}  # replaced whole at a write: the card reads it in a worker thread

    # --- what a title's trailer is ---

    def _subject(self, session, title: Title, own_id: str | None, marks: Mapping[int, SeasonMark]) -> TrailerSubject:
        """`own_id`: the title's id in its kind's own source; `marks`: the mark of every season by its number."""
        number = next_season(marks)
        year = title.year if KINDS[title.kind].trailer_year else None
        search = videos.trailer_search(title.name, year, number)
        poller = self.pollers.reader_of(title.kind)
        if own_id is None or not hasattr(poller.source, "trailers"):
            return TrailerSubject(search)
        ids = poller.trailer_ids(session, own_id, None if number is None else marks[number].id)
        return TrailerSubject(search, TrailerAsk(title.kind, ids, number) if ids else None)

    def _read(self, title_id: int) -> TrailerSubject | None:
        """The subject of a title of the list, from the database alone; None — the title is gone."""
        with self.ctx.session_factory() as session:
            title = session.get(Title, title_id)
            if title is None:
                return None
            key = self.pollers.source_key_of(title.kind)
            own_id = storage.own_id(session, title_id, key) if key is not None else None
            rows = session.execute(
                select(SeasonRecord.number, SeasonRecord.id, SeasonRecord.watched).where(SeasonRecord.title_id == title_id)
            )
            return self._subject(session, title, own_id, {number: SeasonMark(*mark) for number, *mark in rows})

    # --- for the owner ---

    def for_card(
        self, session, title: Title, own_id: str | None, marks: Mapping[int, SeasonMark], released: bool
    ) -> CardVideos:
        """The row of the card, without a request: the video or the «none» of the memory (`known`), else the search."""
        subject = self._subject(session, title, own_id, marks)
        kept = self._remembered(subject.ask, self.ctx.now()) if subject.ask else None
        found = videos.watch_url(kept.video_id) if kept else None
        reviews = videos.reviews_search(title.name) if released and KINDS[title.kind].reviews else ""
        return CardVideos(found or subject.search, subject.ask is None or kept is not None, reviews)

    async def link(self, title_id: int, seconds: float = CARD_SECONDS) -> str | None:
        """The address of «Трейлер» once the source has said: the video, or the search when it has none. None — nothing
        new to say: the title is gone, the source failed or did not answer in `seconds`."""
        subject = await asyncio.to_thread(self._read, title_id)
        if subject is None:
            return None
        if subject.ask is None:
            return subject.search
        answers = await self._answers([subject.ask], seconds)
        if subject.ask not in answers:
            return None
        return videos.watch_url(answers[subject.ask]) or subject.search

    async def links(self, subjects: Sequence[TrailerSubject], seconds: float) -> list[str]:
        """The address of each subject, in their order, waiting at most `seconds` for all of them together: whoever has
        no trailer, failed or has not answered by then gets the search. Never raises because of a source."""
        answers = await self._answers([subject.ask for subject in subjects if subject.ask], seconds)
        return [videos.watch_url(answers.get(subject.ask)) or subject.search for subject in subjects]

    # --- the asking ---

    def _remembered(self, ask: TrailerAsk, now: datetime) -> _Kept | None:
        kept = self._kept.get(ask)
        return kept if kept is not None and kept.until > now else None

    async def _answers(self, asks: Iterable[TrailerAsk], seconds: float) -> dict[TrailerAsk, str | None]:
        """What the sources say of these: from the memory, else asked in packs side by side. An ask whose source failed
        or is late is left out."""
        now = self.ctx.now()
        found: dict[TrailerAsk, str | None] = {}
        missing: dict[TitleKind, list[TrailerAsk]] = {}
        for ask in dict.fromkeys(asks):
            kept = self._remembered(ask, now)
            if kept is not None:
                found[ask] = kept.video_id
            else:
                missing.setdefault(ask.kind, []).append(ask)
        tasks = []
        for kind, own in missing.items():
            size = self.pollers.reader_of(kind).source.TRAILERS_PER_REQUEST
            tasks += [asyncio.create_task(self._ask(kind, own[i:i + size])) for i in range(0, len(own), size)]
        if not tasks:
            return found
        try:
            done, late = await asyncio.wait(tasks, timeout=seconds)
        finally:
            for task in tasks:
                task.cancel()  # the late ones, and all of them when whoever asked has gone; a finished one stays as it is
        for task in done:
            found.update(task.result())
        if late:
            logging.info("trailers: %d of %d requests had no answer in %s s", len(late), len(tasks), seconds)
        return found

    async def _ask(self, kind: TitleKind, pack: list[TrailerAsk]) -> dict[TrailerAsk, str | None]:
        """One request to the source of the kind; its answer is kept. Empty when it failed: the next one asks again."""
        try:
            said = await self.pollers.reader_of(kind).source.trailers(pack)
            answer = {ask: said.get(ask) if videos.is_video_id(said.get(ask)) else None for ask in pack}
        except SourceNotConfigured:  # no keys: no trailers until the next start
            answer = dict.fromkeys(pack)
        except Exception as error:  # the reason and the type alone: the text of an error may hold the address
            logging.warning("trailers: %s failed: %s (%s)", KINDS[kind].source_name, reason_of(error), type(error).__name__)
            return {}
        self._keep(answer)
        return answer

    def _keep(self, answer: Mapping[TrailerAsk, str | None]) -> None:
        """Keep the answers for a day; what is out of date goes."""
        now = self.ctx.now()
        fresh = {ask: kept for ask, kept in self._kept.items() if kept.until > now}
        self._kept = {**fresh, **{ask: _Kept(now + KEPT_FOR, video_id) for ask, video_id in answer.items()}}
