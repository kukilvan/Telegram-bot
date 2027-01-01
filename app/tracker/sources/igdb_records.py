"""The records of IGDB read into the tracker's data (pure): a search suggestion, the state and the snapshot of a game.

Split from `igdb_games`, which asks. Only the games themselves count (spec 4.2 of part 6.1): a main game, a standalone
expansion, a remake, a remaster, an expanded game and a port, and a record that is no edition of another game
(`version_parent`). DLC, bundles, mods, updates, episodes and every edition are left out. The search of an inbox item
also takes an expansion (2) and an update (14), marked `expansion` (spec 4.4 of stage 9.2b: «Sea of Sorrow» is an
update). A suggestion's popularity is `hypes + total_rating_count` (a missing field is 0).

The name, the description and the genres are read in the language given (spec 2 of stage 8.2). Russian: the name IGDB
marks as Russian, else Steam's when it has Russian letters, else the one of IGDB. English: the name of IGDB. The
description is Steam's in that language, else the `summary` of IGDB.
"""

import html
import re
from dataclasses import dataclass, field
from typing import Any

from app.language import Language
from app.tracker.asked_texts import Texts
from app.tracker.games import EXPANSION, STANDALONE, GameState, Parent
from app.tracker.models import TitleKind
from app.tracker.platforms import IGDB_LABELS
from app.tracker.sources.dates import response_day_of_timestamp
from app.tracker.sources.igdb_dates import first_release, read_releases
from app.tracker.sources.igdb_genres import genre_name
from app.tracker.sources.igdb_russian import russian_support
from app.tracker.sources.igdb_wishlist import STEAM_SOURCE
from app.tracker.sources.tmdb_movies import Suggestion

# `game_type` of IGDB: 0 main game, 4 standalone expansion, 8 remake, 9 remaster, 10 expanded game, 11 port
GAME_TYPES = (0, 4, 8, 9, 10, 11)
EXPANSION_TYPES = (2, 14)  # 2 expansion, 14 update: in the search of an inbox item only, marked `expansion`
INBOX_TYPES = tuple(sorted(GAME_TYPES + EXPANSION_TYPES))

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
    language: Language = Language.RU  # the language the texts were asked in
    steam_unsure: bool = False  # several Steam numbers and Steam did not say which is the game: the first of IGDB

    def state(self) -> dict[str, Any]:
        """The part that changes over time, as JSON-ready data (stored as the source snapshot)."""
        return self.game.state()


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


def shown_name(item: dict[str, Any], language: Language) -> str:
    """The name of a record in the language: in Russian the one IGDB marks as Russian, else its own."""
    return (russian_name(item) if language is Language.RU else None) or item.get("name") or ""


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


def _suggestion(item: dict[str, Any], language: Language) -> Suggestion:
    return Suggestion(
        kind=TitleKind.GAME,
        external_id=str(item["id"]),
        name=shown_name(item, language),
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


def parse_search(
    results: list[dict[str, Any]], expansions: bool = False, language: Language = Language.RU
) -> list[Suggestion]:
    """The games of a search answer; `expansions`: the expansions and updates too (the search of an inbox item)."""
    types = INBOX_TYPES if expansions else GAME_TYPES
    return [_suggestion(item, language) for item in results if is_game(item, types)]


def parse_records(results: list[dict[str, Any]], language: Language = Language.RU) -> list[Suggestion]:
    """The records a link names (by its number in IGDB or in Steam): any type, an expansion included."""
    return [_suggestion(item, language) for item in results if isinstance(item, dict) and "id" in item]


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


def _steam_texts(steam: dict[str, Any], language: Language) -> tuple[str | None, str | None]:
    """The name and the description of Steam that count (None: it does not). In Russian only a text with Russian letters:
    Steam answers in English when it has no Russian one. The English name is always IGDB's."""
    name, description = steam.get("name"), steam.get("short_description")
    if language is Language.RU:
        return name if _russian(name) else None, plain_text(description) if _russian(description) else None
    return None, plain_text(description) if isinstance(description, str) else None


def parse_texts(raw: dict[str, Any], steam: dict[str, Any] | None, language: Language) -> Texts:
    """The texts of a game in `language`, from its record of IGDB and the details of its app in Steam in that language: the
    name of Steam counts when IGDB has no Russian one (spec 4.4 of part 6.1)."""
    steam_name, overview = _steam_texts(steam or {}, language)
    russian = russian_name(raw) if language is Language.RU else None
    return Texts(
        language=language,
        name=russian or steam_name or raw.get("name") or "",
        overview=overview or raw.get("summary") or None,
        genres=[genre_name(genre["name"], language) for genre in raw.get("genres") or [] if genre.get("name")],
        poster_path=cover_url(raw),
    )


def parse_game(
    raw: dict[str, Any], steam: dict[str, Any] | None = None, number: str | None = None,
    language: Language = Language.RU,
) -> GameSnapshot:
    """The snapshot of a game with its texts in `language` (`parse_texts`). `steam` — the details of its app in Steam in
    that language, only when the game is added."""
    texts = parse_texts(raw, steam, language)
    return GameSnapshot(
        external_id=str(raw["id"]),
        name=texts.name or "",
        original_name=raw.get("name") or "",
        year=_release_year(raw),
        genres=list(texts.genres),
        poster_path=texts.poster_path,
        overview=texts.overview,
        game=parse_state(raw, number),
        language=language,
    )
