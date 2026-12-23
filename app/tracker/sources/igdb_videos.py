"""Which video of IGDB is the trailer of a game (pure: the record in, an id of YouTube out).

IGDB says neither the date of a video, nor its language, nor whether it is official; its names are of a fixed kind. So
the name alone decides, compared whole without the name of the game in front and without «official»: the first line of
`LINES` that has any video. Of several of one line a game that is out takes the first one added (later «Trailers» are
updates and awards), one ahead the newest (spec 4.4 of part 2 of 9.2e). A record is read softly: what cannot be read is
no video.
"""

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from app.tracker.sources.dates import response_day_of_timestamp
from app.tracker.videos import is_video_id

LINES = (
    ("launch trailer",),
    ("release date trailer",),
    ("story trailer", "cinematic trailer"),
    ("trailer",),
    ("announcement trailer", "reveal trailer"),
    ("gameplay trailer",),
)
TEASERS = ("teaser trailer", "teaser")  # only for a game ahead
_OFFICIAL = re.compile(r"\bofficial\b")
_BETWEEN = " :-–—|"  # what stands between the name of the game and that of the video


def _words(text: str) -> str:
    return " ".join(text.casefold().split())


def _kind_of(name: str, game: str) -> str:
    """The name of a video as the lines know it: «Hades II - Official Launch Trailer» → «launch trailer»."""
    found = _words(_OFFICIAL.sub(" ", _words(name)))
    rest = found.removeprefix(game) if game else found
    if rest != found and not rest[:1].isalnum():  # the whole name of the game, not the beginning of a longer word
        found = rest
    return found.strip(_BETWEEN)


def _videos(record: Mapping[str, Any]) -> list[tuple[int, str, str]]:
    """The videos of a game, each as the number of its record, its kind by the name and its id of YouTube."""
    game = _words(str(record.get("name") or ""))
    videos = record.get("videos")
    found = []
    for video in videos if isinstance(videos, list) else ():
        if not isinstance(video, dict) or not is_video_id(video.get("video_id")):
            continue
        number, name = video.get("id"), video.get("name")
        if isinstance(number, int) and isinstance(name, str):
            found.append((number, _kind_of(name, game), video["video_id"]))
    return found


def game_trailer(record: Mapping[str, Any], today: date) -> str | None:
    """The trailer in the record of a game with `first_release_date`, `name` and `videos`; None — it has none. A game
    ahead: its date is after `today` or not known."""
    released = response_day_of_timestamp(record.get("first_release_date"))
    ahead = released is None or released > today
    videos = _videos(record)
    for line in (*LINES, TEASERS) if ahead else LINES:
        own = [(number, key) for number, kind, key in videos if kind in line]
        if own:
            return (max if ahead else min)(own)[1]
    return None
