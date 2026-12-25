"""IGDB adapter for games: search suggestions and the game snapshot, with the Russian texts of Steam when a game is added.

Parsing is pure (response in, data out) and is tested on saved real responses. The network clients (`IGDBProvider`,
`SteamProvider`) are passed in, so the adapter never talks to the network itself.

Only the games themselves count (spec 4.2 of part 6.1): a main game, a standalone expansion, a remake, a remaster, an
expanded game and a port, and a record that is no edition of another game (`version_parent`). DLC, bundles, mods,
updates, episodes and every edition are left out. The search of an inbox item also takes an expansion (2) and an update
(14), marked `expansion` (spec 4.4 of stage 9.2b: «Sea of Sorrow» is an update). A suggestion's popularity is
`hypes + total_rating_count` (a missing field is 0). A link sent to the bot is looked up by its record itself (its number
in IGDB or the number of its app in Steam or in the Meta store, `external_games`): any type of record counts there.

The own query also asks the languages of the game, read by `igdb_russian`. A record with several Steam numbers gets
the number of the game itself by what Steam says each is (`steam_numbers`, spec 3 of stage 6.7).

The videos of games are asked apart, only for «Трейлер»: all the games of a pack in one request (`igdb_videos`).
"""

import html
import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from itertools import batched
from typing import Any

from app.providers.steam import MAX_ITEMS, SteamError
from app.tracker.errors import SourceNotConfigured
from app.tracker.games import EXPANSION, STANDALONE, GameState, Parent
from app.tracker.models import TitleKind
from app.tracker.platforms import IGDB_LABELS
from app.tracker.sources import steam_numbers
from app.tracker.sources.dates import response_day_of_timestamp
from app.tracker.sources.igdb_companies import Companies, askable, companies_query, company_keys
from app.tracker.sources.igdb_dates import first_release, read_releases
from app.tracker.sources.igdb_genres import GENRES
from app.tracker.sources.igdb_russian import russian_support
from app.tracker.sources.igdb_videos import game_trailer
from app.tracker.sources.igdb_wishlist import STEAM_SOURCE, SteamMatch, by_steam_query, matches
from app.tracker.sources.tmdb_movies import Suggestion
from app.tracker.videos import TrailerAsk

SOURCE_KEY = "igdb"

# `game_type` of IGDB: 0 main game, 4 standalone expansion, 8 remake, 9 remaster, 10 expanded game, 11 port
GAME_TYPES = (0, 4, 8, 9, 10, 11)
EXPANSION_TYPES = (2, 14)  # 2 expansion, 14 update: in the search of an inbox item only, marked `expansion`
INBOX_TYPES = tuple(sorted(GAME_TYPES + EXPANSION_TYPES))


def _only(types: tuple[int, ...]) -> str:
    return f"where game_type = ({','.join(map(str, types))}) & version_parent = null"


_SUGGESTION_FIELDS = (
    "fields name,game_type,version_parent,first_release_date,platforms,cover.image_id,hypes,total_rating_count,"
    "alternative_names.name,alternative_names.comment,release_dates.date,release_dates.date_format,release_dates.y,"
    "release_dates.m; "
)
SEARCH_QUERY = 'search "{query}"; ' + _SUGGESTION_FIELDS + f"{_only(GAME_TYPES)}; limit 10;"
INBOX_SEARCH_QUERY = 'search "{query}"; ' + _SUGGESTION_FIELDS + f"{_only(INBOX_TYPES)}; limit 10;"
# a link sent to the bot names the record itself, so any type of record counts (an expansion is followed too, ADR 0011)
BY_ID_QUERY = _SUGGESTION_FIELDS + "where id = {id};"
_BY_STORE = _SUGGESTION_FIELDS + 'where external_games.uid = "{{uid}}" & external_games.external_game_source = {}; limit 10;'
BY_STEAM_QUERY, BY_META_QUERY = _BY_STORE.format(1), _BY_STORE.format(28)  # `STEAM_SOURCE`, `META_STORE_SOURCE`
_GAME_FIELDS = (
    "fields name,url,game_type,version_parent,parent_game.name,first_release_date,summary,genres.name,cover.image_id,platforms,"
    "alternative_names.name,alternative_names.comment,release_dates.date,release_dates.date_format,release_dates.y,"
    "release_dates.m,release_dates.platform,release_dates.release_region,release_dates.status,external_games.uid,"
    "external_games.external_game_source,external_games.url,language_supports.language,"
    "language_supports.language_support_type; "
)
GAME_QUERY = _GAME_FIELDS + "where id = {id};"
_WISHLIST_FIELDS = _GAME_FIELDS.replace("fields ", "fields hypes,total_rating_count,", 1)  # and the popularity
# without a `limit` IGDB answers with 10 records at most
TRAILERS_QUERY = "fields first_release_date,name,videos.name,videos.video_id; where id = ({ids}); limit {limit};"

