"""Which Steam number of a game is its own when IGDB lists several (pure): the numbers of the records and the choice by what Steam says each is.

Spec 3 of stage 6.7 (KI-111). IGDB can list a demo, a beta or an additional app beside the game, in no order to rely
on. `GetItems` says what each number is (`igdb_games` asks it, in English): among those Steam calls a game (`success` 1,
`type` 0) the first one named as the record (`candidates.name_key`), else the first of them, else — none is a game — the
first number of IGDB. A number that has no record in the answer is not «no game»: Steam did not say, and without a game
named as the record nothing is chosen. A record with one number or none has nothing to choose."""

from collections.abc import Iterable, Mapping, Sequence, Set
from typing import Any

from app.tracker.candidates import name_key
from app.tracker.sources.igdb_wishlist import STEAM_SOURCE

_GAME = 0  # `type` of `GetItems`: a game (1 is a demo, 14 an additional app)


def numbers_of(record: Mapping[str, Any]) -> tuple[str, ...]:
    """The Steam numbers of a record, digits only, in the order of IGDB, without repeats (soft: an answer of a
    service)."""
    entries = record.get("external_games")
    found = (
        str(entry.get("uid") or "").strip() for entry in (entries if isinstance(entries, list) else ())
        if isinstance(entry, dict) and entry.get("external_game_source") == STEAM_SOURCE
    )
    return tuple(dict.fromkeys(uid for uid in found if uid.isascii() and uid.isdigit()))


def several(records: Iterable[Any]) -> dict[Any, tuple[str, tuple[str, ...]]]:
    """Record number → its name and Steam numbers, of the records that have more than one."""
    found = {}
    for record in records:
        if isinstance(record, dict) and "id" in record and len(numbers := numbers_of(record)) > 1:
            found[record["id"]] = (str(record.get("name") or ""), numbers)
    return found


def _chosen(name: str, numbers: Sequence[str], games: Mapping[str, str], answered: Set[str]) -> str | None:
    real = [number for number in numbers if number in games]
    named = [number for number in real if name_key(games[number]) == name_key(name)]
    if not named and not set(numbers) <= answered:
        return None
    return (named or real or numbers)[0]


def choose(records: Mapping[Any, tuple[str, tuple[str, ...]]], items: Iterable[Mapping[str, Any]]) -> dict[Any, str]:
    """Record number → the number of the game itself, for the records of `several`, by the records of `GetItems`. A
    record is left out when Steam did not say enough of its numbers to choose."""
    by_number = {str(item.get("appid") or item.get("id")): item for item in items}
    games = {
        number: str(item.get("name") or "")
        for number, item in by_number.items() if item.get("success") == 1 and item.get("type") == _GAME
    }
    found = {key: _chosen(name, numbers, games, by_number.keys()) for key, (name, numbers) in records.items()}
    return {key: number for key, number in found.items() if number is not None}
