"""The owner's marks on a title (watched, started, dropped, restored, seasons, platforms, scores) and the status that
follows from them.

The marks are «Посмотрел» («Прошёл» of a game), «Начал играть», «Бросил», «Вернуть в список», the season marks,
«Отметить все вышедшие» and the mark «играю здесь» on a platform of a game; and the owner's scores, which only what is
watched gets. What differs by kind (the sequel check that starts after «Посмотрел») is asked of the title's poller;
whether a title has seasons, its final status and whether it can be started, of the table of kinds. A press that can
end a check of the title («Прошёл», «Начал играть», «играю здесь», «Бросил») asks the poller to apply that in its own
write session (`Pollers.after_marks`): a check answering after the press finds nothing to queue (KI-47).

A season is known by its record (`SeasonRecord.id`), not by its number: the seasons of an anime are renumbered when the
source changes its chain, and a mark sent from a card opened before that must reach the season the owner saw.

«Посмотрел» («Прошёл»), «Начал играть» and «Бросил» are refused for a title that is not out (`NotReleased`), by the one
rule of `Pollers.released`: an old button must not mark what nobody can have seen. A press that would change nothing
answers so first. The season marks, the scores, «играю здесь» and «Вернуть в список» do not ask it."""

import asyncio
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import select

from app.tracker import games, scores
from app.tracker import seasons as season_logic
from app.tracker import storage
from app.tracker.context import CoreContext
from app.tracker.errors import CannotScore, NotReleased, UnknownPlatform, UnknownSeason, UnknownTitle
from app.tracker.kinds import KINDS, is_seasonal
from app.tracker.models import ARCHIVE_STATUSES, GamePlatformRecord, SeasonRecord, SourceSnapshot, Title, TitleStatus
from app.tracker.platforms import Platform
from app.tracker.queue import EventQueue
from app.tracker.results import ChangeResult, WatchableSeason

if TYPE_CHECKING:
    from app.tracker.polling import Pollers


def _title(session, title_id: int) -> Title:
    """The title; UnknownTitle when the list has none with this id."""
    title = session.get(Title, title_id)
    if title is None:
        raise UnknownTitle(title_id)
    return title


def _season(session, title_id: int, season_id: int) -> SeasonRecord:
    """The record of a season of this title; UnknownSeason for one that is gone or belongs to another title."""
    record = session.get(SeasonRecord, season_id)
    if record is None or record.title_id != title_id:
        raise UnknownSeason(f"{title_id}:{season_id}")
    return record


def _move(title: Title, status: TitleStatus, now: datetime, *, tracking: bool) -> None:
    """The title gets a status the owner asked for: the status, the moment it changed and whether the title is still
    followed (its own source checked) go together."""
    title.status = status
    title.status_changed_at = now
    title.tracking_enabled = tracking


def _watchable(loaded: list[tuple[SeasonRecord, season_logic.Season]], now: datetime) -> list[WatchableSeason]:
    """The seasons with something released, with the owner's marks: the ones that can be marked."""
    return [
        WatchableSeason(record.id, season.number, record.watched) for record, season in loaded if season.released(now) > 0
    ]


def _markable(
    loaded: list[tuple[SeasonRecord, season_logic.Season]], title_id: int, season_id: int, now: datetime
) -> SeasonRecord:
    """The record of a season that can be marked; UnknownSeason for one that is not there (or not of this title) or
    has nothing released."""
    record = next((r for r, season in loaded if r.id == season_id and season.released(now) > 0), None)
    if record is None:
        raise UnknownSeason(f"{title_id}:{season_id}")
    return record


