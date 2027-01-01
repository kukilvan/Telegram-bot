"""The JSON document of the export «Всё (JSON)»: every table the owner's data lives in, read from one session.

Version 1 of the shape of spec 3.2 of stage 7.1. The owner's data is exported (titles with their sources, seasons with
episodes and parts, franchise movies, platforms, the price history, the settings, «Входящие»); the app's working state is
left out on purpose (source snapshots, events, the delivery queue, the choice memory and the pictures of «Входящие», the
tables of the Steam wishlist and library: the profile, the games seen in the wishlist, the games of the library). The
names are those of the language of now; the texts in the other one (`title_texts`, the `names` of seasons and films) are not
in it: the sources give them again. What only a kind knows about its titles (a game's
base game) is asked of the poller of the kind (`Poller.export_extras`). Reads only: the caller opened the session, so
the whole document is one picture of the database.
"""

import logging
from collections import defaultdict
from datetime import datetime, tzinfo
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, text

from app.tracker import russian_pause, scores
from app.tracker.cards import status_word
from app.tracker.export_rows import FORMAT, VERSION, day_text, moment_text, zone_name
from app.tracker.models import (
    EpisodeRecord, ExternalId, GamePlatformRecord, InboxRecord, InboxState, MovieRecord, PartRecord, PriceRecord, SeasonRecord,
    SettingRecord, Title, TitleKind,
)
from app.tracker.release_dates import ReleaseDate

if TYPE_CHECKING:
    from app.tracker.polling import Pollers


def _label(value: int | None) -> str | None:
    """The label of a stored score; a value off the scale (a spoiled row) is no score, and the log says so."""
    if value is None:
        return None
    try:
        return scores.label(value)
    except ValueError:
        logging.warning("export: a stored score is off the scale and is left out: %r", value)
        return None


def _by(rows, key) -> dict[int, list]:
    grouped: dict[int, list] = defaultdict(list)
    for row in rows:
        grouped[key(row)].append(row)
    return grouped


def _episode(row: EpisodeRecord, tz: tzinfo) -> dict[str, Any]:
    """An episode: its moment; an approximate premiere has none, only its period («2027-01», «2027»; spec 4.5 of 9.1d)."""
    if row.timing.approximate and row.air_at is not None:
        period = ReleaseDate.of_period(row.air_at.date(), row.timing)
        return {"number": row.number, "air_at": None, "approximate": period.text}
    return {"number": row.number, "air_at": moment_text(row.air_at, tz)}


def _movie(row: MovieRecord) -> dict[str, Any]:
    """A franchise film: its day; one known by its month or year has none, only its period («2027-03», «2027»; KI-85)."""
    if row.aired_timing is not None and row.aired_on is not None:
        return {"name": row.name, "aired_on": None, "approximate": row.aired.text, "released": row.released}
    return {"name": row.name, "aired_on": day_text(row.aired_on), "released": row.released}


def _seasons(session, tz: tzinfo) -> dict[int, list[dict[str, Any]]]:
    """The seasons of every title with their episodes and parts: title number → seasons by number."""
    episodes = _by(session.scalars(select(EpisodeRecord).order_by(EpisodeRecord.season_id, EpisodeRecord.number)),
                   lambda e: e.season_id)
    parts = _by(session.scalars(select(PartRecord).order_by(PartRecord.season_id, PartRecord.number)),
                lambda p: p.season_id)
    seasons: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for s in session.scalars(select(SeasonRecord).order_by(SeasonRecord.title_id, SeasonRecord.number)):
        seasons[s.title_id].append({
            "number": s.number, "name": s.name, "episode_count": s.episode_count, "watched": s.watched,
            "score": _label(s.score),
            "episodes": [_episode(e, tz) for e in episodes.get(s.id, [])],
            "parts": [
                {"number": p.number, "first_episode": p.first_episode, "episode_count": p.episode_count}
                for p in parts.get(s.id, [])
            ],
        })
    return seasons


