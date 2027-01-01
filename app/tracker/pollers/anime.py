"""An anime franchise: two sources are put together (Shikimori for the seasons, AniList for the schedule), and the
source entries behind the seasons and the franchise films are kept beside them."""

import logging
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import Any

from sqlalchemy import Select, select, union_all

from app.tracker import anime_events, feed_rows, franchise_films, preview_parts
from app.tracker import seasons as season_logic
from app.tracker import series_events, storage, title_texts
from app.tracker.asked_texts import TextsAsk
from app.tracker.cards import CardPart, MovieLine
from app.tracker.feed_released import FeedParts
from app.tracker.feed_rows import FeedBasis, FeedTitle
from app.tracker.models import MovieRecord, PartRecord, SeasonRecord, Title
from app.tracker.moment_words import local_moment
from app.tracker.pollers.base import DueTitle, Seasons
from app.tracker.pollers.seasonal import SeasonalPoller
from app.tracker.text_models import TitleText


class AnimePoller(SeasonalPoller):
    preview_next = True  # AniList's schedule: the look names the next episode

    def preview_head(self, snapshot: Any, seasons: Sequence[season_logic.Season]) -> str:
        """«Сезонов: 3 · фильмов: 1»: the seasons and the films of the chain."""
        return preview_parts.anime_head(seasons, len(snapshot.movies))

    def first_seasons(self, snapshot: Any, now: datetime) -> Sequence[season_logic.Season]:
        """An anime's episodes are put together from both its sources."""
        return anime_events.assemble(snapshot.seasons, snapshot.parts, snapshot.schedules, None, now).seasons

    def feed(
        self, session, shown: Mapping[int, FeedTitle], basis: FeedBasis, now: datetime, seasons: Seasons | None = None
    ) -> FeedParts:
        """The episodes, and the films of the franchises that are not out yet (their dates are never among the outs).
        Every unreleased film with a date is read: a film known by its month stays until the month's end (KI-85), so
        the end of its period is compared here, not its first day in the query."""
        parts = super().feed(session, shown, basis, now, seasons)
        coming = session.scalars(
            select(MovieRecord).where(
                MovieRecord.title_id.in_(self._active()), MovieRecord.released.is_(False), MovieRecord.aired_on.is_not(None)
            )
        )
        for film in coming:
            if film.title_id in shown:
                parts.pieces.extend(feed_rows.franchise_pieces(shown[film.title_id], [(film.name, film.aired)], basis.today))
        return parts

    def card_part(self, session, title: Title) -> CardPart:
        """The seasons, and the films of the franchise."""
        movies = session.scalars(select(MovieRecord).where(MovieRecord.title_id == title.id).order_by(MovieRecord.id))
        franchise = self._film_lines(session, list(movies))
        return replace(super().card_part(session, title), franchise_movies=franchise)

    def trailer_ids(self, session, own_id: str, season_id: int | None, part: int | None = None) -> tuple[str, ...]:
        """The Shikimori entries of the parts of the season, in their order, or of its `part` alone; no season known — the
        title's own entry."""
        if season_id is None:
            return (own_id,)
        parts = select(PartRecord.shikimori_id).where(PartRecord.season_id == season_id).order_by(PartRecord.number)
        if part is not None:
            parts = parts.where(PartRecord.number == part)
        return tuple(session.scalars(parts))

    def texts_asks(self, session, titles: Sequence[Title], own_ids: Mapping[int, str]) -> list[TextsAsk]:
        """By every entry behind the seasons and the films too: their names go with the title."""
        entries: dict[int, list[str]] = {}
        for model in (PartRecord, MovieRecord):
            rows = select(model.title_id, model.shikimori_id).where(model.title_id.in_(self._ids_of(titles))).order_by(model.id)
            for title_id, entry in session.execute(rows):
                entries.setdefault(title_id, []).append(entry)
        return [TextsAsk(title.id, own_ids[title.id], tuple(entries.get(title.id, ()))) for title in titles]

    def _film_lines(self, session, movies: Sequence[MovieRecord]) -> tuple[MovieLine, ...]:
        """The films of the franchise, each with the title of the list it already is (`franchise_films.match`, by the
        names of both in either language and the owner's year): one read of the films of the list, none for an anime
        without films."""
        if not movies:
            return ()
        films = select(Title.id, Title.name, Title.original_name, Title.year, Title.status, TitleText.name.label("stored"))
        rows = session.execute(
            films.outerjoin(TitleText, TitleText.title_id == Title.id).where(Title.kind == franchise_films.KIND)
        ).all()
        stored: dict[int, list[str]] = {}
        for row in rows:  # a row for each language the film has texts in
            if row.stored:
                stored.setdefault(row.id, []).append(row.stored)
        listed = [
            franchise_films.ListedFilm(*row[:5], tuple(stored.get(row.id, ())))
            for row in {row.id: row for row in rows}.values()
        ]
        this_year = local_moment(self.ctx.now(), self.settings.time_zone(session)).year  # the owner's (rule 2)
        lines = []
        for movie in movies:
            year = movie.aired_on.year if movie.aired_on else None
            found = franchise_films.match(movie.name, year, listed, this_year, also=tuple((movie.names or {}).values()))
            title_id, status = (found.title_id, found.status) if found else (None, None)
            lines.append(MovieLine(movie.name, movie.aired_on, movie.released, title_id, status))
        return tuple(lines)

    def store_extras(self, session, title_id: int, records: dict[int, SeasonRecord], snapshot: Any) -> None:
        """The source entries behind an anime's seasons (one per part, with their ids) and its franchise movies."""
        for part in snapshot.parts:
            record = records.get(part.season)
            if record is None:
                continue
            session.add(
                PartRecord(
                    title_id=title_id, season_id=record.id, number=part.number, first_episode=part.first_episode,
                    episode_count=part.episode_count, shikimori_id=part.ids.shikimori, mal_id=part.ids.mal,
                    anilist_id=part.ids.anilist,
                )
            )
        for movie in snapshot.movies:
            record = MovieRecord(
                title_id=title_id, aired_on=movie.aired_on, aired_timing=movie.timing, released=movie.released,
                shikimori_id=movie.ids.shikimori, mal_id=movie.ids.mal, anilist_id=movie.ids.anilist,
            )
            title_texts.rename(record, movie.name, snapshot.language, snapshot.language)
            session.add(record)

    def _known(self, wanted: set[str]) -> Select:
        """An anime is known by its first season and also by every entry stored behind its seasons and films: when
        Shikimori adds a prequel, the franchise is still the same title (KI-2)."""
        return union_all(
            super()._known(wanted),
            select(PartRecord.shikimori_id, PartRecord.title_id).where(PartRecord.shikimori_id.in_(wanted)),
            select(MovieRecord.shikimori_id, MovieRecord.title_id).where(MovieRecord.shikimori_id.in_(wanted)),
        )

    def snapshot_ids(self, snapshot: Any) -> set[str]:
        """The first season, every part and every film of the chain."""
        return {
            snapshot.external_id,
            *(part.ids.shikimori for part in snapshot.parts),
            *(movie.ids.shikimori for movie in snapshot.movies),
        }

    def apply(self, due: DueTitle, snapshot: Any) -> int:
        """Put the anime's two sources together, compare with the stored seasons, queue events, store what is new."""
        now = self.ctx.now()
        with self.ctx.session_factory() as session:
            stored = storage.stored_snapshot(session, due.id, due.snapshot_source)
            observed_at = stored.observed_at
            stored_seasons = tuple(season for _, season in storage.load_seasons(session, due.id))
            gap = self.settings.part_gap(session)
            tz = self.settings.time_zone(session)
            title = session.get(Title, due.id)
            name = title.name if title.original_name in ("", title.name) else f"{title.name} ({title.original_name})"
            known = set(
                session.scalars(
                    select(PartRecord.shikimori_id).where(PartRecord.title_id == due.id, PartRecord.anilist_id.is_not(None))
                )
            )
            films = {
                m.shikimori_id: m.released
                for m in session.scalars(select(MovieRecord).where(MovieRecord.title_id == due.id))
            }
        known.update(p.ids.shikimori for p in snapshot.parts if p.ids.anilist)
        # a season is known by its first entry: what is stored is laid over the chain as it is now before the compare
        layout = anime_events.relayout(stored_seasons, snapshot.parts)
        previous = layout.seasons
        new_entries = {p.ids.shikimori for p in snapshot.parts} - layout.had
        old = series_events.ShowState.of(previous, {})
        assembled = anime_events.assemble(
            snapshot.seasons, snapshot.parts, snapshot.schedules, previous, now, known, new_entries, observed_at
        )
        new = series_events.ShowState.of(assembled.seasons, {}).keeping_known(old)
        detected = series_events.detect_events(
            due.id, name, old, new, observed_at, now, gap, anime_events.flavor(tz), assembled.late
        )
        detected += anime_events.detect_movie_events(due.id, name, films, snapshot.movies, observed_at.date())
        # events first: if storing the state fails, the next poll finds the same facts and the dedup key drops them
        found = self.record_all(due, detected, previous_look=observed_at)
        with self.ctx.write_session() as session:
            storage.relayout_records(session, due.id, layout.renumber, layout.dissolved)
            title_texts.renew_poster(session, due.id, snapshot.poster_path, snapshot.language)
            storage.sync_seasons(session, due.id, new.seasons, snapshot.seasons, snapshot.language)
            session.flush()
            self._sync_entries(session, due.id, snapshot)
            stored = storage.stored_snapshot(session, due.id, due.snapshot_source)
            stored.state = {**stored.state, **{k: v for k, v in snapshot.state().items() if v is not None}}
            stored.observed_at = now
            stored.next_check_at = now + series_events.check_interval(new, now)
            storage.refresh_status(session, session.get(Title, due.id), now)
            session.commit()
        return found

    @staticmethod
    def _sync_entries(session, title_id: int, snapshot: Any) -> None:
        """The source entries behind the seasons and the franchise films: new ones are stored, known ones learn the
        counts and the AniList ids found since. What is stored is never emptied by a source that stays silent."""
        seasons = {r.number: r.id for r in session.scalars(select(SeasonRecord).where(SeasonRecord.title_id == title_id))}
        rows = {p.shikimori_id: p for p in session.scalars(select(PartRecord).where(PartRecord.title_id == title_id))}
        taken_anilist = {p.anilist_id for p in rows.values() if p.anilist_id}
        # a known part whose entry moved to another season or number takes its new place; the place it leaves is free
        wanted = {}
        for part in snapshot.parts:
            row = rows.get(part.ids.shikimori)
            place = (seasons.get(part.season), part.number)
            if row is not None and place[0] is not None and place != (row.season_id, row.number):
                wanted[row.id] = place
        moves = _free_moves(wanted, {row.id: (row.season_id, row.number) for row in rows.values()})
        if len(moves) < len(wanted):
            logging.info(
                "title %s: parts %s keep their places, the places they move to are taken",
                title_id, sorted(set(wanted) - set(moves)),
            )
        taken_slots = {(p.season_id, p.number) for p in rows.values() if p.id not in moves} | set(moves.values())
        moving = [row for row in rows.values() if row.id in moves]
        for row in moving:
            row.number = -row.id  # out of the way first: the places may be exchanged
        session.flush()
        for row in moving:
            row.season_id, row.number = moves[row.id]
        for part in snapshot.parts:
            row = rows.get(part.ids.shikimori)
            if row is None:
                season_id = seasons.get(part.season)
                if season_id is None or (season_id, part.number) in taken_slots:
                    continue
                row = PartRecord(
                    title_id=title_id, season_id=season_id, number=part.number, first_episode=part.first_episode,
                    episode_count=part.episode_count, shikimori_id=part.ids.shikimori, mal_id=part.ids.mal,
                    anilist_id=None,
                )
                session.add(row)
                taken_slots.add((season_id, part.number))
            else:
                row.first_episode = part.first_episode
                row.episode_count = part.episode_count
            if row.anilist_id is None and part.ids.anilist and part.ids.anilist not in taken_anilist:
                row.anilist_id = part.ids.anilist
                taken_anilist.add(part.ids.anilist)

        films = {m.shikimori_id: m for m in session.scalars(select(MovieRecord).where(MovieRecord.title_id == title_id))}
        taken_anilist = {m.anilist_id for m in films.values() if m.anilist_id}
        shown = session.get(Title, title_id).language
        for film in snapshot.movies:
            row = films.get(film.ids.shikimori)
            if row is None:
                row = MovieRecord(
                    title_id=title_id, aired_on=film.aired_on, aired_timing=film.timing, released=film.released,
                    shikimori_id=film.ids.shikimori, mal_id=film.ids.mal, anilist_id=None,
                )
                title_texts.rename(row, film.name, snapshot.language, shown)
                session.add(row)
            else:
                title_texts.rename(row, film.name, snapshot.language, shown)
                if film.aired_on is not None:  # the date and its precision go together; a silent source keeps both
                    row.aired_on, row.aired_timing = film.aired_on, film.timing
                row.released = row.released or film.released  # a film does not become «announced» again
            if row.anilist_id is None and film.ids.anilist and film.ids.anilist not in taken_anilist:
                row.anilist_id = film.ids.anilist
                taken_anilist.add(film.ids.anilist)


Place = tuple[int, int]  # (season record, number of the part in it)


def _free_moves(wanted: Mapping[int, Place], places: Mapping[int, Place]) -> dict[int, Place]:
    """The moves of parts that may be made (KI-1): a part takes its new place only when the place is free after the
    moves. A part is held back while its new place is the place of a part that stays, or another part wants the same
    place too; holding one back may hold back the next, so it repeats until nothing changes. `places`: where every part
    stands now. Exchanges and chains of moves pass: the places they take are left by parts that move."""
    moves = dict(wanted)
    while True:
        staying = {place for row_id, place in places.items() if row_id not in moves}
        wanted_by = Counter(moves.values())
        held = {row_id for row_id, place in moves.items() if place in staying or wanted_by[place] > 1}
        if not held:
            return moves
        for row_id in held:
            del moves[row_id]