class Statuses:
    def __init__(self, ctx: CoreContext, pollers: "Pollers") -> None:
        self.ctx = ctx
        self.pollers = pollers

    def _must_be_out(self, session, title: Title, now: datetime) -> None:
        """NotReleased for a title that is not out. Asked in the write session of the mark, before anything changes."""
        if not self.pollers.released(session, [title], now)[title.id]:
            raise NotReleased(title.kind)

    # --- the season marks -----------------------------------------------------------------------

    async def watchable_seasons(self, title_id: int) -> list[WatchableSeason]:
        """Seasons that can be marked as watched, with their marks. A season with nothing released cannot."""
        return await asyncio.to_thread(self._watchable_seasons, title_id)

    def _watchable_seasons(self, title_id: int) -> list[WatchableSeason]:
        with self.ctx.session_factory() as session:
            return _watchable(storage.load_seasons(session, title_id), self.ctx.now())

    async def toggle_season(self, title_id: int, season_id: int) -> list[WatchableSeason]:
        """The button of a season (by its record): mark it as watched, or take the mark off if it is there. Returns the
        seasons that can be marked, with their marks as they are now. Raises UnknownTitle, and UnknownSeason for a
        season that is not there, not of this title or has nothing released."""
        return await asyncio.to_thread(self._toggle_season, title_id, season_id)

    def _toggle_season(self, title_id: int, season_id: int) -> list[WatchableSeason]:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            loaded = storage.load_seasons(session, title_id)
            record = _markable(loaded, title_id, season_id, now)
            record.watched = not record.watched
            storage.refresh_status(session, title, now)
            seasons = _watchable(loaded, now)
            session.commit()
            return seasons

    async def set_season_watched(self, title_id: int, season_id: int, watched: bool) -> None:
        """Mark a season (by its record) as watched, or take the mark off (the state asked for, not a switch: marking
        twice changes nothing). The season's score stays either way; without the mark it is not shown. Raises
        UnknownTitle, and UnknownSeason for a season that is not there, not of this title or has nothing released."""
        await asyncio.to_thread(self._set_season_watched, title_id, season_id, watched)

    def _set_season_watched(self, title_id: int, season_id: int, watched: bool) -> None:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            _markable(storage.load_seasons(session, title_id), title_id, season_id, now).watched = watched
            storage.refresh_status(session, title, now)
            session.commit()

    async def mark_all_released(self, title_id: int) -> ChangeResult:
        """«Отметить все вышедшие»: every season with at least one released episode gets the mark. Nothing to mark,
        or a film (it has no seasons): nothing changes. Raises UnknownTitle."""
        return await asyncio.to_thread(self._mark_all_released, title_id)

    def _mark_all_released(self, title_id: int) -> ChangeResult:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            unmarked = [
                record for record, season in storage.load_seasons(session, title_id)
                if season.released(now) > 0 and not record.watched
            ]
            for record in unmarked:
                record.watched = True
            if unmarked:
                storage.refresh_status(session, title, now)
            session.commit()
            return ChangeResult(changed=bool(unmarked))

    # --- «Посмотрел», «Прошёл» and «Начал играть» ----------------------------------------------

    async def mark_watched(self, title_id: int) -> ChangeResult:
        """«Посмотрел» of a movie, «Прошёл» of a game: the title gets the final status of its kind (`KINDS[…].finished`:
        «Просмотрено», «Пройдено») and moves to the archive. A kind with a sequel source starts looking for its sequels;
        a game has none, so nothing more is stored. Already in that status: nothing changes. Raises UnknownTitle, and
        NotReleased for a title that is not out."""
        return await asyncio.to_thread(self._set_watched, title_id)

    def _set_watched(self, title_id: int) -> ChangeResult:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            finished = KINDS[title.kind].finished
            if title.status == finished:
                return ChangeResult(changed=False)
            self._must_be_out(session, title, now)
            _move(title, finished, now, tracking=False)  # its own release is no longer followed
            self.pollers.after_marks(session, title.kind, [title.id])
            sequels = self.pollers.sequels_of(title.kind)
            if sequels is not None:
                # an empty state means "not looked at yet": the first check records the collection as it is,
                # so sequels that already exist are not announced as news
                session.add(
                    SourceSnapshot(
                        title_id=title.id, source=sequels.source.source_key, state={}, observed_at=now,
                        next_check_at=sequels.first_check(session, (), {}, now),
                    )
                )
            session.commit()
            return ChangeResult(changed=True)

    async def mark_started(self, title_id: int) -> ChangeResult:
        """«Начал играть»: from «Хочу» the title is «В процессе», and its release is still followed (the owner plays on
        the PC and waits for PS5). From another status, or of a kind without the button (`KINDS[…].start_press`),
        nothing changes. It is taken back only by «Бросил» and «Вернуть в список». Raises UnknownTitle, and
        NotReleased for a game that is not out."""
        return await asyncio.to_thread(self._mark_started, title_id)

    def _mark_started(self, title_id: int) -> ChangeResult:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            if not KINDS[title.kind].start_press or title.status != TitleStatus.WANT:
                return ChangeResult(changed=False)
            self._must_be_out(session, title, now)
            _move(title, TitleStatus.IN_PROGRESS, now, tracking=True)
            self.pollers.after_marks(session, title.kind, [title.id])
            session.commit()
            return ChangeResult(changed=True)

    # --- «играю здесь» --------------------------------------------------------------------------

    async def set_platform_playing(self, title_id: int, platform: str, playing: bool) -> ChangeResult:
        """The mark «играю здесь» on a platform of a game (`platform`: a value of `Platform`, as the address gives it):
        the state asked for, not a switch; the same twice changes nothing. The status does not follow it. Raises
        UnknownTitle, and UnknownPlatform for a platform the game is not on (IGDB no longer lists it, though the row of
        the platform is kept: it brings the mark back if the platform returns), a value that is no platform, or a title
        that is no game (it has no platforms)."""
        return await asyncio.to_thread(self._set_platform_playing, title_id, platform, playing)

    def _set_platform_playing(self, title_id: int, platform: str, playing: bool) -> ChangeResult:
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            record = session.scalar(
                select(GamePlatformRecord).where(
                    GamePlatformRecord.title_id == title_id, GamePlatformRecord.platform == platform
                )
            )
            if record is None or not games.has_platform(
                games.GameState.from_state(storage.own_state(session, title_id)), Platform(platform)
            ):
                raise UnknownPlatform(f"{title_id}:{platform}")
            if record.playing == playing:
                return ChangeResult(changed=False)
            record.playing = playing
            self.pollers.after_marks(session, title.kind, [title.id])
            session.commit()
            return ChangeResult(changed=True)

    # --- «Бросил» and «Вернуть в список» --------------------------------------------------------

    async def mark_dropped(self, title_id: int) -> ChangeResult:
        """«Бросил», from any status but itself: the title goes to the archive and is no longer checked, not even for
        sequels, and its messages that have not gone out yet are taken out of the queue. Raises UnknownTitle, and
        NotReleased for a title that is not out (it can only be deleted)."""
        return await asyncio.to_thread(self._mark_dropped, title_id)

    def _mark_dropped(self, title_id: int) -> ChangeResult:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            if title.status == TitleStatus.DROPPED:
                return ChangeResult(changed=False)
            self._must_be_out(session, title, now)
            _move(title, TitleStatus.DROPPED, now, tracking=False)
            # a watched movie dropped in a second tab
            storage.drop_sequel_check(session, title_id, self.pollers.sequel_key_of(title.kind))
            EventQueue.withdraw(session, title_id)
            self.pollers.after_marks(session, title.kind, [title.id])
            session.commit()
            return ChangeResult(changed=True)

    async def restore_title(self, title_id: int) -> ChangeResult:
        """«Вернуть в список»: the title leaves the archive. A movie and a game are «Хочу» again; a series or an anime comes back from
        «Бросил» with the status its season marks give. Its own source is checked within a minute, and that first check
        is the baseline: what happened while the title was in the archive is recorded without events. A title out of
        the archive, or a series that is «Просмотрено» (its marks give that status), is left as it is. Raises UnknownTitle."""
        return await asyncio.to_thread(self._restore_title, title_id)

    def _restore_title(self, title_id: int) -> ChangeResult:
        now = self.ctx.now()
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            seasonal = is_seasonal(title.kind)
            if title.status not in ARCHIVE_STATUSES or (seasonal and title.status == TitleStatus.WATCHED):
                return ChangeResult(changed=False)
            _move(title, TitleStatus.WANT, now, tracking=True)
            title.restored_at = now
            # a movie waits for its own release again; the next «Посмотрел» starts the sequel check anew
            storage.drop_sequel_check(session, title_id, self.pollers.sequel_key_of(title.kind))
            storage.refresh_status(session, title, now)  # a series: the status its marks give
            own = storage.own_snapshot(session, title_id)
            if own is not None:
                own.next_check_at = now
            session.commit()
            return ChangeResult(changed=True)

    # --- scores ---------------------------------------------------------------------------------

    async def set_title_score(self, title_id: int, score: int | None) -> ChangeResult:
        """The owner's own score of the title: a step that can be given (`scores.check_given`), or None to take it off (a series or an anime then
        shows the average of its seasons again). A value only while the title can be scored (`scores.scorable`):
        CannotScore otherwise; taking it off always works. Raises UnknownTitle, and ValueError for a value off the
        scale (the caller's mistake)."""
        if score is not None:
            scores.check_given(score)
        return await asyncio.to_thread(self._set_title_score, title_id, score)

    def _set_title_score(self, title_id: int, score: int | None) -> ChangeResult:
        with self.ctx.write_session() as session:
            title = _title(session, title_id)
            if score is not None and not scores.scorable(title, storage.any_marked(session, title_id)):
                raise CannotScore(title_id)
            changed = title.score != score
            title.score = score
            session.commit()
            return ChangeResult(changed)

    async def set_season_score(self, title_id: int, season_id: int, score: int | None) -> ChangeResult:
        """The score of a season (by its record): a step that can be given (`scores.check_given`), or None to take it off. A value only while
        the season has its «watched» mark: CannotScore otherwise. Raises UnknownTitle, UnknownSeason for a season that
        is not there or not of this title, and ValueError for a value off the scale."""
        if score is not None:
            scores.check_given(score)
        return await asyncio.to_thread(self._set_season_score, title_id, season_id, score)

    def _set_season_score(self, title_id: int, season_id: int, score: int | None) -> ChangeResult:
        with self.ctx.write_session() as session:
            _title(session, title_id)
            record = _season(session, title_id, season_id)
            if score is not None and not record.watched:
                raise CannotScore(title_id, season_id)
            changed = record.score != score
            record.score = score
            session.commit()
            return ChangeResult(changed)
