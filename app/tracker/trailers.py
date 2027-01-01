"""Which trailer a title has: the season the owner watches next, the asking of its source, the answers kept for a day.

The card is drawn from the memory alone (`for_card`): the found video, or the search of YouTube while the source has not
been asked. The page then asks for the address (`link`), which waits for the source; the messages of the bot ask for
several titles together (`links`), each for at most `BOT_SECONDS`: the events that go out alone (`for_events`: the title,
the season or the announced title an event is about, spec 7.1) and the variants of an inbox item (`record`). An answer of
a source, «none» included, is kept in memory for a day by what was asked (`TrailerAsk`) and in which language (spec 5.3
of stage 8.2); a failure is not kept. A source
without the method `trailers`, or without its keys, has no trailers: the search, and nothing is asked. Nothing here
raises because of a source (spec 5 of part 2 of 9.2e).
"""

import asyncio
import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.language import Language, current, using
from app.tracker import anime_events, game_events, series_events, storage, videos
from app.tracker.actions import FOLLOW_TYPES, MOVIE_EVENTS
from app.tracker.cards import CardVideos
from app.tracker.context import CoreContext
from app.tracker.delivery import Pending
from app.tracker.errors import SourceNotConfigured
from app.tracker.failures import reason_of
from app.tracker.kinds import KINDS, is_seasonal
from app.tracker.models import SeasonRecord, Title, TitleKind
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import SeasonMark
from app.tracker.videos import TrailerAsk, TrailerSubject

if TYPE_CHECKING:
    from app.tracker.polling import Pollers

KEPT_FOR = timedelta(days=1)
CARD_SECONDS = 10.0  # how long the card's button waits for its address
BOT_SECONDS = 3.0  # how long a message of the bot waits for all its trailers together
MAX_EVENT_TRAILERS = 10  # trailers asked for the messages of one pass; the rest get the search

