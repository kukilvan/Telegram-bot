"""Which video of Shikimori is the trailer of a season of an anime (pure: the answer in, an id of YouTube out).

Shikimori keeps the studio's promos beside the videos of fan teams: the studio's have a plain name («PV1», «Тизер 2»), a
team's has its name in brackets («PV1 (AniMedia) Озвучка»). So only a whole name of a known kind counts, of a video of
the kind «pv» on YouTube. Of an entry that is out or running the first promo is taken (later ones tell the story), of one
ahead the newest (spec 4.3 of part 2 of 9.2e). An answer is read softly: what cannot be read is no video.
"""

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import parse_qs, urlsplit

from app.tracker.videos import is_video_id

PROMO = "pv"  # the `kind` of Shikimori for a promo video
ANNOUNCED = "anons"  # the `status` of an entry ahead
PV_NAME = re.compile(r"PV([0-9]{1,4})")
TEASER_NAME = re.compile(r"Тизер(?: ([0-9]{1,4}))?")
ANNOUNCEMENT_NAME = "Анонс"


def youtube_id(url: object) -> str | None:
    """The id in an address of YouTube (`youtu.be/<id>`, `youtube.com/watch?v=<id>`); None — any other address."""
    if not isinstance(url, str):
        return None
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").removeprefix("www.")
    except ValueError:
        return None
    if host == "youtu.be":
        found = parts.path.removeprefix("/")
    elif host == "youtube.com" and parts.path == "/watch":
        found = parse_qs(parts.query).get("v", [""])[0]
    else:
        return None
    return found if is_video_id(found) else None


def _promos(entry: dict[str, Any]) -> list[tuple[str, str]]:
    """The promo videos of YouTube of an entry, each as its name and id."""
    videos = entry.get("videos")
    found = []
    for video in videos if isinstance(videos, list) else ():
        if not isinstance(video, dict) or video.get("kind") != PROMO or not isinstance(video.get("name"), str):
            continue
        key = youtube_id(video.get("url"))
        if key:
            found.append((video["name"].strip(), key))
    return found


def _numbered(videos: Sequence[tuple[str, str]], pattern: re.Pattern[str]) -> list[tuple[int, str]]:
    """The videos whose whole name is of this kind, each with its number; no number counts as 0."""
    return [(int(match[1] or 0), key) for name, key in videos if (match := pattern.fullmatch(name))]


def _number(video: tuple[int, str]) -> int:
    return video[0]


def entry_trailer(entry: dict[str, Any]) -> str | None:
    """The trailer among the videos of one entry; None — it has none."""
    videos = _promos(entry)
    numbered = _numbered(videos, PV_NAME)
    if entry.get("status") != ANNOUNCED:
        return min(numbered, key=_number)[1] if numbered else None
    numbered = numbered or _numbered(videos, TEASER_NAME)
    if numbered:
        return max(numbered, key=_number)[1]
    return next((key for name, key in videos if name == ANNOUNCEMENT_NAME), None)


def season_trailer(entries: Sequence[Any], ids: Sequence[str]) -> str | None:
    """The trailer of a season: that of the first of its parts that has one. `entries`: the `animes` of the answer;
    `ids`: the entries of the parts of the season, in their order."""
    known = {str(entry.get("id")): entry for entry in entries if isinstance(entry, dict)}
    return next((found for one in ids if one in known and (found := entry_trailer(known[one]))), None)
