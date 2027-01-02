"""The translation of the titles after a change of the language: what the save does at once, the pass that asks the sources for the rest and renews the old texts of TMDb, its block in Settings.

ADR 0028, spec 4 of stage 8.2. What is left is the titles whose columns are in another language than that of now
(`title_texts.left`): no queue and no cursor, so a stop loses at most the call that was going. `change` is the one place
for what a change of the language does in the write session of the save; the pass does the same first, for a language
changed by `.env` or by a restored base; the pause of «Русский язык» alone is brought in line at the start too
(`follow_language`), a list with nothing to translate having no pass.

The pass is a task this service holds, one at a time: a save starts it, and the scheduler's job does every minute when
there is something to ask. It takes the titles in packs (games, anime, films with series; the archive last), holds the
poll lock for one pack, asks in the language the pack began with and stores every title in a write session of its own.
It writes texts and nothing else (but for the due checks below): no status, mark, score, date or snapshot, no event, no
message.

A change also makes the sequel check of every film whose name is in another language due at once, so its block of sequels
is asked in the new one (spec 5.2).

The second work of the pass, when nothing is left to translate (spec 5 of stage 8.3): the texts of a source that lets nobody
keep them for ever (`TEXTS_RENEWED_AFTER`: TMDb) are asked again in the language of their row, the archive too, in the same
packs and under the same lock. An empty answer and a title that is gone keep what is stored. Settings say nothing of it.

A source that fails is left alone for 30 minutes (`_silent`), a title whose own answer cannot be read waits as long
(`_waiting`); both live in memory, a restart asks again. The titles of a failed call go last in the next pack, so one
title its source always fails on does not hold the others."""

import asyncio
import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import batched
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.language import Language, current, using
from app.tracker import russian_pause, title_texts
from app.tracker.asked_texts import Texts, TextsAnswer, TextsAsk
from app.tracker.context import PRIMARY_ROLE, CoreContext
from app.tracker.failures import source_name
from app.tracker.models import ARCHIVE_STATUSES, ExternalId, SourceSnapshot, Title, TitleKind
from app.tracker.movie_events import RETRY_AFTER_FAILURE
from app.tracker.polling import Pollers
from app.tracker.settings_store import SettingsStore
from app.tracker.text_models import TitleText
from app.tracker.translation_rows import SilentSource, TranslationBlock, translation_block

# the kinds in the order of the pass; those of one group are asked together
ORDER: tuple[tuple[TitleKind, ...], ...] = ((TitleKind.GAME,), (TitleKind.ANIME,), (TitleKind.MOVIE, TitleKind.SERIES))
STEAM = source_name("steam")


class NothingKnown(LookupError):
    """A source knows none of several titles of the list: that is a broken answer, not titles that are gone."""


@dataclass(frozen=True)
class _Left:
    """A title to ask: left to translate, or one whose texts are to be renewed."""

    kind: TitleKind
    source: str  # the name of its source, as the owner reads it
    archived: bool
    ask: TextsAsk
    language: Language  # the one it is asked in
    renewal: bool = False