def _extras(session, titles: list[Title], pollers: "Pollers") -> dict[int, dict[str, Any]]:
    """What the pollers add to their titles' objects (`Poller.export_extras`), asked once of each kind present."""
    by_kind: dict[TitleKind, list[int]] = defaultdict(list)
    for title in titles:
        by_kind[title.kind].append(title.id)
    extras: dict[int, dict[str, Any]] = {}
    for kind, title_ids in by_kind.items():
        extras.update(pollers.reader_of(kind).export_extras(session, title_ids))
    return extras


def _titles(session, tz: tzinfo, pollers: "Pollers") -> list[dict[str, Any]]:
    titles = list(session.scalars(select(Title).order_by(Title.id)))
    seasons = _seasons(session, tz)
    sources = _by(session.scalars(select(ExternalId).order_by(ExternalId.id)), lambda e: e.title_id)
    movies = _by(session.scalars(select(MovieRecord).order_by(MovieRecord.id)), lambda m: m.title_id)
    platforms = _by(session.scalars(select(GamePlatformRecord).order_by(GamePlatformRecord.id)), lambda p: p.title_id)
    prices = _by(session.scalars(select(PriceRecord).order_by(PriceRecord.seen_at, PriceRecord.id)), lambda p: p.title_id)
    extras = _extras(session, titles, pollers)
    return [
        {
            "id": t.id, "kind": t.kind.value, "name": t.name, "original_name": t.original_name, "year": t.year,
            "genres": list(t.genres or []), "overview": t.overview, "poster": t.poster_path,
            "status": t.status.value, "status_label": status_word(t.kind, t.status), "score": _label(t.score),
            "tracking": t.tracking_enabled, "added_at": moment_text(t.added_at, tz),
            "status_changed_at": moment_text(t.status_changed_at, tz), "restored_at": moment_text(t.restored_at, tz),
            "sources": [{"source": e.source, "id": e.external_id} for e in sources.get(t.id, [])],
            "seasons": seasons.get(t.id, []),
            "franchise_movies": [_movie(m) for m in movies.get(t.id, [])],
            "platforms": [{"platform": p.platform, "playing": p.playing} for p in platforms.get(t.id, [])],
            "expansion_of": extras.get(t.id, {}).get("expansion_of"),
            "price_history": [
                {
                    "seen_at": moment_text(p.seen_at, tz), "country": p.country, "currency": p.currency,
                    "final": p.final, "original": p.original, "pct": p.pct,
                }
                for p in prices.get(t.id, [])
            ],
        }
        for t in titles
    ]


def _inbox(session, tz: tzinfo) -> list[dict[str, Any]]:
    """Every inbox item but the removed ones, the newest first, without the fields only the app works with. The choice
    memory is not exported: it is the app's own working data."""
    rows = session.scalars(
        select(InboxRecord)
        .where(InboxRecord.state != InboxState.REMOVED)
        .order_by(InboxRecord.received_at.desc(), InboxRecord.id.desc())
    )
    return [
        {
            "id": i.id, "state": i.state.value, "reason": i.reason.value if i.reason else None,
            "kind": i.kind.value if i.kind else None, "text": i.text, "links": list(i.links or []),
            "post_url": i.post_url, "received_at": moment_text(i.received_at, tz), "moved_at": moment_text(i.moved_at, tz),
        }
        for i in rows
    ]


def document(session, tz: tzinfo, now: datetime, pollers: "Pollers") -> dict[str, Any]:
    """The whole export as plain values (`now`: naive UTC). All reads go through the one session."""
    revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar()
    return {
        "format": FORMAT, "version": VERSION, "exported_at": moment_text(now, tz), "time_zone": zone_name(tz),
        "database_revision": revision,
        "titles": _titles(session, tz, pollers),
        "settings": {
            row.key: row.value for row in session.scalars(
                select(SettingRecord).where(SettingRecord.key != russian_pause.SETTING).order_by(SettingRecord.key)
            )
        },
        "inbox": _inbox(session, tz),
    }
