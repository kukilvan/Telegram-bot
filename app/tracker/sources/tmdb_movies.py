"""TMDb adapter for movies: search suggestions and the movie snapshot.

Parsing is pure (response in, data out) and is tested on saved real responses. The network client
(`TMDbProvider`) is passed in, so the adapter never talks to the network itself.

Dates come from the nested per-region `release_dates` (integer types: 3 theatrical, 4 digital). A date is
the earliest one over all regions, because the owner's region is not fixed yet; limited release (2) and
premiere (1) are not counted as the theatrical date.

TMDb answers in the one language it is asked in: a call reads the language of now once, at its start (`asked_in`), and
the snapshot carries it (spec 2 of stage 8.2). A name TMDb does not have in it comes as the original one.

The trailer of a movie (`trailers`) is chosen by the pure `tmdb_videos`.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

from app.language import Language, current
from app.tracker.asked_texts import Texts, TextsAnswer, TextsAsk
from app.tracker.models import TitleKind, TitleStatus
from app.tracker.release_dates import NOT_ANNOUNCED, ReleaseDate
from app.tracker.sources.dates import parse_response_date, response_year
from app.tracker.sources.tmdb_videos import film_trailer
from app.tracker.videos import TrailerAsk

THEATRICAL = 3
DIGITAL = 4

ENGLISH = "en-US"
SOURCE_KEY = "tmdb_movie"  # TMDb shares one id space between movies and series, so ids are namespaced by kind


def asked_in(language: Language) -> dict[str, str]:
    """The `language` of a request to TMDb; Russian is what the client asks without it."""
    return {"language": ENGLISH} if language is Language.EN else {}


@dataclass(frozen=True)
class Suggestion:
    """One search result the owner can pick."""

    kind: TitleKind
    external_id: str
    name: str
    original_name: str
    year: int | None
    poster_path: str | None = None  # as the title stores it: a TMDb file name or a whole Shikimori or IGDB address
    title_id: int | None = None  # the title in the list this suggestion already is; the core fills it in
    details: str | None = None  # a line under the name: the platforms of a game («ПК, PS5»); None for the other kinds
    released: ReleaseDate = NOT_ANNOUNCED  # the date the search answer gives, as precise as the source (read softly)
    other_names: tuple[str, ...] = ()  # the other names the source knows (IGDB alternatives, Shikimori's English one)
    popularity: float | None = None  # how popular the source says it is (IGDB, TMDb); None — unknown (Shikimori)
    expansion: bool = False  # an expansion or an update of a game (IGDB types 2 and 14, the search of an inbox item)
    status: TitleStatus | None = None  # the status of the title in the list (`title_id`); the core fills it in
    ahead: str = ""  # «выйдет 18 дек»: a release still to come by the owner's today; the core fills it in; empty: none


@dataclass(frozen=True)
class MovieSnapshot:
    """What the source knows about a movie right now."""

    external_id: str
    name: str
    original_name: str
    year: int | None
    genres: list[str] = field(default_factory=list)
    poster_path: str | None = None
    overview: str | None = None
    theatrical_date: date | None = None
    digital_date: date | None = None
    language: Language = Language.RU  # the language the texts and the poster were asked in

    def state(self) -> dict[str, str | None]:
        """The part that changes over time, as JSON-ready data (stored as the source snapshot)."""
        return {
            "theatrical_date": self.theatrical_date.isoformat() if self.theatrical_date else None,
            "digital_date": self.digital_date.isoformat() if self.digital_date else None,
        }


def parse_search(results: list[dict[str, Any]]) -> list[Suggestion]:
    return [
        Suggestion(
            kind=TitleKind.MOVIE,
            external_id=str(item["id"]),
            name=item.get("title") or item.get("original_title") or "",
            original_name=item.get("original_title") or item.get("title") or "",
            year=response_year(item.get("release_date")),
            poster_path=item.get("poster_path") or None,
            released=day_of(item.get("release_date")),
            popularity=popularity_of(item),
        )
        for item in results
    ]


def popularity_of(item: dict[str, Any]) -> float | None:
    """TMDb's `popularity` of a record; missing or garbage is None (soft)."""
    value = item.get("popularity")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def day_of(raw: Any) -> ReleaseDate:
    """A day of a TMDb answer as a release date (soft): garbage or nothing is «not announced»."""
    day = parse_response_date(raw)
    return ReleaseDate.of_day(day) if day else NOT_ANNOUNCED


