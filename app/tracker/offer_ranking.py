"""Which records of a search are variants and in which order (pure): the match, the groups, the popularity, the rounds.

Spec 4.5–4.7 of stage 9.2b. A record matches a name by the name key (`candidates.name_key`) of any of its names, where a
lone Roman number II–XX is the same word as its Arabic one («The Witcher IV» = «The Witcher 4»; this module is the one
place of that rule):
- exact — a key equal to the name's;
- end — the part of a name of the record after one of its separators (`:`, ` - `, ` – `, ` — `) has the name's key
  («Hollow Knight: Silksong - Sea of Sorrow» for «Sea of Sorrow»);
- start — a key that starts with the name's and a space, counted only when the answer has no exact record.
An expansion or an update (`Suggestion.expansion`) counts by exact or end only.

The matched records of a candidate go exact, end, start; within each, by the group (a year of the item, new — from
`NEW_FOR_YEARS` years ago —, no date, the rest), then more popular first (None, as Shikimori gives, keeps the source's
order), then the source's order. A record of the last group with popularity 0 is noise: left out while the candidate has
a record that is no noise. At most `PER_CANDIDATE` a candidate.

The list: the records of the links, then rounds — the first record of each candidate in the candidates' order, then the
second of each, then the third —, then the weak variants; each record once (its kind and number), at most `MAX_OFFERS`.
"""

import re
from collections.abc import Collection, Sequence
from datetime import date
from typing import Any, TypeVar

from app.tracker.candidates import name_key

EXACT, END, START = 3, 2, 1
PER_CANDIDATE = 3  # records a candidate gives
MAX_OFFERS = 5
NEW_FOR_YEARS = 2  # a record is new from the same day this many years ago
OLD = 3  # the group of a record with a date before that day
_ROMAN = {
    numeral: str(number) for number, numeral in enumerate(
        ("ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi", "xvii",
         "xviii", "xix", "xx"),
        start=2,
    )
}
_SEPARATOR = re.compile(r":|\s[-–—]\s")

Offered = TypeVar("Offered")  # anything with `kind` and `external_id`: a record of a source or an offer


def new_from(today: date) -> date:
    """The first day a record counts as new: the same day `NEW_FOR_YEARS` years ago (29 February → 28 February)."""
    try:
        return today.replace(year=today.year - NEW_FOR_YEARS)
    except ValueError:
        return today.replace(year=today.year - NEW_FOR_YEARS, day=28)


def is_roman(word: str) -> bool:
    """A Roman number II–XX, in any case."""
    return word.casefold() in _ROMAN


def numbered_key(name: str) -> str:
    """The name key with each lone Roman number II–XX written in Arabic."""
    return " ".join(_ROMAN.get(word, word) for word in name_key(name).split())


def _names(record: Any) -> list[str]:
    return [name for name in (record.name, record.original_name, *record.other_names) if name]


def match(name: str, record: Any) -> int:
    """`EXACT`, `END`, `START` (an expansion: never) or 0, the best over the names of the record."""
    wanted = numbered_key(name)
    if not wanted:
        return 0
    found = 0
    for other in _names(record):
        key = numbered_key(other)
        if key == wanted:
            return EXACT
        if any(numbered_key(other[separator.end():]) == wanted for separator in _SEPARATOR.finditer(other)):
            found = END
        elif key.startswith(f"{wanted} ") and not record.expansion and found < START:
            found = START
    return found


def group(record: Any, years: Collection[int], new_since: date) -> int:
    """0 a year of the item, 1 new with a date (its period starts on `new_since` or later), 2 without a date (counted
    as new), `OLD` the rest."""
    released = record.released
    if not released.announced:
        return 2
    if released.year in years:
        return 0
    return 1 if released.start >= new_since else OLD


def _popularity(record: Any) -> float:
    return 0.0 if record.popularity is None else record.popularity


def ranked(names: Sequence[str], records: Sequence[Any], *, years: Collection[int], new_since: date) -> list[Any]:
    """The variants a candidate written as `names` (its normal form, its written one) gives from an answer, in order,
    at most `PER_CANDIDATE`; none — no record matches."""
    scored = [(max(match(name, record) for name in names), index, record) for index, record in enumerate(records)]
    if any(level == EXACT for level, _, _ in scored):
        scored = [s for s in scored if s[0] != START]
    kept = [s for s in scored if s[0]]
    sound = [s for s in kept if group(s[2], years, new_since) != OLD or s[2].popularity != 0]  # None is never noise
    kept = sound or kept
    ordered = sorted(kept, key=lambda s: (-s[0], group(s[2], years, new_since), -_popularity(s[2]), s[1]))
    return [record for _, _, record in ordered][:PER_CANDIDATE]


def first_exact(name: str, records: Sequence[Any], *, years: Collection[int], new_since: date) -> Any | None:
    """The first record (by group, popularity and the source's order) one of whose names has exactly the key of `name`;
    None — no such record. The first step of the bridge (4.3 of 9.2b)."""
    exact = [(index, record) for index, record in enumerate(records) if match(name, record) == EXACT]
    if not exact:
        return None
    return min(exact, key=lambda s: (group(s[1], years, new_since), -_popularity(s[1]), s[0]))[1]


def listed(linked: Sequence[Offered], chosen: Sequence[Sequence[Offered]], weak: Sequence[Offered]) -> list[Offered]:
    """The list: `linked` (the records of the links), the rounds of `chosen` (the variants of each searched candidate,
    in the candidates' order), then `weak`; each record once, at most `MAX_OFFERS`."""
    found: list[Offered] = []
    taken: set[tuple[Any, str]] = set()
    rounds = [records[number] for number in range(PER_CANDIDATE) for records in chosen if number < len(records)]
    for record in [*linked, *rounds, *weak]:
        key = (record.kind, record.external_id)
        if key not in taken and len(found) < MAX_OFFERS:
            taken.add(key)
            found.append(record)
    return found
