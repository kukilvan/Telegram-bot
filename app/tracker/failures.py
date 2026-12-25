"""Source failure notices: why a title could not be checked, and how the message to the owner reads.

Pure functions, no database and no network. Keys, addresses and the text of the exception never reach the message:
the exception is only sorted into a reason (what the owner can do about it); the details stay in the log. A failure
that repeats every 30 minutes for days (a spoiled snapshot) writes its log line once a day (`DailyLog`). The texts are in
the language of now; `failure_event` has them in both.
"""

import logging
from collections.abc import Hashable, Sequence
from datetime import datetime, timedelta
from typing import Any

import httpx

from app.language import Phrase, counted, say
from app.tracker.cards import titles_word
from app.tracker.errors import SourceNotConfigured
from app.tracker.event_words import DetectedEvent, both, sample
from app.tracker.movie_events import RETRY_AFTER_FAILURE

SOURCE_FAILED = "source_failure"  # event type

COOLDOWN = timedelta(hours=24)  # one notice per title and source in this time, however often its checks fail
MAX_NAMES = 5  # titles named in a notice about several; the rest are «…»

TIMEOUT = "timeout"
CONNECTION = "connection"
RATE_LIMIT = "rate_limit"
KEY_REJECTED = "key_rejected"
SOURCE_DOWN = "source_down"
GONE = "gone"
UNKNOWN = "unknown"

_SOURCE_NAMES = (
    ("tmdb", "TMDb"), ("shikimori", "Shikimori"), ("anilist", "AniList"), ("igdb", "IGDB"), ("steam", "Steam"),
    ("russian_official", "Steam"),  # the official Russian check fails only when Steam does
)

# {source} is the name of the source; each reason reads after «Не удалось проверить «…»: », “Could not check “…”: ”
_REASONS = {
    TIMEOUT: Phrase("{source} не ответил вовремя", "{source} did not answer in time"),
    CONNECTION: Phrase("не удалось подключиться к {source}", "no connection to {source}"),
    RATE_LIMIT: Phrase("{source} просит подождать, слишком много запросов", "{source} asks to wait, too many requests"),
    KEY_REJECTED: Phrase(
        "{source} не принял ключ — проверьте ключ в настройках", "{source} did not accept the key — check the key in the settings"
    ),
    SOURCE_DOWN: Phrase("{source} недоступен — у него сейчас сбой", "{source} is down — it has a failure right now"),
    GONE: Phrase("{source} больше не знает этого тайтла", "{source} no longer knows this title"),
    UNKNOWN: Phrase("у {source} неизвестная ошибка, подробности в журнале", "an unknown error of {source}, details in the log"),
}


LOG_EVERY = timedelta(days=1)  # `DailyLog`: one line per key in this time


class DailyLog:
    """A log line per key at most once a day, kept in memory: a restart may repeat one (spec 6 of stage 9.1b). The
    moments are the caller's clock (naive UTC), so a test moves them."""

    def __init__(self) -> None:
        self._last: dict[Hashable, datetime] = {}

    def warning(self, key: Hashable, now: datetime, message: str, *args: Any) -> bool:
        """Write the warning unless the same key wrote one in the last day; True — it was written."""
        last = self._last.get(key)
        if last is not None and now - last < LOG_EVERY:
            return False
        self._last[key] = now
        logging.warning(message, *args)
        return True


class TitleGone(LookupError):
    """The source answered, and it no longer knows the title."""


def source_name(source_key: str) -> str:
    """«tmdb_movie», «tmdb_tv», «tmdb_sequels» → TMDb; «shikimori» → Shikimori; «igdb» → IGDB; «steam» and
    «russian_official» → Steam; an unknown key stands for itself."""
    for prefix, name in _SOURCE_NAMES:
        if source_key.startswith(prefix):
            return name
    return source_key


def _status(exc: BaseException) -> int | None:
    status = getattr(exc, "status", None)
    if isinstance(status, int):
        return status
    response = getattr(exc, "response", None)  # httpx.HTTPStatusError
    code = getattr(response, "status_code", None)
    return code if isinstance(code, int) else None


