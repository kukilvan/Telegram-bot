"""What the parts of the core read and write together in one session: a title's seasons and episodes, its stored
snapshots, and its status that follows from them. Helpers on a session someone else opened; the caller commits.

An episode is written and read with its moment and where that moment comes from (`timing`), always together. This is
the one place an approximate premiere stub (`month`, `year`) turns into a row and back: written at 00:00 UTC of the first
day of its period, read with no moment and its period (`Episode.rough`, spec 4.2 of 9.1d)."""

import logging
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, time
from typing import Any

from sqlalchemy import Row, Select, select

from app.language import Language
from app.tracker import progress, series_events, title_texts
from app.tracker import seasons as season_logic
from app.tracker.context import PRIMARY_ROLE
from app.tracker.kinds import is_seasonal
from app.tracker.models import EpisodeRecord, ExternalId, PartRecord, SeasonRecord, SourceSnapshot, Title
from app.tracker.release_dates import ReleaseDate


def _stored_moment(episode: season_logic.Episode) -> datetime | None:
    """The `air_at` of a row: the moment, or 00:00 UTC of the first day of an approximate premiere's period."""
    if episode.rough is not None:
        return datetime.combine(episode.rough.start, time.min)
    return episode.air_at


def _episode(row: EpisodeRecord | Row) -> season_logic.Episode:
    """A stored row (a record, or its columns `number`, `air_at`, `timing`) as the rules see it: an approximate premiere
    has no moment, only its period."""
    if row.timing.approximate and row.air_at is not None:
        return season_logic.Episode(row.number, None, row.timing, ReleaseDate.of_period(row.air_at.date(), row.timing))
    return season_logic.Episode(row.number, row.air_at, row.timing)


def store_seasons(
    session, title_id: int, seasons: Sequence[season_logic.Season], language: Language
) -> dict[int, SeasonRecord]:
    """The seasons of a new title, their names in `language`."""
    records = {}
    for season in seasons:
        if season.number < 1:  # specials are not seasons, whatever the source adapter let through
            continue
        record = SeasonRecord(title_id=title_id, number=season.number, episode_count=season.expected, watched=False)
        title_texts.rename(record, season.name, language, language)
        session.add(record)
        session.flush()
        session.add_all(
            EpisodeRecord(season_id=record.id, number=e.number, air_at=_stored_moment(e), timing=e.timing)
            for e in season.episodes
        )
        records[season.number] = record
    return records


def _season(
    record: SeasonRecord, episodes: Iterable[EpisodeRecord | Row], parts: Sequence[PartRecord]
) -> season_logic.Season:
    """A stored season as the rules see it; `parts` in the order of their numbers."""
    return season_logic.Season(
        number=record.number,
        name=record.name,
        expected=record.episode_count,
        episodes=tuple(
            sorted((_episode(e) for e in episodes), key=lambda e: e.number)
        ),
        cuts=tuple(season_logic.PartCut(p.first_episode, p.episode_count, p.shikimori_id) for p in parts),
        source_id=parts[0].shikimori_id if parts else None,  # the first part (smallest number) starts the season
    )


def load_seasons(session, title_id: int) -> list[tuple[SeasonRecord, season_logic.Season]]:
    records = session.scalars(select(SeasonRecord).where(SeasonRecord.title_id == title_id).order_by(SeasonRecord.number))
    loaded = []
    for record in records:
        episodes = session.scalars(select(EpisodeRecord).where(EpisodeRecord.season_id == record.id))
        parts = session.scalars(
            select(PartRecord).where(PartRecord.season_id == record.id).order_by(PartRecord.number)
        ).all()
        loaded.append((record, _season(record, episodes, parts)))
    return loaded


