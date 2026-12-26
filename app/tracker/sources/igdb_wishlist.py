"""Which game of IGDB a number of the Steam wishlist means (pure): the query by many Steam numbers at once, the records of each number in the order of choice, the texts of Steam.

Spec 4.2 of stage 6.6. A record counts for a number only when its `external_games` has an entry of Steam with exactly
that number: the filter of IGDB may match the two conditions on different entries. Several records of one number stand
the game itself first, then the more popular, then the smaller id (`rank`, given by `igdb_games`, which asks and parses);
the one already in the list goes before them all, but that is the core's to know."""

import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.tracker.sources.igdb_records import GameSnapshot

STEAM_SOURCE = 1  # `external_game_source` of IGDB: the number of the app in Steam
MAX_RECORDS = 500  # the biggest `limit` of IGDB; without one it answers with 10 records


@dataclass(frozen=True)
class SteamMatch:
    """What is known of a Steam number: its name in Steam (None: Steam did not say) and the games of IGDB that have it,
    the best first; none — IGDB does not know the number."""

    name: str | None = None
    snapshots: tuple["GameSnapshot", ...] = ()


def by_steam_query(fields: str, app_ids: Sequence[str]) -> str:
    """The query for the records of all these Steam numbers in one request, any type of record."""
    uids = ",".join(f'"{int(app_id)}"' for app_id in app_ids)
    return (
        f"{fields}where external_games.uid = ({uids}) & external_games.external_game_source = {STEAM_SOURCE}; "
        f"limit {MAX_RECORDS};"
    )


def steam_numbers(record: dict[str, Any]) -> set[str]:
    """The Steam numbers of a record (soft: an answer of a service)."""
    entries = record.get("external_games")
    return {
        str(entry.get("uid")).strip() for entry in (entries if isinstance(entries, list) else ())
        if isinstance(entry, dict) and entry.get("external_game_source") == STEAM_SOURCE
    }


def steam_texts(items: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Number → `name` and `short_description` of the records of `GetItems` (`basic=True`), as `appdetails` names them.
    Soft: only a help, a record without them says nothing."""
    texts: dict[str, dict[str, Any]] = {}
    for item in items:
        info = item.get("basic_info")
        description = info.get("short_description") if isinstance(info, dict) else None
        texts.setdefault(str(item.get("appid") or item.get("id")), {"name": item.get("name"), "short_description": description})
    return texts


def matches(
    records: Iterable[Any], items: Iterable[dict[str, Any]], app_ids: Sequence[str],
    rank: Callable[[dict[str, Any]], Any], parse: Callable[[dict[str, Any], dict[str, Any] | None], "GameSnapshot"],
) -> dict[str, SteamMatch]:
    """Every one of `app_ids` → what is known of it, from the records of IGDB and the items of Steam. A record that
    cannot be read is left out, with its traceback in the log: it must not cost the others."""
    known = [(record, steam_numbers(record)) for record in records if isinstance(record, dict) and "id" in record]
    texts = steam_texts(items)
    found = {}
    for app_id in app_ids:
        text = texts.get(app_id, {})
        snapshots = []
        for record in sorted((record for record, numbers in known if app_id in numbers), key=rank):
            try:
                snapshots.append(parse(record, text))
            except Exception:
                logging.exception("igdb: the record %s cannot be read", record["id"])
        name = text.get("name")
        found[app_id] = SteamMatch(name.strip() or None if isinstance(name, str) else None, tuple(snapshots))
    return found