def reason_of(exc: BaseException) -> str:
    """Sort a failure into one of the reasons above. A source client's own cause (a timeout behind a
    `ShikimoriError`) counts as much as the exception itself. A source without keys (the keys of IGDB taken out of `.env`
    after games were added) is a key the source did not take."""
    for error in (exc, getattr(exc, "cause", None), exc.__cause__):
        if error is None:
            continue
        if isinstance(error, TitleGone):
            return GONE
        if isinstance(error, SourceNotConfigured):
            return KEY_REJECTED
        status = _status(error)
        if status == 429:
            return RATE_LIMIT
        if status in (401, 403):
            return KEY_REJECTED
        if status is not None and status >= 500:
            return SOURCE_DOWN
        if isinstance(error, (httpx.TimeoutException, TimeoutError)):
            return TIMEOUT
        if isinstance(error, (httpx.TransportError, OSError)):  # no connection, DNS, reset
            return CONNECTION
    return UNKNOWN


def _minutes(delay: timedelta) -> int:
    return int(delay.total_seconds() // 60)


def _retry_words(retry: timedelta) -> str:
    return say(f"Повторю через {_minutes(retry)} мин.", f"I will try again in {_minutes(retry)} min.")


def message_one(name: str, source: str, reason: str, retry: timedelta = RETRY_AFTER_FAILURE) -> str:
    """«⚠️ Не удалось проверить «Дюна»: TMDb не ответил вовремя. Повторю через 30 мин.»"""
    why = _REASONS[reason].format(source=source)
    return say(f"⚠️ Не удалось проверить «{name}»: {why}. ", f"⚠️ Could not check “{name}”: {why}. ") + _retry_words(retry)


def message_many(source: str, reason: str, titles: Sequence[str], retry: timedelta = RETRY_AFTER_FAILURE) -> str:
    """«⚠️ Не удалось проверить 12 тайтлов: TMDb не ответил вовремя. Дюна, Укрытие, … Повторю через 30 мин.»"""
    why = _REASONS[reason].format(source=source)
    names = ", ".join(titles[:MAX_NAMES]) + (", …" if len(titles) > MAX_NAMES else ".")
    count = say(f"{len(titles)} {titles_word(len(titles))}", counted(len(titles), "title", "titles"))
    head = say(f"⚠️ Не удалось проверить {count}: {why}. ", f"⚠️ Could not check {count}: {why}. ")
    return f"{head}{names} {_retry_words(retry)}"


def failure_payload(title_name: str, source: str, reason: str, stamp: str) -> dict[str, Any]:
    """The payload of a «source failure» event of one title, worded in the language of now. Delivery folds events with the same `source`, `reason`
    and `pass` (the stamp of the pass that found them) into one message."""
    return {
        "text": message_one(title_name, source, reason),
        "source": source,
        "reason": reason,
        "title_name": title_name,
        "pass": stamp,
    }


def failure_event(title_name: str, source: str, reason: str, stamp: str, dedup_key: str) -> DetectedEvent:
    """The «source failure» event of one title, in both languages."""
    [event] = both(lambda: [
        DetectedEvent.of_payload(SOURCE_FAILED, dedup_key, failure_payload(title_name, source, reason, stamp))
    ])
    return event


def foldable(data: dict[str, Any]) -> tuple[str, str, str] | None:
    """(source, reason, pass) of a failure event that may be folded with others; None for a title the source no
    longer knows (it gets its own message with a card button) and for old events that carry no such fields."""
    source, reason, stamp = data.get("source"), data.get("reason"), data.get("pass")
    if not (source and reason and stamp) or reason == GONE or "title_name" not in data:
        return None
    return source, reason, stamp


SAMPLE_TITLES = [
    Phrase("Дюна", "Dune"), Phrase("Укрытие", "Silo"), Phrase("Аркейн", "Arcane"), Phrase("Оппенгеймер", "Oppenheimer"),
    Phrase("Барби", "Barbie"), Phrase("Аватар", "Avatar"),
]


def sample_failure_events() -> list[tuple[str, dict[str, Any]]]:
    """Failures of several titles in one pass as real events (type and payload): delivery folds them into one message."""
    return [(SOURCE_FAILED, failure_payload(str(name), "TMDb", TIMEOUT, "sample")) for name in SAMPLE_TITLES]


SAMPLE_MANY_ID = "failure-many"
SAMPLE_MANY_LABEL = Phrase("Сбой источника: несколько тайтлов", "Source failure: several titles")

# (id, menu label, message text) of the sample events in «Тестовое событие»
TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [
    (
        "failure-one",
        Phrase("Сбой источника: один тайтл", "Source failure: one title"),
        sample(lambda: message_one(str(SAMPLE_TITLES[0]), "TMDb", TIMEOUT)),
    ),
]
