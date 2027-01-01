"""IGDB adapter for games: search suggestions and the game snapshot, with the texts of Steam when a game is added.

The queries and the source are here; the records of the answers are read by the pure `igdb_records` (which of them count
too) and are tested on saved real responses. The network clients (`IGDBProvider`, `SteamProvider`) are passed in, so the
adapter never talks to the network itself. A link sent to the bot is looked up by its record itself (its number in IGDB
or the number of its app in Steam or in the Meta store, `external_games`): any type of record counts there.

IGDB answers with the names in every language at once, Steam in the one it is asked in: a call reads the language of now
once, at its start, and both are read in it (spec 2 of stage 8.2).

The own query also asks the languages of the game, read by `igdb_russian`. A record with several Steam numbers gets
the number of the game itself by what Steam says each is (`steam_numbers`, spec 3 of stage 6.7).

The videos of games are asked apart, only for «Трейлер»: all the games of a pack in one request (`igdb_videos`). So are
the texts of the titles after a change of the language: 100 games in one request to IGDB and one to Steam (`texts`).
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from itertools import batched
from typing import Any

from app.language import Language, current
from app.providers.steam import MAX_ITEMS, SteamError
from app.tracker.asked_texts import Texts, TextsAnswer, TextsAsk
from app.tracker.errors import SourceNotConfigured
from app.tracker.sources import steam_numbers
from app.tracker.sources.igdb_companies import Companies, askable, companies_query, company_keys
from app.tracker.sources.igdb_records import (
    GAME_TYPES, INBOX_TYPES, META_STORE_SOURCE, GameSnapshot, first_release, is_game, parse_game, parse_records, parse_search,
    parse_state, parse_texts, plain_text, platform_line, popularity, russian_support,
)
from app.tracker.sources.igdb_videos import game_trailer
from app.tracker.sources.igdb_wishlist import SteamMatch, by_steam_query, matches, steam_texts
from app.tracker.sources.tmdb_movies import Suggestion
from app.tracker.videos import TrailerAsk

__all__ = [
    "BY_ID_QUERY", "BY_META_QUERY", "BY_STEAM_QUERY", "GAME_QUERY", "INBOX_SEARCH_QUERY", "META_STORE_SOURCE",
    "SEARCH_QUERY", "SOURCE_KEY", "TEXTS_QUERY", "TRAILERS_QUERY", "GameSnapshot", "IgdbGameSource", "clean_query", "first_release",
    "parse_game", "parse_records", "parse_search", "parse_state", "plain_text", "platform_line", "popularity",
    "russian_support",
]

SOURCE_KEY = "igdb"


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

TEXTS_QUERY = (
    "fields name,alternative_names.name,alternative_names.comment,summary,genres.name,cover.image_id; "
    "where id = ({ids}); limit {limit};"
)


def clean_query(query: str) -> str:
    """`"` and `\\` do not change what IGDB finds, but break the text of the query."""
    return query.replace('"', "").replace("\\", "").strip()


def _in_steam(language: Language) -> dict[str, str]:
    """The `language` of a request to Steam; Russian is what the client asks without it."""
    return {"language": "english"} if language is Language.EN else {}


class IgdbGameSource:
    """Game source of the tracker core, on top of an `IGDBProvider`-like client and, for adding, a `SteamProvider`-like
    one. Without the keys of IGDB every request raises `SourceNotConfigured` before the network."""

    source_key = SOURCE_KEY
    searches_expansions = True  # `suggest(expansions=True)`: the search of an inbox item (4.4 of 9.2b)
    TRAILERS_PER_REQUEST = 50
    TEXTS_PER_PACK = TEXTS_PER_CALL = MAX_ITEMS  # both services take as many in one request

    def __init__(self, provider, steam=None, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._provider = provider
        self._steam = steam
        self._clock = clock  # the core's clock (aware): whether a release is still ahead, for the trailer

    @property
    def connected(self) -> bool:
        """There are keys: without them the pass of the translation does not ask, and that is no failure."""
        return self._provider.enabled

    def _check_keys(self) -> None:
        if not self._provider.enabled:
            raise SourceNotConfigured("IGDB_CLIENT_ID or IGDB_CLIENT_SECRET is empty")

    async def suggest(self, query: str, expansions: bool = False) -> list[Suggestion]:
        """Goes at once, ahead of the paced requests of the polling; a query of nothing but quotes asks nothing.
        `expansions`: the search of an inbox item, the expansions and updates too (`INBOX_SEARCH_QUERY`)."""
        self._check_keys()
        language = current()
        cleaned = clean_query(query)
        if not cleaned:
            return []
        body = (INBOX_SEARCH_QUERY if expansions else SEARCH_QUERY).format(query=cleaned)
        return parse_search(await self._provider.games(body, at_once=True), expansions, language)

    async def suggest_by_id(self, external_id: str) -> Suggestion | None:
        """The game of this IGDB number as a suggestion; None when IGDB has none. Goes at once."""
        self._check_keys()
        language = current()
        found = parse_records(await self._provider.games(BY_ID_QUERY.format(id=int(external_id)), at_once=True), language)
        return found[0] if found else None

    async def suggest_by_steam(self, app_id: str) -> list[Suggestion]:
        """The games IGDB knows by this number of an app in Steam (`external_games`, source 1), in one request; usually
        one, none for an app IGDB does not know. Goes at once."""
        self._check_keys()
        language = current()
        return parse_records(await self._provider.games(BY_STEAM_QUERY.format(uid=int(app_id)), at_once=True), language)

    async def suggest_by_meta(self, store_id: str) -> list[Suggestion]:
        """The games IGDB knows by this number of an app in the Meta store (`external_games`, source 28), in one
        request; none for an app IGDB does not know. Goes at once."""
        self._check_keys()
        language = current()
        return parse_records(await self._provider.games(BY_META_QUERY.format(uid=int(store_id)), at_once=True), language)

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
        details = await self._steam.app_details(app_id, **_in_steam(current())) if self._steam else None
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

    async def texts(self, asks: Sequence[TextsAsk]) -> TextsAnswer:
        """The texts of these games (at most 100) in the language of now: one paced request to IGDB and one to Steam for the
        games that have a number there. Steam failing leaves those games without an answer (`steam_failure`)."""
        self._check_keys()
        language = current()
        query = TEXTS_QUERY.format(ids=",".join(str(int(ask.external_id)) for ask in asks), limit=len(asks))
        records = {str(record.get("id")): record for record in await self._provider.games(query) if isinstance(record, dict)}
        numbers = list(dict.fromkeys(ask.steam_id for ask in asks if ask.steam_id))
        in_steam: dict[str, dict[str, Any]] = {}
        failure: SteamError | None = None
        if numbers and self._steam:
            try:
                in_steam = steam_texts(await self._steam.store_items(numbers, "US", basic=True, **_in_steam(language)))
            except SteamError as exc:
                failure = exc
        found: dict[int, Texts] = {}
        unreadable: dict[int, Exception] = {}
        for ask in asks:
            if ask.external_id not in records or (failure and ask.steam_id):
                continue
            try:
                found[ask.title_id] = parse_texts(records[ask.external_id], in_steam.get(ask.steam_id or ""), language)
            except Exception as exc:  # one record must not cost the others
                unreadable[ask.title_id] = exc
        gone = frozenset(ask.title_id for ask in asks if ask.external_id not in records)
        return TextsAnswer(found, gone, unreadable, failure)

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
        language = current()
        raw = await self._raw(external_id)
        if not raw:
            return None
        numbers, unsure = await self._numbers([raw])
        return replace(parse_game(raw, number=numbers.get(raw.get("id")), language=language), steam_unsure=unsure)

    async def snapshot_to_add(self, external_id: str) -> GameSnapshot | None:
        """The snapshot with the texts of Steam in the language of now: asked only here, when the game is added, and only
        when IGDB knows its app in Steam. Steam failing is no failure: the game is added by what IGDB knows."""
        language = current()
        raw = await self._raw(external_id)
        if not raw:
            return None
        number = (await self._numbers([raw]))[0].get(raw.get("id"))  # before the texts: a demo has its own
        steam_id = parse_state(raw, number).steam_id
        details = await self._steam.app_details(steam_id, **_in_steam(language)) if steam_id and self._steam else None
        return parse_game(raw, details, number, language)

    async def snapshots_by_steam(self, app_ids: Sequence[str]) -> dict[str, SteamMatch]:
        """The games of these Steam numbers (at most 100) as they are added, with Steam's texts in the language of now:
        one paced request to IGDB and one to Steam for all (`igdb_wishlist`). Steam failing is no failure, as above."""
        self._check_keys()
        language = current()
        records = await self._provider.games(by_steam_query(_WISHLIST_FIELDS, app_ids))
        try:
            asked = {"basic": True, **_in_steam(language)}
            items = await self._steam.store_items(app_ids, "US", **asked) if self._steam else []
        except SteamError as exc:
            logging.info("Steam gave no texts of %d games: %r", len(app_ids), exc)
            items = []
        numbers, _ = await self._numbers(records)
        return matches(
            records, items, app_ids, lambda r: (not is_game(r), -popularity(r), r["id"]),
            lambda record, text: parse_game(record, text, numbers.get(record["id"]), language),
        )