def _earliest(release_dates: dict[str, Any], release_type: int) -> date | None:
    found = [
        parsed
        for region in (release_dates or {}).get("results", [])
        for entry in region.get("release_dates", [])
        if entry.get("type") == release_type and (parsed := parse_response_date(entry.get("release_date")))
    ]
    return min(found) if found else None


def parse_movie(raw: dict[str, Any], language: Language = Language.RU) -> MovieSnapshot:
    release_dates = raw.get("release_dates") or {}
    return MovieSnapshot(
        external_id=str(raw["id"]),
        name=raw.get("title") or raw.get("original_title") or "",
        original_name=raw.get("original_title") or raw.get("title") or "",
        year=response_year(raw.get("release_date")),
        genres=[genre["name"] for genre in raw.get("genres") or []],
        poster_path=raw.get("poster_path"),
        overview=raw.get("overview") or None,
        theatrical_date=_earliest(release_dates, THEATRICAL),
        digital_date=_earliest(release_dates, DIGITAL),
        language=language,
    )


async def texts_one_by_one(
    asks: Sequence[TextsAsk], ask_one: Callable[[int], Awaitable[dict[str, Any] | None]],
    read: Callable[[dict[str, Any]], Texts],
) -> TextsAnswer:
    """The texts of films or series: TMDb has no request for several, so `ask_one` asks each; one it answers about with
    something `read` cannot read is that title's trouble alone."""
    found: dict[int, Texts] = {}
    gone: set[int] = set()
    unreadable: dict[int, Exception] = {}
    for ask in asks:
        raw = await ask_one(int(ask.external_id))
        if not raw:
            gone.add(ask.title_id)
            continue
        try:
            found[ask.title_id] = read(raw)
        except Exception as exc:
            unreadable[ask.title_id] = exc
    return TextsAnswer(found, frozenset(gone), unreadable)


class TmdbMovieSource:
    """Movie source of the tracker core, on top of a `TMDbProvider`-like client."""

    source_key = SOURCE_KEY
    searches_in_english = True  # an answer has the names of one language; the English ones are one more search (KI-61)
    TRAILERS_PER_REQUEST = 1  # TMDb has no request for several movies
    TEXTS_PER_PACK = 10  # at the pace of the polling: about 15 seconds
    TEXTS_PER_CALL = 1  # what TMDb has answered is stored before the next title is asked

    def __init__(
        self, provider, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    ) -> None:
        self._provider = provider
        self._clock = clock  # the core's clock (aware): whether a premiere is still ahead, for the trailer

    async def suggest(self, query: str, english: bool = False) -> list[Suggestion]:
        """The search; `english`: the English names whatever the language of now, for the typo of an inbox item (KI-61)."""
        language = Language.EN if english else current()
        return parse_search(await self._provider.search_movie(query, strict=True, **asked_in(language)))

    async def suggest_by_id(self, external_id: str) -> Suggestion | None:
        """The movie of a TMDb link as a suggestion; None when TMDb has no movie at this id. Goes at once."""
        raw = await self._provider.lookup_movie(int(external_id), **asked_in(current()))
        found = parse_search([raw]) if raw else []
        return found[0] if found else None

    async def snapshot(self, external_id: str) -> MovieSnapshot | None:
        """None when TMDb has no movie at this id (the id may belong to a series)."""
        language = current()
        raw = await self._provider.get_movie_with_release_dates(int(external_id), **asked_in(language))
        return parse_movie(raw, language) if raw else None

    async def texts(self, asks: Sequence[TextsAsk]) -> TextsAnswer:
        """The name, the description, the genres and the poster of these movies in the language of now."""
        language = current()
        return await texts_one_by_one(
            asks, lambda number: self._provider.get_movie_with_release_dates(number, **asked_in(language)),
            lambda raw: Texts.of(parse_movie(raw, language)),
        )

    async def trailers(self, asks: Sequence[TrailerAsk]) -> dict[TrailerAsk, str | None]:
        """The trailer of each movie as an id of YouTube; None — TMDb has none. Goes at once, like the search."""
        found, language = {}, current()
        for ask in asks:
            raw = await self._provider.lookup_movie_videos(int(ask.external_ids[0]))
            found[ask] = film_trailer(raw, self._clock().date(), language) if raw else None
        return found
