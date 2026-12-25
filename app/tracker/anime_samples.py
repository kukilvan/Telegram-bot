"""The samples of the anime events for «Тестовое событие» (pure): one message of each kind, with an hour on a sample clock.

The texts are those of `series_messages` (with the anime `Flavor`) and of the franchise films of `anime_events`.
"""

from datetime import date, datetime, timedelta, timezone

from app.language import Phrase, say
from app.tracker import series_messages
from app.tracker.anime_events import flavor, message_movie_announced, message_movie_released
from app.tracker.event_words import sample
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Episode, Season

_SAMPLE = Phrase("Магическая битва (Jujutsu Kaisen)", "Jujutsu Kaisen")
_SAMPLE_FILM = Phrase("Магическая битва: Фильм", "Jujutsu Kaisen: The Movie")
_SAMPLE_TZ = timezone(timedelta(hours=3))  # a sample shows how an hour reads, not the owner's zone
_FLAVOR = flavor(_SAMPLE_TZ)
_SAMPLE_SEASON = Season(4, "", 12)
_NEXT = Phrase("следующая: пн, 12 окт в 18:00", "next: Mon, 12 Oct at 18:00")
# season 3 in two parts of twelve episodes: part 1 in autumn, part 2 after the break
_PARTS = Season(
    3,
    "",
    24,
    tuple(Episode(n, datetime(2026, 10, 5, 9, 0) + timedelta(weeks=n - 1)) for n in range(1, 13))
    + tuple(Episode(n, datetime(2027, 4, 5, 9, 0) + timedelta(weeks=n - 13)) for n in range(13, 25)),
).parts(timedelta(weeks=6))

TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [
    (
        "anime-announced",
        Phrase("Аниме: объявлена дата сезона", "Anime: season date announced"),
        sample(lambda: series_messages.message_announced(
            str(_SAMPLE), 4, Episode(1, datetime(2027, 1, 10, 15, 0)), flavor=_FLAVOR
        )),
    ),
    (
        "anime-started",
        Phrase("Аниме: сезон начался", "Anime: season started"),
        sample(lambda: series_messages.message_started(str(_SAMPLE), _SAMPLE_SEASON, 1, str(_NEXT), _FLAVOR)),
    ),
    (
        "anime-episode",
        Phrase("Аниме: вышла серия", "Anime: episode out"),
        sample(lambda: series_messages.message_episode(str(_SAMPLE), _SAMPLE_SEASON, 6, str(_NEXT), _FLAVOR)),
    ),
    (
        "anime-ended",
        Phrase("Аниме: сезон закончился", "Anime: season ended"),
        sample(lambda: series_messages.message_ended(str(_SAMPLE), _SAMPLE_SEASON, 12, _FLAVOR)),
    ),
    (
        "anime-moved",
        Phrase("Аниме: дата серии сдвинулась", "Anime: episode moved"),
        sample(lambda: series_messages.message_moved(
            str(_SAMPLE),
            4,
            7,
            Episode(7, datetime(2026, 10, 12, 15, 0)),
            Episode(7, datetime(2026, 10, 19, 15, 0)),
            premiere=False,
            flavor=_FLAVOR,
        )),
    ),
    (
        "anime-part-episode",
        Phrase("Аниме: вышла серия части", "Anime: episode of a part out"),
        sample(lambda: series_messages.message_part_episode(
            str(_SAMPLE), _PARTS[0], 6, datetime(2026, 11, 10), str(_NEXT), _FLAVOR
        )),
    ),
    (
        "anime-part-announced",
        Phrase("Аниме: объявлена дата части", "Anime: part date announced"),
        sample(lambda: series_messages.message_announced(
            str(_SAMPLE), 3, Episode(13, datetime(2027, 4, 5, 6, 0)), part=2, flavor=_FLAVOR
        )),
    ),
    (
        "anime-part-started",
        Phrase("Аниме: началась часть сезона", "Anime: part of a season started"),
        sample(lambda: series_messages.message_part_started(
            str(_SAMPLE), _PARTS[1], 13, say("следующая: пн, 12 апр в 12:00", "next: Mon, 12 Apr at 12:00"), _FLAVOR
        )),
    ),
    (
        "anime-part-ended",
        Phrase("Аниме: закончилась часть сезона", "Anime: part of a season ended"),
        sample(lambda: series_messages.message_part_ended(str(_SAMPLE), _PARTS[0], 12, _PARTS[1], _FLAVOR)),
    ),
    (
        "anime-movie-announced",
        Phrase("Аниме: анонсирован фильм франшизы", "Anime: film of the franchise announced"),
        sample(lambda: message_movie_announced(str(_SAMPLE), str(_SAMPLE_FILM), ReleaseDate.of_day(date(2027, 2, 5)))),
    ),
    (
        "anime-movie-released",
        Phrase("Аниме: вышел фильм франшизы", "Anime: film of the franchise out"),
        sample(lambda: message_movie_released(str(_SAMPLE), str(_SAMPLE_FILM))),
    ),
]
