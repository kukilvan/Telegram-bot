"""TMDb adapter for series: search suggestions and the series snapshot with its seasons.

Parsing is pure (responses in, data out) and is tested on saved real responses. The network client
(`TMDbProvider`) is passed in, so the adapter never talks to the network itself.

`/tv/{id}` lists the seasons (number, name, episode count) but not their episodes, so the seasons are asked
for in batches: one request returns the series with up to 20 seasons appended (`season/{n}` keys).
TMDb gives an episode's air day, not its hour (timing `day`): the episode counts as out from the start of that day
(UTC).
TMDb answers in the one language it is asked in: a call reads the language of now once, at its start, and all its requests
and the snapshot are in it (spec 2 of stage 8.2).
Season 0 holds specials and is not a season. The trailer of a season (`trailers`) is chosen by the pure `tmdb_videos`.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timezone
from typing import Any

from app.language import Language, current
from app.tracker.asked_texts import Texts, TextsAnswer, TextsAsk
from app.tracker.models import EpisodeTiming, TitleKind
from app.tracker.seasons import Episode, Season
from app.tracker.sources.dates import parse_response_date, response_year
from app.tracker.sources.tmdb_movies import Suggestion, asked_in, day_of, popularity_of, texts_one_by_one
from app.tracker.sources.tmdb_videos import series_trailer
from app.tracker.videos import TrailerAsk

SOURCE_KEY = "tmdb_tv"  # TMDb shares one id space between movies and series, so ids are namespaced by kind
KIND = TitleKind.SERIES
SEASONS_PER_REQUEST = 20  # TMDb appends at most 20 seasons to one answer

__all__ = ["Suggestion", "SeriesSnapshot", "TmdbSeriesSource", "parse_search", "parse_show", "SOURCE_KEY"]


@dataclass(frozen=True)
class SeriesSnapshot:
    """What the source knows about a series right now."""

    external_id: str
    name: str
    original_name: str
    year: int | None
    genres: list[str] = field(default_factory=list)
    poster_path: str | None = None
    overview: str | None = None
    seasons: list[Season] = field(default_factory=list)
    status: str | None = None  # TMDb's status of the show: "Returning Series", "Ended", "Canceled", ...
    language: Language = Language.RU  # the language the texts, the names of the seasons and the poster were asked in

    def state(self) -> dict[str, Any]:
        """The seasons and episodes live in their own tables; the snapshot row keeps only the show's status."""
        return {"show_status": self.status}


def parse_search(results: list[dict[str, Any]]) -> list[Suggestion]:
    return [
        Suggestion(
            kind=KIND,
            external_id=str(item["id"]),
            name=item.get("name") or item.get("original_name") or "",
            original_name=item.get("original_name") or item.get("name") or "",
            year=response_year(item.get("first_air_date")),
            poster_path=item.get("poster_path") or None,
            released=day_of(item.get("first_air_date")),
            popularity=popularity_of(item),
        )
        for item in results
    ]


def _parse_season(summary: dict[str, Any], detail: dict[str, Any] | None, language: Language) -> Season:
    episodes = []
    for raw in (detail or {}).get("episodes") or []:
        aired = parse_response_date(raw.get("air_date"))
        episodes.append(
            Episode(
                number=int(raw["episode_number"]),
                air_at=datetime.combine(aired, time.min) if aired else None,
                timing=EpisodeTiming.DAY,  # TMDb gives the day of an episode, never the hour
            )
        )
    number = int(summary["season_number"])
    return Season(
        number=number,
        name=summary.get("name") or f"{'Season' if language is Language.EN else 'Сезон'} {number}",
        expected=summary.get("episode_count") or None,  # 0 means "not announced yet"
        episodes=tuple(sorted(episodes, key=lambda e: e.number)),
    )