def load_seasons_of(session, title_ids: Select) -> dict[int, list[season_logic.Season]]:
    """The seasons of many titles (`title_ids`: a select of their numbers), in order, from three reads whatever their
    number: title → its seasons. The episodes, by far the most rows, are read as plain columns, not as records: the
    Список and the Лента read them at every opening."""
    records = session.scalars(
        select(SeasonRecord).where(SeasonRecord.title_id.in_(title_ids)).order_by(SeasonRecord.title_id, SeasonRecord.number)
    ).all()
    season_ids = select(SeasonRecord.id).where(SeasonRecord.title_id.in_(title_ids))
    episodes: dict[int, list[Row]] = {}
    columns = select(EpisodeRecord.season_id, EpisodeRecord.number, EpisodeRecord.air_at, EpisodeRecord.timing)
    for row in session.execute(columns.where(EpisodeRecord.season_id.in_(season_ids))):
        episodes.setdefault(row.season_id, []).append(row)
    parts: dict[int, list[PartRecord]] = {}
    for part in session.scalars(select(PartRecord).where(PartRecord.season_id.in_(season_ids)).order_by(PartRecord.number)):
        parts.setdefault(part.season_id, []).append(part)
    loaded: dict[int, list[season_logic.Season]] = {}
    for record in records:
        loaded.setdefault(record.title_id, []).append(_season(record, episodes.get(record.id, ()), parts.get(record.id, [])))
    return loaded


def relayout_records(
    session, title_id: int, renumber: Mapping[int, int], dissolved: Mapping[int, str | None]
) -> None:
    """Bring the stored seasons to the numbering the source has now. A season that starts no season any more is deleted
    with its episodes and parts (the database cascades), its mark and score with it, and the log says so. The others
    keep their record, their mark and their score and get the new number, through temporary ones: no two seasons of a
    title may share a number even for a moment."""
    records = {r.number: r for r in session.scalars(select(SeasonRecord).where(SeasonRecord.title_id == title_id))}
    name = session.get(Title, title_id).name
    for number, entry in dissolved.items():
        record = records.pop(number, None)
        if record is None:
            continue
        logging.warning(
            "Anime season dissolved: title %r, season %s, entry %s, watched mark: %s, score: %s",
            name, number, entry, record.watched, record.score,
        )
        session.delete(record)
    session.flush()
    moving = [(records[old], new) for old, new in renumber.items() if old != new and old in records]
    for record, _ in moving:
        record.number = -record.id
    session.flush()
    for record, new in moving:
        record.number = new
    session.flush()


def sync_seasons(
    session, title_id: int, seasons: Sequence[season_logic.Season], named: Iterable[season_logic.Season], language: Language
) -> None:
    """Bring the stored seasons and episodes to the given ones; the owner's «watched» marks stay. `named`: the seasons of
    the fresh snapshot, whose names are in `language`; one the source left out keeps its name."""
    names = {season.number: season.name for season in named}
    shown = session.get(Title, title_id).language
    records = {r.number: r for r in session.scalars(select(SeasonRecord).where(SeasonRecord.title_id == title_id))}
    for season in seasons:
        record = records.get(season.number)
        if record is None:
            record = SeasonRecord(title_id=title_id, number=season.number, episode_count=season.expected, watched=False)
            title_texts.rename(record, season.name, language, shown)
            session.add(record)
            session.flush()
        elif season.number in names:
            title_texts.rename(record, names[season.number], language, shown)
        record.episode_count = season.expected
        stored = {e.number: e for e in session.scalars(select(EpisodeRecord).where(EpisodeRecord.season_id == record.id))}
        for episode in season.episodes:
            if episode.number in stored:
                stored[episode.number].air_at = _stored_moment(episode)
                stored[episode.number].timing = episode.timing
            else:
                session.add(
                    EpisodeRecord(
                        season_id=record.id, number=episode.number, air_at=_stored_moment(episode), timing=episode.timing
                    )
                )
        listed = {e.number for e in season.episodes}
        for number, row in stored.items():
            if number not in listed:
                session.delete(row)


