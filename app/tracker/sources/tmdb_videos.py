"""Which video of TMDb is the trailer of a film or of a season of a series (pure: the answer in, an id of YouTube out).

TMDb keeps everything the studios upload under the types «Trailer» and «Teaser»: advertising, a re-release, a trailer of
the second half of a season. So only an official video of YouTube counts, its name must say what it is in Russian and in
English, and the newest one from before the premiere is taken (spec 4.1 and 4.2 of part 2 of 9.2e). The languages are
the one of now, then the original one; the Russian of now takes the English one between them (spec 5.3 of stage 8.2).
An answer is read softly: what cannot be read is no video.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.language import Language
from app.tracker.sources.dates import parse_response_date
from app.tracker.videos import is_video_id

YOUTUBE = "YouTube"
TRAILER = "Trailer"
TEASER = "Teaser"
PREFERRED = ("ru", "en")  # then the original language (the owner's choice of 2026-12-22)
LANGUAGES = {Language.RU: PREFERRED, Language.EN: ("en",)}  # what is looked through before the original one
TRAILER_WORDS = ("trailer", "трейлер")
TEASER_WORDS = (*TRAILER_WORDS, "teaser", "тизер")


@dataclass(frozen=True)
class _Video:
    key: str
    kind: str  # the type of TMDb: «Trailer», «Teaser», «Clip»…
    language: str
    name: str
    day: date | None  # the day it was published; None: not known
    moment: str  # the same with the hour, as TMDb writes it (ISO, UTC), for the order; empty: not known


def _videos(block: Any) -> list[_Video]:
    """The official videos of YouTube of a `videos` block."""
    results = block.get("results") if isinstance(block, dict) else None
    found = []
    for item in results if isinstance(results, list) else ():
        if not isinstance(item, dict) or item.get("site") != YOUTUBE or item.get("official") is not True:
            continue
        if not is_video_id(item.get("key")):
            continue
        published = item.get("published_at")
        day = parse_response_date(published)
        found.append(
            _Video(
                item["key"], str(item.get("type") or ""), str(item.get("iso_639_1") or ""), str(item.get("name") or ""),
                day, published if day else "",
            )
        )
    return found


def _says(video: _Video, words: Sequence[str]) -> bool:
    """Whether the name says what the video is; asked only in Russian and English, elsewhere the type is enough."""
    return video.language not in PREFERRED or any(word in video.name.casefold() for word in words)


def _ahead(premiere: date | None, today: date) -> bool:
    return premiere is None or premiere > today


def _by_premiere(premiere: date | None) -> Callable[[_Video], bool]:
    """Published not later than the day of the premiere; with no such day known, every video."""
    return lambda video: premiere is None or (video.day is not None and video.day <= premiere)


def _pick(videos: Sequence[_Video], languages: Sequence[str], premiere: date | None) -> str | None:
    """The first language that has any; of it the newest from before the premiere, else the earliest after it."""
    for language in languages:
        own = [video for video in videos if video.language == language]
        if not own:
            continue
        before = list(filter(_by_premiere(premiere), own))
        if before:
            return max(before, key=lambda video: video.moment).key
        return min(own, key=lambda video: (video.day is None, video.moment)).key
    return None


def _choose(
    videos: Sequence[_Video], raw: dict[str, Any], premiere: date | None, today: date, language: Language
) -> str | None:
    """The trailer; for what is still ahead without one, the teaser."""
    languages = (*LANGUAGES[language], str(raw.get("original_language") or ""))
    trailers = [video for video in videos if video.kind == TRAILER and _says(video, TRAILER_WORDS)]
    found = _pick(trailers, languages, premiere)
    if found is None and _ahead(premiere, today):
        teasers = [video for video in videos if video.kind == TEASER and _says(video, TEASER_WORDS)]
        found = _pick(teasers, languages, premiere)
    return found


def film_trailer(raw: dict[str, Any], today: date, language: Language = Language.RU) -> str | None:
    """The trailer in the answer `/movie/{id}` with `videos` appended; None — it has none."""
    return _choose(_videos(raw.get("videos")), raw, parse_response_date(raw.get("release_date")), today, language)


def series_trailer(
    raw: dict[str, Any], season: int | None, today: date, language: Language = Language.RU
) -> str | None:
    """The trailer of the season in the answer `/tv/{id}` with `videos` and `season/{n}/videos` appended; None — it has
    none. Of season 1 the videos of the series itself from before its premiere count too: TMDb keeps many first trailers
    there. No season known: the videos of the series, by its first day."""
    show = _videos(raw.get("videos"))
    if season is None:
        return _choose(show, raw, parse_response_date(raw.get("first_air_date")), today, language)
    seasons = raw.get("seasons")
    known = [s for s in seasons if isinstance(s, dict)] if isinstance(seasons, list) else []
    premiere = next((parse_response_date(s.get("air_date")) for s in known if s.get("season_number") == season), None)
    videos = _videos(raw.get(f"season/{season}/videos"))
    if season == 1:
        videos += filter(_by_premiere(premiere), show)
    return _choose(videos, raw, premiere, today, language)