class Translation:
    def __init__(self, ctx: CoreContext, settings: SettingsStore, pollers: Pollers) -> None:
        self.ctx = ctx
        self.settings = settings
        self.pollers = pollers
        self._task: asyncio.Task[None] | None = None  # the pass that runs, or the last one
        self._again = False  # the language was changed while a pass ran: one more follows it
        self._turned: Language | None = None  # the language whose stored texts a pass has put in their places
        self._silent: dict[str, datetime] = {}  # the name of a source that failed → when it is asked again
        self._waiting: dict[tuple[int, Language], datetime] = {}  # a title whose answer could not be read → the same
        self._last: set[int] = set()  # the titles of the calls that failed

    # --- the save of the language ---

    def change(self, session: Session, language: Language) -> None:
        """Everything a change of the language does in the write session of the save, before the process speaks it: the
        texts, the sequel checks, and the pause of «Русский язык» with its undelivered messages (`russian_pause`)."""
        behind = [title.id for title in title_texts.left(session, language)]  # before they are turned
        title_texts.turn(session, language)
        self._sequels_due(session, behind)
        russian_pause.follow(session, language, self.ctx.now())
        self._turned = language

    def _sequels_due(self, session: Session, title_ids: Sequence[int]) -> None:
        """The sequel checks of these titles are due now: the names in their blocks are in the language that goes."""
        keys = [key for _, key in self.pollers.sequel_keys()]
        if not title_ids or not keys:
            return
        session.execute(
            update(SourceSnapshot)
            .where(SourceSnapshot.source.in_(keys), SourceSnapshot.title_id.in_(title_ids))
            .values(next_check_at=self.ctx.now())
        )

    def start(self) -> None:
        """Ask for what is left, beside the answer of the page; the pass that runs goes on with the language of now."""
        if self.running:
            self._again = True
            return
        self._task = asyncio.create_task(self._run(), name="translation")

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def follow_language(self) -> None:
        """The pause of «Русский язык» in line with the language of the process (see `russian_pause`)."""
        await asyncio.to_thread(self._follow_language)

    def _follow_language(self) -> None:
        with self.ctx.write_session() as session:
            russian_pause.follow(session, current(), self.ctx.now())
            session.commit()

    # --- what Settings show ---

    async def block(self) -> TranslationBlock:
        return await asyncio.to_thread(self._block)

    def _block(self) -> TranslationBlock:
        language, now = current(), self.ctx.now()
        with self.ctx.session_factory() as session:
            left = self._left(session, language)
            working = waiting = 0
            silent: dict[str, int] = {}
            for one in left:
                source = self._silent_for(one, now)
                if source is not None:
                    silent[source] = silent.get(source, 0) + 1
                elif self._waits(one, now):
                    waiting += 1
                else:
                    working += 1
            rules = self.settings.rules(session)
            sources = [SilentSource(name, count, rules.local(self._silent[name])) for name, count in silent.items()]
            return translation_block(self._total(session), working, waiting, sources, _untranslated(session, language))

    def _total(self, session: Session) -> int:
        asked = [
            (Title.kind == kind) & (ExternalId.source == source.source_key)
            for kinds in ORDER for kind, source in self._sources(kinds)
        ]
        if not asked:
            return 0
        own = (ExternalId.title_id == Title.id) & (ExternalId.role == PRIMARY_ROLE)
        return session.scalar(select(func.count(Title.id)).join(ExternalId, own).where(or_(*asked)))

    # --- what is left ---

    def _sources(self, kinds: Sequence[TitleKind]) -> Iterator[tuple[TitleKind, Any]]:
        """The sources of these kinds that can be asked for texts; IGDB without its keys is not."""
        for kind in kinds:
            source = self.pollers.reader_of(kind).source
            if hasattr(source, "texts") and getattr(source, "connected", True):
                yield kind, source

    def _left(self, session: Session, language: Language) -> list[_Left]:
        """The titles left to translate that can be asked, in the order of the pass: one read when there are none, else a
        number of reads that does not grow with them."""
        return self._listed(session, title_texts.left(session, language), language)

    def _old(self, session: Session) -> list[_Left]:
        """The stored texts to renew, in either language: one read when there are none (spec 5 of stage 8.3)."""
        now = self.ctx.now()
        before = {
            kind: now - source.TEXTS_RENEWED_AFTER
            for kinds in ORDER for kind, source in self._sources(kinds) if hasattr(source, "TEXTS_RENEWED_AFTER")
        }
        found = title_texts.old(session, before)
        return [one for language, titles in found.items() for one in self._listed(session, titles, language, renewal=True)]

    def _listed(
        self, session: Session, titles: Sequence[Title], language: Language, renewal: bool = False
    ) -> list[_Left]:
        if not titles:
            return []
        own = select(ExternalId.title_id, ExternalId.source, ExternalId.external_id).where(ExternalId.role == PRIMARY_ROLE)
        ids = {(title_id, source): external_id for title_id, source, external_id in session.execute(own)}
        left = []
        for kinds in ORDER:
            group = []
            for kind, source in self._sources(kinds):
                key = source.source_key
                mine = [title for title in titles if title.kind == kind and (title.id, key) in ids]
                if not mine:
                    continue
                archived = {title.id: title.status in ARCHIVE_STATUSES for title in mine}
                asks = self.pollers.reader_of(kind).texts_asks(session, mine, {t.id: ids[t.id, key] for t in mine})
                group += [_Left(kind, source_name(key), archived[ask.title_id], ask, language, renewal) for ask in asks]
            left += sorted(group, key=lambda one: (one.archived, one.ask.title_id))
        return left

    def _silent_for(self, one: _Left, now: datetime) -> str | None:
        """The source that failed and is left alone now, if the title needs it: its own, or Steam for a game."""
        for name in (one.source, STEAM if one.ask.steam_id else None):
            if name in self._silent and now < self._silent[name]:
                return name
        return None

    def _waits(self, one: _Left, now: datetime) -> bool:
        until = self._waiting.get((one.ask.title_id, one.language))
        return until is not None and now < until

    def _to_ask(self, session: Session, language: Language) -> list[_Left]:
        """What can be asked now: the titles left to translate, and when there are none the texts to renew."""
        return self._ready(self._left(session, language)) or self._ready(self._old(session))

    def _ready(self, listed: Sequence[_Left]) -> list[_Left]:
        now = self.ctx.now()
        return [one for one in listed if self._silent_for(one, now) is None and not self._waits(one, now)]

    # --- the pass ---

    async def run_due(self) -> None:
        """The scheduler's job, once a minute: a look into the database, and a pass when there is something to do."""
        if not self.running and await asyncio.to_thread(self._is_due, current()):
            self.start()

    def _is_due(self, language: Language) -> bool:
        with self.ctx.session_factory() as session:
            if self._turned is language:
                return bool(self._to_ask(session, language))
            # the first look since the start: what is stored takes its place without the source, so anything left is due
            return bool(title_texts.left(session, language) or self._ready(self._old(session)))

    async def _run(self) -> None:
        while True:
            self._again = False
            try:
                await self._pass()
            except Exception:  # a bug: nobody waits for the task, so it is told here; the job tries again in a minute
                logging.exception("translation: the pass broke")
            if not self._again:  # no wait between this and the end of the task: a save sees one or the other
                return

    async def _pass(self) -> None:
        language, began, stored, renewed = current(), self.ctx.now(), 0, 0
        await asyncio.to_thread(self._turn, language)
        while True:
            async with self.ctx.poll_lock:
                if current() is not language:  # changed meanwhile: what is left now is another list
                    self._again = True
                    break
                pack = await asyncio.to_thread(self._pack, language)
                if not pack:
                    break
                done = await self._translate(pack)
            if pack[0].renewal:
                renewed += done
            else:
                stored += done
        if renewed:
            logging.info("translation: %d texts of titles are renewed", renewed)
        if stored:
            seconds = (self.ctx.now() - began).total_seconds()
            logging.info("translation: %d titles are in %s now, %.0f s", stored, language.value, seconds)

    def _turn(self, language: Language) -> None:
        """A language changed by `.env` or a restored base has had no save, so the first pass in a language does what a
        save does; later there is nothing to turn, but for a title stored in the very moment of a change."""
        with self.ctx.write_session() as session:
            if current() is not language:  # a save changed it since the pass began: its own change stands
                return
            if self._turned is language:
                title_texts.turn(session, language)
            else:
                self.change(session, language)
            session.commit()

    def _pack(self, language: Language) -> list[_Left]:
        """The next titles to ask: of the first group that has any, as many as its sources take at once, at least one."""
        with self.ctx.session_factory() as session:
            to_ask = self._to_ask(session, language)
        for kinds in ORDER:
            group = [one for one in to_ask if one.kind in kinds]
            if not group:
                continue
            room = min(source.TEXTS_PER_PACK for _, source in self._sources(kinds))
            pack: list[_Left] = []
            for one in sorted(group, key=lambda one: one.ask.title_id in self._last):  # stable: the order stays
                room -= one.ask.weight
                if pack and room < 0:
                    break
                pack.append(one)
            return pack
        return []

    async def _translate(self, pack: Sequence[_Left]) -> int:
        """Ask for the pack, each title in its language, and store what came; how many were stored."""
        stored = 0
        for kind, language in dict.fromkeys((one.kind, one.language) for one in pack):
            source = self.pollers.reader_of(kind).source
            own = [one for one in pack if (one.kind, one.language) == (kind, language)]
            for call in batched(own, source.TEXTS_PER_CALL):
                if self._silent_for(call[0], self.ctx.now()) is not None:  # it has just failed
                    break
                asks = [one.ask for one in call]
                try:
                    with using(language):
                        answer = _checked(asks, await source.texts(asks))
                except Exception as exc:
                    self._failed(call[0].source, asks, exc)
                    break
                if answer.steam_failure is not None:
                    self._failed(STEAM, [ask for ask in asks if ask.steam_id], answer.steam_failure)
                stored += await asyncio.to_thread(self._store, asks, answer, language)
        return stored

    def _failed(self, source: str, asks: Sequence[TextsAsk], exc: Exception) -> None:
        self._silent[source] = self.ctx.now() + RETRY_AFTER_FAILURE
        self._last.update(ask.title_id for ask in asks)
        logging.warning("translation: %s failed, asked about %d of the titles: %r", source, len(asks), exc)

    def _store(self, asks: Sequence[TextsAsk], answer: TextsAnswer, language: Language) -> int:
        """Every title of the call in a write session of its own; one that has no texts to store now waits."""
        stored = 0
        for ask in asks:
            broken = answer.unreadable.get(ask.title_id)
            if broken is None:
                texts = Texts(language) if ask.title_id in answer.gone else answer.found.get(ask.title_id)
                if texts is None:
                    if answer.steam_failure is not None and ask.steam_id:
                        continue  # it waits for Steam
                    broken = LookupError("the source did not say a word about it")
                else:
                    try:
                        stored += self._store_one(ask.title_id, texts)
                        continue
                    except Exception as exc:  # one title must not stop the pass
                        broken = exc
            logging.warning("translation: the texts of title %s are not stored: %r", ask.title_id, broken)
            self._waiting[ask.title_id, language] = self.ctx.now() + RETRY_AFTER_FAILURE
        return stored

    def _store_one(self, title_id: int, texts: Texts) -> bool:
        with self.ctx.write_session() as session:
            title = session.get(Title, title_id)
            if title is None:  # deleted while its source answered
                return False
            title_texts.keep(session, title, texts, self.ctx.now())
            session.commit()
        self._last.discard(title_id)
        return True


def _checked(asks: Sequence[TextsAsk], answer: TextsAnswer) -> TextsAnswer:
    if len(asks) > 1 and len(answer.gone) == len(asks):
        raise NothingKnown(f"none of {len(asks)} titles is known")
    return answer


def _untranslated(session: Session, language: Language) -> int:
    """The titles in the language whose source has no name in it."""
    return session.scalar(
        select(func.count()).select_from(TitleText).join(Title, Title.id == TitleText.title_id)
        .where(TitleText.language == language, TitleText.name.is_(None), Title.language == language)
    )
