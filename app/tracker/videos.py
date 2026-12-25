"""The addresses of YouTube behind «Трейлер» and «Обзоры» and what is asked of a source for a trailer (pure).

A trailer is one id of YouTube, eleven characters: the address is built here, the one a source gives is never passed on.
Where no trailer is known the button leads to the search of YouTube by the name of the title. YouTube itself is never
asked (spec 3 of part 2 of 9.2e)."""

import re
from dataclasses import dataclass
from urllib.parse import quote_plus

from app.language import say
from app.tracker.models import TitleKind

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
NAME_LIMIT = 100  # characters of the name in a search: Telegram refuses a very long address of a button


@dataclass(frozen=True)
class TrailerAsk:
    """What a source is asked: the title's ids in it (an anime: the entries of the season's parts, in their order) and
    the number of the season; `season` None — a film, a game, or no season is known. Its answer is kept by it."""

    kind: TitleKind
    external_ids: tuple[str, ...]
    season: int | None = None


@dataclass(frozen=True)
class TrailerSubject:
    """The trailer a button is about: the search that always works and what to ask the source; `ask` None — there is
    nobody to ask, the search is the answer."""

    search: str
    ask: TrailerAsk | None = None


def is_video_id(value: object) -> bool:
    """Whether this is an id of YouTube: exactly eleven letters, digits, «_» and «-»."""
    return isinstance(value, str) and VIDEO_ID.fullmatch(value) is not None


def watch_url(video_id: object) -> str | None:
    """The page of the video; None — this is no id of a video."""
    return f"https://www.youtube.com/watch?v={video_id}" if is_video_id(video_id) else None


def search_url(text: str) -> str:
    """The search of YouTube by this text."""
    return f"https://www.youtube.com/results?search_query={quote_plus(text)}"


def _search(name: str, *words: str) -> str:
    return search_url(" ".join((name[:NAME_LIMIT].strip(), *words)))


def trailer_search(name: str, year: int | None = None, season: int | None = None) -> str:
    """«Дюна 2021 трейлер» of a film, «Укрытие сезон 3 трейлер» of a series or an anime, «Hades II трейлер» of a game,
    in the language of now."""
    words = [str(year)] if year else []
    if season is not None:
        words.append(say(f"сезон {season}", f"season {season}"))
    return _search(name, *words, say("трейлер", "trailer"))


def reviews_search(name: str) -> str:
    """«Hades II обзор»: what «Обзоры» opens."""
    return _search(name, say("обзор", "review"))