# Which trailer the message of an event has (spec 7.1), by its type; a type in none of these has no «Трейлер».
# `FOLLOW_TYPES`: the announced title, not the one it continues
_FRANCHISE_FILM = frozenset({anime_events.MOVIE_ANNOUNCED, anime_events.MOVIE_RELEASED})  # the film, not the anime
_OF_SEASON = frozenset({series_events.DATE_ANNOUNCED, series_events.DATE_MOVED, series_events.SEASON_STARTED})
_OF_TITLE = MOVIE_EVENTS | game_events.TYPES
_EVENT_TYPES = frozenset(FOLLOW_TYPES) | _FRANCHISE_FILM | _OF_SEASON | _OF_TITLE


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
        # replaced whole at a write: the card reads it in a worker thread
        self._kept: Mapping[tuple[Language, TrailerAsk], _Kept] = {}

    # --- what a title's trailer is ---

    def _about(
        self, kind: TitleKind, ids: tuple[str, ...], name: str, year: int | None, season: int | None
    ) -> TrailerSubject:
        """`ids`: what the source is asked by; none, or a source without trailers — the search alone."""
        search = videos.trailer_search(name, year if KINDS[kind].trailer_year else None, season)
        asked = bool(ids) and hasattr(self.pollers.reader_of(kind).source, "trailers")
        return TrailerSubject(search, TrailerAsk(kind, ids, season) if asked else None)

    def record(self, kind: TitleKind, external_id: str, name: str, year: int | None = None) -> TrailerSubject:
        """The subject of a record of a source that may be no title of the list (a variant of an inbox item, an announced
        title): of a series or an anime, its season 1."""
        return self._about(kind, (external_id,), name, year, 1 if is_seasonal(kind) else None)

    def _subject(self, session, title: Title, own_id: str | None, marks: Mapping[int, SeasonMark]) -> TrailerSubject:
        """The season to watch next. `own_id`: the title's id in its kind's own source; `marks`: the mark of every season
        by its number."""
        number = next_season(marks)
        season_id = None if number is None else marks[number].id
        ids = self.pollers.reader_of(title.kind).trailer_ids(session, own_id, season_id) if own_id is not None else ()
        return self._about(title.kind, ids, title.name, title.year, number)

    def _own_id(self, session, title: Title) -> str | None:
        key = self.pollers.source_key_of(title.kind)
        return storage.own_id(session, title.id, key) if key is not None else None

    def _read(self, title_id: int) -> TrailerSubject | None:
        """The subject of a title of the list, from the database alone; None — the title is gone."""
        with self.ctx.session_factory() as session:
            title = session.get(Title, title_id)
            if title is None:
                return None
            own_id = self._own_id(session, title)
            rows = session.execute(
                select(SeasonRecord.number, SeasonRecord.id, SeasonRecord.watched).where(SeasonRecord.title_id == title_id)
            )
            return self._subject(session, title, own_id, {number: SeasonMark(*mark) for number, *mark in rows})

    # --- what the trailer of an event is ---

    def _read_events(self, events: Sequence[Pending]) -> list[TrailerSubject | None]:
        """The subject of each event, from the database alone; None — its message has no «Трейлер». An event that cannot
        be read has none either, with a warning: a button must not stop a delivery."""
        subjects: list[TrailerSubject | None] = []
        with self.ctx.session_factory() as session:
            for event in events:
                try:
                    subjects.append(self._of_event(session, event))
                except Exception as error:
                    logging.warning("trailers: event %s cannot be read: %r", event.event_id, error)
                    subjects.append(None)
        return subjects

    def _of_event(self, session, event: Pending) -> TrailerSubject | None:
        """The table of spec 7.1. An event without a title (a sample) or without the fields it is read by (an old one)
        has no trailer."""
        data = event.data
        title = session.get(Title, event.title_id) if event.title_id is not None and event.type in _EVENT_TYPES else None
        if title is None:
            return None
        if event.type in FOLLOW_TYPES:
            kind, announced, name = data.get("kind"), data.get("sequel_id"), data.get("sequel_title")
            if not (kind and announced and name):
                return None
            return self.record(TitleKind(kind), str(announced), name, ReleaseDate.parse(data.get("date")).year)
        if event.type in _FRANCHISE_FILM:
            film, entry = data.get("film"), data.get("shikimori_id")
            return self._about(TitleKind.ANIME, (str(entry),), film, None, None) if film and entry else None
        own_id = self._own_id(session, title)
        if event.type in _OF_SEASON:
            return self._of_season(session, title, own_id, data["season"], data.get("part")) if data.get("season") else None
        return self._about(title.kind, (own_id,) if own_id is not None else (), title.name, title.year, None)

    def _of_season(self, session, title: Title, own_id: str | None, number: int, part: int | None) -> TrailerSubject:
        """The season `number`, of an anime its `part` alone when the event names one. A season the title no longer has
        (Shikimori renumbered it): the search."""
        season_id = session.scalar(
            select(SeasonRecord.id).where(SeasonRecord.title_id == title.id, SeasonRecord.number == number)
        )
        ids: tuple[str, ...] = ()
        if own_id is not None and season_id is not None:
            ids = self.pollers.reader_of(title.kind).trailer_ids(session, own_id, season_id, part)
        return self._about(title.kind, ids, title.name, title.year, number)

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

    async def for_events(self, events: Sequence[Pending]) -> list[str]:
        """The address of «Трейлер» under the message of each of these events, in their order; empty — no such button.
        The sources are asked together, `BOT_SECONDS` for all and at most `MAX_EVENT_TRAILERS` trailers: the rest get the
        search. Nothing is read when no event has a trailer."""
        if not any(event.type in _EVENT_TYPES for event in events):
            return [""] * len(events)
        subjects = await asyncio.to_thread(self._read_events, events)
        asks = dict.fromkeys(subject.ask for subject in subjects if subject and subject.ask)
        asked = set(list(asks)[:MAX_EVENT_TRAILERS])
        shown = [subject if subject.ask in asked else replace(subject, ask=None) for subject in subjects if subject]
        found = iter(await self.links(shown, BOT_SECONDS))
        return [next(found) if subject else "" for subject in subjects]

    # --- the asking ---

    def _remembered(self, ask: TrailerAsk, now: datetime) -> _Kept | None:
        kept = self._kept.get((current(), ask))
        return kept if kept is not None and kept.until > now else None

    async def _answers(self, asks: Iterable[TrailerAsk], seconds: float) -> dict[TrailerAsk, str | None]:
        """What the sources say of these: from the memory, else asked in packs side by side. An ask whose source failed
        or is late is left out."""
        now, spoken = self.ctx.now(), current()  # the sources and the memory get the language the asking began in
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
            with using(spoken):  # a task keeps the language it was made in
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
        fresh = {key: kept for key, kept in self._kept.items() if kept.until > now}
        spoken = current()
        self._kept = {**fresh, **{(spoken, ask): _Kept(now + KEPT_FOR, video_id) for ask, video_id in answer.items()}}