def parse_show(
    raw: dict[str, Any], season_details: dict[int, dict[str, Any] | None], language: Language = Language.RU
) -> SeriesSnapshot:
    """`season_details` maps a season number to its `/tv/{id}/season/{n}` response (None: TMDb has no such season)."""
    seasons = [
        _parse_season(summary, season_details.get(int(summary["season_number"])), language)
        for summary in raw.get("seasons") or []
        if summary.get("season_number") is not None and int(summary["season_number"]) >= 1
    ]
    return SeriesSnapshot(
        external_id=str(raw["id"]),
        name=raw.get("name") or raw.get("original_name") or "",
        original_name=raw.get("original_name") or raw.get("name") or "",
        year=response_year(raw.get("first_air_date")),
        genres=[genre["name"] for genre in raw.get("genres") or []],
        poster_path=raw.get("poster_path"),
        overview=raw.get("overview") or None,
        seasons=sorted(seasons, key=lambda s: s.number),
        status=raw.get("status") or None,
        language=language,
    )


class TmdbSeriesSource:
    """Series source of the tracker core, on top of a `TMDbProvider`-like client."""

    source_key = SOURCE_KEY
    searches_in_english = True  # an answer has the names of one language; the English ones are one more search (KI-61)
    TRAILERS_PER_REQUEST = 1  # TMDb has no request for several series
    TEXTS_PER_PACK = 10  # as of the movies, with which they are asked
    TEXTS_PER_CALL = 1

    def __init__(
        self, provider, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    ) -> None:
        self._provider = provider
        self._clock = clock  # the core's clock (aware): whether a premiere is still ahead, for the trailer

    async def suggest(self, query: str, english: bool = False) -> list[Suggestion]:
        """The search; `english`: the English names whatever the language of now, for the typo of an inbox item (KI-61)."""
        language = Language.EN if english else current()
        return parse_search(await self._provider.search_tv(query, strict=True, **asked_in(language)))

    async def suggest_by_id(self, external_id: str) -> Suggestion | None:
        """The series of a TMDb link as a suggestion; None when TMDb has no series at this id. Goes at once."""
        raw = await self._provider.lookup_tv(int(external_id), **asked_in(current()))
        found = parse_search([raw]) if raw else []
        return found[0] if found else None

    async def snapshot(self, external_id: str) -> SeriesSnapshot | None:
        """None when TMDb has no series at this id (the id may belong to a movie).

        A failing season request fails the whole snapshot: a series stored without one of its seasons
        would later look as if that season had been announced out of nowhere.
        """
        language = current()
        tv_id, asked = int(external_id), asked_in(language)
        raw = await self._provider.get_tv_show(tv_id, **asked)
        if raw is None:
            return None
        numbers = [
            int(summary["season_number"])
            for summary in raw.get("seasons") or []
            if summary.get("season_number") is not None and int(summary["season_number"]) >= 1
        ]
        details: dict[int, dict[str, Any] | None] = {}
        for start in range(0, len(numbers), SEASONS_PER_REQUEST):
            chunk = numbers[start:start + SEASONS_PER_REQUEST]
            answer = await self._provider.get_tv_with_seasons(tv_id, chunk, **asked)
            if answer is None:  # the series itself vanished between the two requests
                return None
            for number in chunk:
                details[number] = answer.get(f"season/{number}")  # not in the answer: empty, as a 404 season was
        return parse_show(raw, details, language)

    async def texts(self, asks: Sequence[TextsAsk]) -> TextsAnswer:
        """The name, the description, the genres, the poster and the names of the seasons of these series in the language of
        now: one request each, the episodes are not asked."""
        language = current()

        def read(raw: dict[str, Any]) -> Texts:
            show = parse_show(raw, {}, language)
            return replace(Texts.of(show), seasons={season.number: season.name for season in show.seasons})

        return await texts_one_by_one(asks, lambda number: self._provider.get_tv_show(number, **asked_in(language)), read)

    async def trailers(self, asks: Sequence[TrailerAsk]) -> dict[TrailerAsk, str | None]:
        """The trailer of each asked season as an id of YouTube; None — TMDb has none. Goes at once, like the search."""
        found, language = {}, current()
        for ask in asks:
            raw = await self._provider.lookup_tv_videos(int(ask.external_ids[0]), ask.season)
            found[ask] = series_trailer(raw, ask.season, self._clock().date(), language) if raw else None
        return found