# `external_game_source`; that of Steam is `STEAM_SOURCE`
PS_STORE_SOURCE = 36  # «Playstation Store US»: the number of the concept
META_STORE_SOURCE = 28  # «Oculus»: the number of the app in the Meta store

COVER_URL = "https://images.igdb.com/igdb/image/upload/t_cover_big/{}.jpg"

_RUSSIAN_LETTER = re.compile("[А-Яа-яЁё]")
_TAG = re.compile(r"<[^>]*>")
_SPACES = re.compile(r"\s+")


@dataclass(frozen=True)
class GameSnapshot:
    """What IGDB (and Steam, when the game is added) knows about a game right now."""

    external_id: str
    name: str
    original_name: str
    year: int | None
    genres: list[str] = field(default_factory=list)
    poster_path: str | None = None  # the whole address of the cover
    overview: str | None = None
    game: GameState = field(default_factory=GameState)  # the dates and the numbers of the stores
    steam_unsure: bool = False  # several Steam numbers and Steam did not say which is the game: the first of IGDB

    def state(self) -> dict[str, Any]:
        """The part that changes over time, as JSON-ready data (stored as the source snapshot)."""
        return self.game.state()


def clean_query(query: str) -> str:
    """`"` and `\\` do not change what IGDB finds, but break the text of the query."""
    return query.replace('"', "").replace("\\", "").strip()


def is_game(item: dict[str, Any], types: tuple[int, ...] = GAME_TYPES) -> bool:
    """One of the games themselves (of `types`), not an edition of another one: checked again on the answer, the
    filter of the query may not have worked."""
    return item.get("game_type") in types and item.get("version_parent") is None


def russian_name(item: dict[str, Any]) -> str | None:
    """The first alternative name IGDB marks as Russian («Russian title», «Russian Title»)."""
    for alternative in item.get("alternative_names") or []:
        if "russian" in str(alternative.get("comment") or "").casefold() and alternative.get("name"):
            return alternative["name"]
    return None


def cover_url(item: dict[str, Any]) -> str | None:
    image_id = (item.get("cover") or {}).get("image_id")
    return COVER_URL.format(image_id) if image_id else None


def platform_line(platforms: list[Any] | None) -> str | None:
    """«ПК, PS5, PS4, Xbox Series X|S, Xbox One, Switch 2, Switch, Meta Quest»: the platforms the tracker knows, in that
    order, each label once (ПК for 6 and SteamVR 163, Meta Quest for any of its headsets); None when the game has none."""
    present = set(platforms or ())
    labels = dict.fromkeys(str(label) for number, label in IGDB_LABELS.items() if number in present)
    return ", ".join(labels) or None


def _release_year(item: dict[str, Any]) -> int | None:
    day = response_day_of_timestamp(item.get("first_release_date"))
    return day.year if day else None


