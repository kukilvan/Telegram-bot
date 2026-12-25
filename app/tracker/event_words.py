"""The words of an event in both languages (pure, ADR 0027; spec 4.1 and 4.2 of stage 8.1): how they are made, stored and
read.

A message is stored as text when its event is found, and may be read weeks later in another language. So the pure code
that finds the events is run twice, in Russian and in English (`both`; a detector is written once, under
`@found_in_both`), and the words that differ — the text and a few fields of `data`, the `line` of a discount — go with
the event as `DetectedEvent.english`. `payload_of` is the one place that makes the payload of a found event: its `text` is
always the Russian, whatever the language of now (an older version of the app reads the base as before), the English lies
under `en`. `worded` is the one way to read it: the payload in the language of now. An event without `en`, found before
stage 8.1, stays Russian.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import wraps
from typing import Any

from app.language import Language, Phrase, current, using

ENGLISH = "en"  # the key of a payload that holds the English words


@dataclass(frozen=True)
class DetectedEvent:
    type: str
    dedup_key: str
    text: str
    data: dict[str, Any]
    earlier_key: str | None = None  # the key an earlier version gave this fact; see `EventQueue.queued_since`
    # when the fact came out (naive UTC), for the first check after «Вернуть в список» (KI-23); None — no such moment
    happened_at: datetime | None = None
    # the words of the same event in English: its `text` and the fields of `data` that differ (`both`); None — there are none
    english: Mapping[str, Any] | None = None

    @classmethod
    def of_payload(cls, type: str, dedup_key: str, payload: Mapping[str, Any]) -> "DetectedEvent":
        """An event whose text is written together with its data, as one mapping with the key `text`."""
        return cls(type, dedup_key, payload["text"], {key: value for key, value in payload.items() if key != "text"})


def both(build: Callable[[], Sequence[DetectedEvent]]) -> list[DetectedEvent]:
    """The events of `build`, each with its English words. `build` is pure: it is run in Russian, then in English, and the
    two lists are laid side by side. An English run that finds something else (another number of events, another type or
    key) or breaks is a bug: the Russian goes out alone, with a line in the log. `build` must not call `both` itself."""
    with using(Language.RU):
        russian = list(build())
    if not russian:
        return russian
    try:
        with using(Language.EN):
            english = list(build())
    except Exception:  # the message itself matters more than its second language
        logging.exception("events %s cannot be worded in English, they stay Russian", _facts(russian))
        return russian
    if _facts(russian) != _facts(english):
        logging.error("the English run found other events, %s stay Russian; it found %s", _facts(russian), _facts(english))
        return russian
    return [replace(event, english=_words(event, other)) for event, other in zip(russian, english)]


def found_in_both(detect: Callable[..., Sequence[DetectedEvent]]) -> Callable[..., list[DetectedEvent]]:
    """A detector whose events carry both languages. Its arguments are read twice: no iterator among them."""

    @wraps(detect)
    def detected(*args: Any, **kwargs: Any) -> list[DetectedEvent]:
        return both(lambda: detect(*args, **kwargs))

    return detected


def _facts(events: Sequence[DetectedEvent]) -> list[tuple[str, str]]:
    return [(event.type, event.dedup_key) for event in events]


def _words(russian: DetectedEvent, english: DetectedEvent) -> dict[str, Any]:
    differing = {key: value for key, value in english.data.items() if value != russian.data.get(key)}
    return {"text": english.text, **differing}


def payload_of(event: DetectedEvent) -> dict[str, Any]:
    """The payload an event is stored with: the Russian text, the data, the English words under `en`."""
    payload = {"text": event.text, **event.data}
    return payload if event.english is None else {**payload, ENGLISH: dict(event.english)}


def worded(payload: dict[str, Any]) -> dict[str, Any]:
    """A stored payload in the language of now: in English with its `en` laid over it; one without `en` as it is."""
    english = payload.get(ENGLISH)
    return {**payload, **english} if current() is Language.EN and isinstance(english, Mapping) else payload


def sample(build: Callable[[], str]) -> Phrase:
    """The text of a sample of «Тестовое событие», written once by the function that writes the real message."""
    with using(Language.RU):
        russian = build()
    with using(Language.EN):
        english = build()
    return Phrase(russian, english)