def any_marked(session, title_id: int) -> bool:
    """Whether a season of the title has the «watched» mark."""
    marked = select(SeasonRecord.id).where(SeasonRecord.title_id == title_id, SeasonRecord.watched.is_(True))
    return session.scalar(select(marked.exists()))


def own_snapshot(session, title_id: int) -> SourceSnapshot | None:
    """The snapshot of the title's own source: the one of its primary id."""
    return session.scalar(
        select(SourceSnapshot)
        .join(ExternalId, ExternalId.title_id == SourceSnapshot.title_id)
        .where(
            SourceSnapshot.title_id == title_id,
            ExternalId.role == PRIMARY_ROLE,
            SourceSnapshot.source == ExternalId.source,
        )
    )


def own_id(session, title_id: int, source_key: str) -> str | None:
    """The title's own id in the source `source_key` (its primary id there); None: it has none."""
    return session.scalar(
        select(ExternalId.external_id).where(
            ExternalId.title_id == title_id, ExternalId.source == source_key, ExternalId.role == PRIMARY_ROLE
        )
    )


def own_state(session, title_id: int) -> dict[str, Any]:
    """State from the title's own source (the archive's sequel snapshot holds no dates)."""
    snapshot = own_snapshot(session, title_id)
    return snapshot.state if snapshot else {}


def own_states_of(session, title_ids: Select) -> dict[int, dict[str, Any]]:
    """The states of the own sources of many titles (`title_ids`: a select of their numbers), in one read: title → state."""
    rows = session.execute(
        select(SourceSnapshot.title_id, SourceSnapshot.state)
        .join(ExternalId, ExternalId.title_id == SourceSnapshot.title_id)
        .where(
            ExternalId.role == PRIMARY_ROLE,
            SourceSnapshot.source == ExternalId.source,
            SourceSnapshot.title_id.in_(title_ids),
        )
    )
    return {title_id: state for title_id, state in rows}


def sequel_snapshot(session, title_id: int, sequel_key: str | None) -> SourceSnapshot | None:
    """The snapshot of the title's sequel check (a watched movie has one): the one of the sequel source of its kind,
    `sequel_key` (None: the kind has no sequel source, so no such snapshot). A snapshot of any other source, the
    prices of a game, is not it (spec 7.4 of part 6.2)."""
    return snapshot_of(session, title_id, sequel_key) if sequel_key is not None else None


def snapshot_of(session, title_id: int, source: str) -> SourceSnapshot | None:
    """The title's snapshot of `source` (the prices of a game, its follow-up check…); None — it has none."""
    return session.scalar(
        select(SourceSnapshot).where(SourceSnapshot.title_id == title_id, SourceSnapshot.source == source)
    )


def drop_sequel_check(session, title_id: int, sequel_key: str | None) -> None:
    """Stop looking for the title's sequels: its sequel snapshot goes. The next «Посмотрел» starts the check anew, and
    its first look again only records the collection."""
    snapshot = sequel_snapshot(session, title_id, sequel_key)
    if snapshot is not None:
        session.delete(snapshot)


def stored_snapshot(session, title_id: int, source: str) -> SourceSnapshot:
    return session.scalars(
        select(SourceSnapshot).where(SourceSnapshot.title_id == title_id, SourceSnapshot.source == source)
    ).one()


def refresh_status(session, title: Title, now: datetime) -> None:
    """Give a seasonal title the status that follows from its season marks and the state of the show."""
    if not is_seasonal(title.kind):
        return
    loaded = load_seasons(session, title.id)
    outcome = progress.series_status(
        title.status,
        (season for _, season in loaded),
        {record.number for record, _ in loaded if record.watched},
        series_events.is_closed(own_state(session, title.id).get("show_status")),
        now,
    )
    if outcome is None:
        return
    if outcome.status != title.status:
        title.status = outcome.status
        title.status_changed_at = now
    title.tracking_enabled = outcome.tracking