def _count(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def popularity(item: dict[str, Any]) -> float:
    """`hypes + total_rating_count` of a record; a missing field or garbage is 0 (soft)."""
    return _count(item.get("hypes")) + _count(item.get("total_rating_count"))


def _suggestion(item: dict[str, Any]) -> Suggestion:
    return Suggestion(
        kind=TitleKind.GAME,
        external_id=str(item["id"]),
        name=russian_name(item) or item.get("name") or "",
        original_name=item.get("name") or "",
        year=_release_year(item),
        poster_path=cover_url(item),
        details=platform_line(item.get("platforms")),
        released=first_release(item),
        other_names=tuple(
            alternative["name"] for alternative in item.get("alternative_names") or []
            if isinstance(alternative, dict) and isinstance(alternative.get("name"), str) and alternative["name"]
        ),
        popularity=popularity(item),
        expansion=item.get("game_type") in EXPANSION_TYPES,
    )


def parse_search(results: list[dict[str, Any]], expansions: bool = False) -> list[Suggestion]:
    """The games of a search answer; `expansions`: the expansions and updates too (the search of an inbox item)."""
    return [_suggestion(item) for item in results if is_game(item, INBOX_TYPES if expansions else GAME_TYPES)]


def parse_records(results: list[dict[str, Any]]) -> list[Suggestion]:
    """The records a link names (by its number in IGDB or in Steam): any type, an expansion included."""
    return [_suggestion(item) for item in results if isinstance(item, dict) and "id" in item]


def known_platforms(numbers: Any) -> tuple[int, ...]:
    """The `platforms` of an answer the tracker knows, ascending (garbage and the others are left out)."""
    return tuple(sorted({number for number in numbers or () if number in IGDB_LABELS}))


def _store_id(external: list[dict[str, Any]] | None, source: int, digits: bool = False) -> str | None:
    """`digits`: only a number counts — it goes into an address, and with anything else the link is a search."""
    for entry in external or ():
        if entry.get("external_game_source") == source:
            uid = str(entry.get("uid") or "").strip()
            return uid if uid and (uid.isdigit() or not digits) else None
    return None


# `game_type` of an expansion (spec 3.3 of stage 6.3): 2 and 14 (an update, 4.4 of 9.2b) need their game, 4 is played
# alone
_EXPANSION_TYPES = {2: EXPANSION, 14: EXPANSION, 4: STANDALONE}


def expansion_type(raw: dict[str, Any]) -> str | None:
    """What kind of expansion the record's `game_type` says (`EXPANSION`, `STANDALONE`), None — none; soft."""
    game_type = raw.get("game_type")
    return _EXPANSION_TYPES.get(game_type) if isinstance(game_type, int) else None


def parent_of(raw: dict[str, Any]) -> Parent | None:
    """`parent_game` as `{id, name}`; anything else is no parent (soft: an answer of a service)."""
    parent = raw.get("parent_game")
    if not isinstance(parent, dict) or isinstance(parent.get("id"), bool) or not isinstance(parent.get("id"), int):
        return None
    name = parent.get("name")
    return Parent(str(parent["id"]), name) if isinstance(name, str) and name else None


def expansion_with_parent(raw: dict[str, Any]) -> tuple[str | None, Parent | None]:
    """The record's own kind of expansion and its parent, set together or not at all (`GameState`): a remaster, a
    remake, a port has a parent too, so «expansion» is decided by the type. The one reading of the own snapshot's
    poll and of the follow-up check (KI-52)."""
    parent = parent_of(raw)
    expansion = expansion_type(raw) if parent is not None else None
    return expansion, parent if expansion is not None else None


def parse_state(raw: dict[str, Any], number: str | None = None) -> GameState:
    """`number`: the Steam number chosen among several (`steam_numbers`); None — the first of IGDB."""
    external = raw.get("external_games")
    expansion, parent = expansion_with_parent(raw)
    return GameState(
        steam_id=number or _store_id(external, STEAM_SOURCE),
        ps_concept=_store_id(external, PS_STORE_SOURCE, digits=True),
        meta_store_id=_store_id(external, META_STORE_SOURCE, digits=True),
        platforms=known_platforms(raw.get("platforms")),
        releases=read_releases(raw.get("release_dates")),
        expansion=expansion,
        parent=parent,
        russian=russian_support(raw),
        igdb_url=raw["url"] if isinstance(raw.get("url"), str) and raw["url"] else None,
    )


def _russian(text: Any) -> bool:
    return isinstance(text, str) and bool(_RUSSIAN_LETTER.search(text))


def plain_text(description: str) -> str:
    """The description of Steam as text: no HTML tags, `&quot;` and the like opened, spaces squeezed."""
    return _SPACES.sub(" ", html.unescape(_TAG.sub(" ", description))).strip()


def parse_game(raw: dict[str, Any], steam: dict[str, Any] | None = None, number: str | None = None) -> GameSnapshot:
    """The snapshot of a game. `steam` — the details of its app in Steam (only when the game is added): its name counts
    when IGDB has no Russian one and it has Russian letters, its description when it has Russian letters (spec 4.4)."""
    steam = steam or {}
    steam_name, steam_description = steam.get("name"), steam.get("short_description")
    name = russian_name(raw) or (steam_name if _russian(steam_name) else None) or raw.get("name") or ""
    overview = plain_text(steam_description) if _russian(steam_description) else None
    return GameSnapshot(
        external_id=str(raw["id"]),
        name=name,
        original_name=raw.get("name") or "",
        year=_release_year(raw),
        genres=[GENRES.get(genre["name"], genre["name"]) for genre in raw.get("genres") or [] if genre.get("name")],
        poster_path=cover_url(raw),
        overview=overview or raw.get("summary") or None,
        game=parse_state(raw, number),
    )


class IgdbGameSource:
    """Game source of the tracker core, on top of an `IGDBProvider`-like client and, for adding, a `SteamProvider`-like
    one. Without the keys of IGDB every request raises `SourceNotConfigured` before the network."""

    source_key = SOURCE_KEY
    searches_expansions = True  # `suggest(expansions=True)`: the search of an inbox item (4.4 of 9.2b)
    TRAILERS_PER_REQUEST = 50

    def __init__(self, provider, steam=None, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._provider = provider
        self._steam = steam
        self._clock = clock  # the core's clock (aware): whether a release is still ahead, for the trailer

    def _check_keys(self) -> None:
        if not self._provider.enabled:
            raise SourceNotConfigured("IGDB_CLIENT_ID or IGDB_CLIENT_SECRET is empty")

    async def suggest(self, query: str, expansions: bool = False) -> list[Suggestion]:
        """Goes at once, ahead of the paced requests of the polling; a query of nothing but quotes asks nothing.
        `expansions`: the search of an inbox item, the expansions and updates too (`INBOX_SEARCH_QUERY`)."""
        self._check_keys()
        cleaned = clean_query(query)
        if not cleaned:
            return []
        body = (INBOX_SEARCH_QUERY if expansions else SEARCH_QUERY).format(query=cleaned)
        return parse_search(await self._provider.games(body, at_once=True), expansions)

    async def suggest_by_id(self, external_id: str) -> Suggestion | None:
        """The game of this IGDB number as a suggestion; None when IGDB has none. Goes at once."""
        self._check_keys()
        found = parse_records(await self._provider.games(BY_ID_QUERY.format(id=int(external_id)), at_once=True))
        return found[0] if found else None

    async def suggest_by_steam(self, app_id: str) -> list[Suggestion]:
        """The games IGDB knows by this number of an app in Steam (`external_games`, source 1), in one request; usually
        one, none for an app IGDB does not know. Goes at once."""
        self._check_keys()
        return parse_records(await self._provider.games(BY_STEAM_QUERY.format(uid=int(app_id)), at_once=True))

    async def suggest_by_meta(self, store_id: str) -> list[Suggestion]:
        """The games IGDB knows by this number of an app in the Meta store (`external_games`, source 28), in one
        request; none for an app IGDB does not know. Goes at once."""
        self._check_keys()
        return parse_records(await self._provider.games(BY_META_QUERY.format(uid=int(store_id)), at_once=True))

    async def companies(self, names: Sequence[str]) -> Companies:
        """The name keys of those `names` that are companies of IGDB (`igdb_companies`), in one request that goes at
        once; none to ask (a name with a quote is not asked) — no request."""
        self._check_keys()
        asked = list(dict.fromkeys(name for name in names if askable(name)))
        if not asked:
            return Companies()
        return company_keys(asked, await self._provider.companies(companies_query(asked)))

    async def steam_name(self, app_id: str) -> str | None:
        """The name Steam gives its app (`appdetails`): what the bot searches by when IGDB does not know the number.
        None when Steam has no such app or fails (Steam is only a help here)."""
        details = await self._steam.app_details(app_id) if self._steam else None
        name = details.get("name") if isinstance(details, dict) else None
        return name.strip() if isinstance(name, str) and name.strip() else None

    async def trailers(self, asks: Sequence[TrailerAsk]) -> dict[TrailerAsk, str | None]:
        """The trailer of each game as an id of YouTube; None — IGDB has none. One request for all, goes at once."""
        self._check_keys()
        ids = dict.fromkeys(int(ask.external_ids[0]) for ask in asks)
        query = TRAILERS_QUERY.format(ids=",".join(map(str, ids)), limit=len(ids))
        records = await self._provider.games(query, at_once=True)
        known = {str(record.get("id")): record for record in records if isinstance(record, dict)}
        today = self._clock().date()
        return {
            ask: game_trailer(known[ask.external_ids[0]], today) if ask.external_ids[0] in known else None
            for ask in asks
        }

    async def _raw(self, external_id: str) -> dict[str, Any] | None:
        self._check_keys()
        found = await self._provider.games(GAME_QUERY.format(id=int(external_id)))
        return found[0] if found else None

    async def _numbers(self, records: Sequence[Any]) -> tuple[dict[Any, str], bool]:
        """Record number → the Steam number of the game itself, for the records with several (`steam_numbers`): Steam is
        asked what they are, 100 a request, and nothing when no record has several. True: Steam did not say of all."""
        if not (several := steam_numbers.several(records)) or not self._steam:
            return {}, bool(several)
        asked = list(dict.fromkeys(number for _, numbers in several.values() for number in numbers))
        items: list[dict[str, Any]] = []
        try:
            for pack in batched(asked, MAX_ITEMS):
                items += await self._steam.store_items(pack, "US", language="english", basic=True)
        except SteamError as exc:
            logging.info("Steam did not say which number is the game, IGDB games %s: %r", list(several), exc)
            return {}, True
        chosen = steam_numbers.choose(several, items)
        return chosen, len(chosen) < len(several)

    async def snapshot(self, external_id: str) -> GameSnapshot | None:
        """None when IGDB has no game at this id. The polling: the name and the description stay as they were added."""
        raw = await self._raw(external_id)
        if not raw:
            return None
        numbers, unsure = await self._numbers([raw])
        return replace(parse_game(raw, number=numbers.get(raw.get("id"))), steam_unsure=unsure)

    async def snapshot_to_add(self, external_id: str) -> GameSnapshot | None:
        """The snapshot with the Russian name and description of Steam: asked only here, when the game is added, and
        only when IGDB knows its app in Steam. Steam failing is no failure: the game is added by what IGDB knows."""
        raw = await self._raw(external_id)
        if not raw:
            return None
        number = (await self._numbers([raw]))[0].get(raw.get("id"))  # before the texts: a demo has its own
        steam_id = parse_state(raw, number).steam_id
        details = await self._steam.app_details(steam_id) if steam_id and self._steam else None
        return parse_game(raw, details, number)

    async def snapshots_by_steam(self, app_ids: Sequence[str]) -> dict[str, SteamMatch]:
        """The games of these Steam numbers (at most 100) as they are added, with Steam's Russian texts: one paced request
        to IGDB and one to Steam for all (`igdb_wishlist`). Steam failing is no failure, as above."""
        self._check_keys()
        records = await self._provider.games(by_steam_query(_WISHLIST_FIELDS, app_ids))
        try:
            items = await self._steam.store_items(app_ids, "US", basic=True) if self._steam else []
        except SteamError as exc:
            logging.info("Steam gave no texts of %d games: %r", len(app_ids), exc)
            items = []
        numbers, _ = await self._numbers(records)
        return matches(
            records, items, app_ids, lambda r: (not is_game(r), -popularity(r), r["id"]),
            lambda record, text: parse_game(record, text, numbers.get(record["id"])),
        )
