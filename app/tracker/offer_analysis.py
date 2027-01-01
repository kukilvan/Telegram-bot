"""What one analysis of an inbox item has found so far, and which name of a record a typo means (pure).

`Analysis` holds the variants of the searches with the query that found each, the budget spent and the language the item
is searched in; `closest` picks the record whose name is next to a mistyped one (5.4 of stage 6.4). The searches
themselves are `offers`, the order of the records `offer_ranking`.
"""

import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from difflib import SequenceMatcher
from typing import Any

from app.language import Language, current
from app.tracker import offer_ranking
from app.tracker.candidates import name_key
from app.tracker.models import TitleKind
from app.tracker.offer_cards import Offer, offer_of

CLOSE = 0.85  # `difflib` ratio of the keys of a close name (5.4)

_Key = tuple[TitleKind, str]  # a record: its kind and its number in the source


def _names(record: Any) -> list[str]:
    return [name for name in (record.name, record.original_name, *record.other_names) if name]


def _close_name(name: str, record: Any) -> tuple[float, str]:
    """The best ratio of the first words of a name of the record to `name` (as many words as `name` has) and those
    words without trailing punctuation; (0, "") when no name of the record is that long."""
    count = len(name.split())
    wanted = name_key(name)
    best = (0.0, "")
    for other in _names(record):
        words = other.split()
        if len(words) < count:
            continue
        head = " ".join(words[:count])
        ratio = SequenceMatcher(None, wanted, name_key(head)).ratio()
        if ratio > best[0]:
            best = (ratio, re.sub(r"[\W_]+$", "", head))
    return best


def closest(name: str, records: Sequence[Any]) -> tuple[str, Any] | None:
    """The corrected name and its record: the closest name to `name` at a ratio of `CLOSE` or more (the earlier record
    on a tie); None — nothing close."""
    scored = [(_close_name(name, record), index, record) for index, record in enumerate(records)]
    close = [s for s in scored if s[0][0] >= CLOSE]
    if not close:
        return None
    (_, corrected), _, record = max(close, key=lambda s: (s[0][0], -s[1]))
    return corrected, record


class Analysis:
    """One analysis of an item: the language it is searched in where a source answers in one, what it found so far (the
    offers of the links, the variants of each searched candidate, the weak ones) and by which query, the search requests
    spent, and whether the searches stopped (the budget, a failure after an offer)."""

    def __init__(self, years: Sequence[int], new_since: date, language: Language | None = None) -> None:
        self.post_language = language or current()
        self.years = set(years)
        self.new_since = new_since
        self.linked: list[Offer] = []
        self.chosen: list[list[Offer]] = []
        self.weak: list[Offer] = []
        self.queries: dict[_Key, str] = {}  # the query that found a record of the candidates
        self.searches = 0
        self.stopped = False

    @property
    def found(self) -> bool:
        return bool(self.linked or any(self.chosen) or self.weak)

    def choose(self, query: str, records: Sequence[Any], corrected: bool = False) -> None:
        """The variants of a candidate, in order, found by `query`."""
        self.chosen.append([self._kept(query, offer_of(record, corrected=corrected)) for record in records])

    def add_weak(self, query: str, record: Any) -> None:
        self.weak.append(self._kept(query, offer_of(record, weak=True)))

    def _kept(self, query: str, offer: Offer) -> Offer:
        self.queries.setdefault((offer.kind, offer.external_id), query)
        return offer

    def shown_queries(self) -> list[str]:
        """The queries that found the variants of the list, each once, in the order of the list; the offers of links,
        found by a lookup, have none."""
        keys = [(offer.kind, offer.external_id) for offer in self.offers()]
        return list(dict.fromkeys(self.queries[key] for key in keys if key in self.queries))

    def rename(self, records: Sequence[Any]) -> None:
        """The names and the poster of the variants among `records`, the same records in another language; a variant
        that is not among them keeps what it has."""
        answers = {(record.kind, record.external_id): record for record in records}

        def renamed(offer: Offer) -> Offer:
            key = (offer.kind, offer.external_id)
            if key not in answers or key not in self.queries:
                return offer
            record = answers[key]
            return replace(
                offer, name=record.name, original_name=record.original_name, poster=record.poster_path or offer.poster
            )

        self.chosen = [[renamed(offer) for offer in offers] for offers in self.chosen]
        self.weak = [renamed(offer) for offer in self.weak]

    def offers(self) -> tuple[Offer, ...]:
        return tuple(offer_ranking.listed(self.linked, self.chosen, self.weak))

    def ranked(self, names: Sequence[str], records: Sequence[Any]) -> list[Any]:
        return offer_ranking.ranked(names, records, years=self.years, new_since=self.new_since)

    def first_exact(self, name: str, records: Sequence[Any]) -> Any | None:
        return offer_ranking.first_exact(name, records, years=self.years, new_since=self.new_since)
