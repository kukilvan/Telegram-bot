"""Offers of an inbox item: the records the sources give for its links and its name candidates, in the order the owner
sees them (spec 3 and 5 of stage 6.4); the offer and its card are `offer_cards`.

An offer («предложение») is a record of a source shown as «Это оно?» with «Да» / «Нет»; a search suggestion of the
source is a `Suggestion`. Every request goes through `Titles` (the search of the kind, or a lookup by the number of a
link): ahead of the paced polling, and each record marked with its title when it is in the list.

- Links: each of the first 3 links of a source is looked up (a Steam number IGDB does not know gives the name Steam
  calls it, a name candidate of the game; a Meta store number it does not know gives nothing); the item's kind is the
  kind of the first offer. A kind press looks the links of that kind up again, before its candidates (8.3 of 9.1d).
- Candidates: those whose weight is at least half of the first one's, at most 3; a candidate's records that match it
  by the name key — exact, then prefix — at most 2, new first (5.3); the first candidate alone, with no match, takes the
  source's first record as a weak offer. A name message of 2 words or more with no match is searched again without one
  word at a time to correct a typo (5.4); a source that searches in English (TMDb) is asked the shortened name in
  English too when its own language gives no close name, and the offer is then the record of the same id in the
  source's language (8.2 of 9.1d, KI-61).
- Companies: before the searches the candidates are asked about once, and the companies of IGDB are dropped (7.3 of
  9.1d), so the next name moves up.
- At most 3 offers in all, each record once. A source failing before the first offer fails the analysis; after it,
  the failure goes to the log and what was found is shown.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any

from app.tracker.candidate_links import IMDB, META, STEAM, SourceLink
from app.tracker.candidates import WHOLE, Candidate, name_key
from app.tracker.errors import SourceFailed, SourceNotConfigured
from app.tracker.models import TitleKind
from app.tracker.offer_cards import CORRECTED, HEADING, Offer, offer_of

if TYPE_CHECKING:
    from app.tracker.polling import Pollers
    from app.tracker.titles import Titles

MAX_OFFERS = 3
MAX_CANDIDATES = 3  # candidates searched
PER_CANDIDATE = 2  # records a candidate gives
MAX_TYPO_SEARCHES = 3  # searches of the name without one word
CLOSE = 0.85  # `difflib` ratio of the keys of a close name (5.4)
NEW_FOR_YEARS = 2  # a record is new from the same day this many years ago
MAX_COMPANY_ASKED = 10  # candidates asked about at once: which of them are companies of IGDB
_LATIN_LETTER = re.compile(r"[A-Za-z]")

EXACT, PREFIX = 2, 1
_IMDB_KINDS = (TitleKind.MOVIE, TitleKind.SERIES)  # what TMDb's `/find` of an IMDb link may answer


@dataclass(frozen=True)
class Found:
    """What the searches of an item gave. No offers: `not_connected` (games without the keys of IGDB) or `failed` (a
    source did not answer) says why, else nothing was found."""

    offers: tuple[Offer, ...] = ()
    kind: TitleKind | None = None  # of the links: the kind of the first offer; None — the links gave nothing
    failed: bool = False
    not_connected: bool = False


def new_from(today: date) -> date:
    """The first day a record counts as new: the same day `NEW_FOR_YEARS` years ago (29 February → 28 February)."""
    try:
        return today.replace(year=today.year - NEW_FOR_YEARS)
    except ValueError:
        return today.replace(year=today.year - NEW_FOR_YEARS, day=28)


def searched(candidates: Sequence[Candidate]) -> list[Candidate]:
    """The candidates searched: those whose weight is at least half of the first one's, at most `MAX_CANDIDATES`; the
    first one always, also with a weight under zero (the subject of a plural verb)."""
    if not candidates:
        return []
    least = min(candidates[0].weight / 2, candidates[0].weight)
    return [c for c in candidates if c.weight >= least][:MAX_CANDIDATES]


def _names(record: Any) -> list[str]:
    return [name for name in (record.name, record.original_name, *record.other_names) if name]


def match(name: str, record: Any) -> int:
    """`EXACT` when a name of the record has the key of `name`, `PREFIX` when one starts with it and a space, else 0."""
    wanted = name_key(name)
    if not wanted:
        return 0
    found = 0
    for key in map(name_key, _names(record)):
        if key == wanted:
            return EXACT
        if key.startswith(f"{wanted} "):
            found = PREFIX
    return found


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


def _closest(name: str, records: Sequence[Any]) -> tuple[str, Any] | None:
    """The corrected name and its record: the closest name to `name` at a ratio of `CLOSE` or more (the earlier record
    on a tie); None — nothing close."""
    scored = [(_close_name(name, record), index, record) for index, record in enumerate(records)]
    close = [s for s in scored if s[0][0] >= CLOSE]
    if not close:
        return None
    (_, corrected), _, record = max(close, key=lambda s: (s[0][0], -s[1]))
    return corrected, record


class _Gathered:
    """The offers so far, each record once, at most `MAX_OFFERS`, and the order of 5.3 for the records of a group."""

    def __init__(self, years: Sequence[int], new_since: date) -> None:
        self.years = set(years)
        self.new_since = new_since
        self.offers: list[Offer] = []

    @property
    def full(self) -> bool:
        return len(self.offers) >= MAX_OFFERS

    def add(self, records: Sequence[Any], heading: str) -> None:
        for record in records:
            taken = {(o.kind, o.external_id) for o in self.offers}
            if not self.full and (record.kind, record.external_id) not in taken:
                self.offers.append(offer_of(record, heading))

    def group(self, record: Any) -> int:
        """0 a year of the item, 1 new with a date (its period starts after `new_since`), 2 without a date (counted as
        new), 3 the rest."""
        released = record.released
        if not released.announced:
            return 2
        if released.year in self.years:
            return 0
        return 1 if released.start >= self.new_since else 3

    def matching(self, name: str, records: Sequence[Any]) -> list[Any]:
        """The records that match `name`: exact first, then prefix, each group new first, then the order of the source;
        at most `PER_CANDIDATE`."""
        scored = [(match(name, record), index, record) for index, record in enumerate(records)]
        ordered = sorted((s for s in scored if s[0]), key=lambda s: (-s[0], self.group(s[2]), s[1]))
        return [record for _, _, record in ordered][:PER_CANDIDATE]


class OfferSearch:
    """The searches of an item through the sources of the core."""

    def __init__(
        self, titles: "Titles", pollers: "Pollers", imdb_source: Any = None, company_source: Any = None
    ) -> None:
        self.titles = titles
        self.pollers = pollers
        self.imdb_source = imdb_source
        self.company_source = company_source

    async def by_kind(
        self, kind: TitleKind, candidates: Sequence[Candidate], *, links: Sequence[SourceLink] = (),
        name_message: bool, years: Sequence[int], new_since: date,
    ) -> Found:
        """The offers of the links of the kind the owner chose, looked up again (8.3 of 9.1d: an IMDb link for a movie
        or a series; a link of another kind is not looked up), then of the name candidates in the source of the kind."""
        gathered = _Gathered(years, new_since)
        candidates = await self._without_companies(candidates)
        ours = [link for link in links if link.kind is kind or (link.source == IMDB and kind in _IMDB_KINDS)]
        _, named, not_connected = await self._of_links(ours, gathered, kind)
        ranked = [*(candidate for candidate, _ in named), *candidates]  # a Steam name weighs `WHOLE`: it comes first
        try:
            await self._of_candidates(kind, ranked, name_message, gathered)
        except SourceNotConfigured:
            return Found(kind=kind, not_connected=True)
        except SourceFailed as exc:
            logging.warning("searching the offers of an inbox item failed: %r", exc)
            return Found(kind=kind, failed=True)
        if not gathered.offers and not_connected:
            return Found(kind=kind, not_connected=True)
        return Found(tuple(gathered.offers), kind)

    async def by_links(
        self, links: Sequence[SourceLink], candidates: Sequence[Candidate], *, years: Sequence[int], new_since: date
    ) -> Found:
        """The offers of the links, then of the name candidates in the source of the kind of the first one. A link that
        fails or that nobody knows gives nothing; no offer at all — the item goes on as one without links."""
        gathered = _Gathered(years, new_since)
        kind, named, not_connected = await self._of_links(links, gathered)
        # the kind of the first link that gave an offer; none did — the kind of a Steam name, searched below
        kind = kind or next((of_kind for _, of_kind in named), None)
        if kind is None:
            return Found(not_connected=not_connected)
        candidates = await self._without_companies(candidates)  # asked only when the names are searched (review 9.1d, F3)
        ours = [candidate for candidate, of_kind in named if of_kind is kind]  # a Steam name is a name of a game
        ranked = sorted([*ours, *candidates], key=lambda c: (-c.weight, c.first))
        try:
            await self._of_candidates(kind, ranked, False, gathered)
        except (SourceFailed, SourceNotConfigured) as exc:  # no offer yet: the item goes on as one without links
            logging.warning("searching the names of an inbox item with links failed: %r", exc)
        return Found(tuple(gathered.offers), kind if gathered.offers else None)

    async def _of_links(
        self, links: Sequence[SourceLink], gathered: _Gathered, only: TitleKind | None = None
    ) -> tuple[TitleKind | None, list[tuple[Candidate, TitleKind]], bool]:
        """The records of the links into `gathered` (`only`: those of this kind), and what the lookups say: the kind of
        the first record, the names Steam gives the numbers IGDB does not know (with the kind of their link), and
        whether a source had no keys. A link that fails goes to the log and gives nothing."""
        named: list[tuple[Candidate, TitleKind]] = []
        kind: TitleKind | None = None
        not_connected = False
        for link in links:
            try:
                records, steam_name = await self._look_up(link)
            except SourceNotConfigured:
                not_connected = True
                continue
            except SourceFailed as exc:
                logging.warning("looking up a link of an inbox item failed: %r", exc)
                continue
            records = [record for record in records if only is None or record.kind is only]
            gathered.add(records, HEADING)
            if records and kind is None:
                kind = records[0].kind
            if steam_name:
                named.append((Candidate(steam_name, WHOLE, -1), link.kind))
        return kind, named, not_connected

    # --- the requests ---------------------------------------------------------------------------

    async def _look_up(self, link: SourceLink) -> tuple[list[Any], str | None]:
        """The records a link names, and the name Steam gives a number IGDB does not know."""
        if link.source == IMDB:  # TMDb's `/find` answers a movie or a series
            if self.imdb_source is None:
                return [], None
            source = self.imdb_source
            return await self.titles.look_up(source, lambda: _listed(source.suggest_by_imdb(link.ref))), None
        try:
            source = self.pollers.of(link.kind).source
        except KeyError:  # the core has no source of that kind
            return [], None
        if link.source == META:  # nothing is asked of the Meta store: a number IGDB does not know gives no name
            return await self.titles.look_up(source, lambda: source.suggest_by_meta(link.ref)), None
        if link.source != STEAM:
            return await self.titles.look_up(source, lambda: _listed(source.suggest_by_id(link.ref))), None
        records = await self.titles.look_up(source, lambda: source.suggest_by_steam(link.ref))
        return records, (None if records else await source.steam_name(link.ref))

    async def _search(self, kind: TitleKind, query: str, tolerated: bool, english: bool = False) -> list[Any] | None:
        """The search of the kind (`english`: the English names). A failure raises, unless `tolerated` (something was
        found already): then it goes to the log and the answer is None — no more searches."""
        try:
            return await self.titles.search(kind, query, english)
        except KeyError as exc:  # the core has no source of that kind: as if it failed
            failure = SourceFailed(kind.value)
            failure.__cause__ = exc
        except SourceFailed as exc:
            failure = exc
        if not tolerated:
            raise failure
        logging.warning("a search of an inbox item failed after an offer was found: %r", failure)
        return None

    # --- the candidates -------------------------------------------------------------------------

    async def _without_companies(self, candidates: Sequence[Candidate]) -> list[Candidate]:
        """The candidates but the companies of IGDB (7.3 of 9.1d): one request for the first `MAX_COMPANY_ASKED` with a
        Latin letter, none to ask — none sent; a name message and a name Steam gave (weight `WHOLE`) are not asked. No
        keys, a failure or a 429: the warning goes to the log and the candidates stay as they are."""
        asked = [c.name for c in candidates if c.weight < WHOLE and _LATIN_LETTER.search(c.name)][:MAX_COMPANY_ASKED]
        if self.company_source is None or not asked:
            return list(candidates)
        try:
            companies = await self.company_source.companies(asked)
        except Exception as exc:  # the answer of a service never fails the analysis
            logging.warning("asking IGDB which candidates of an inbox item are companies failed: %r", exc)
            return list(candidates)
        return [c for c in candidates if name_key(c.name) not in companies]

    async def _of_candidates(
        self, kind: TitleKind, candidates: Sequence[Candidate], name_message: bool, gathered: _Gathered
    ) -> None:
        for number, candidate in enumerate(searched(candidates)):
            if gathered.full:
                return
            records = await self._search(kind, candidate.name, bool(gathered.offers))
            if records is None:
                return
            picked = gathered.matching(candidate.name, records)
            if picked or number > 0:
                gathered.add(picked, HEADING)
                continue
            if name_message and len(candidate.name.split()) >= 2:
                corrected = await self._corrected(kind, candidate.name, gathered, bool(gathered.offers or records))
                gathered.add(corrected, CORRECTED)
            gathered.add(records[:1], HEADING)  # the weak offer: the source found it by a name it does not return

    async def _corrected(self, kind: TitleKind, name: str, gathered: _Gathered, tolerated: bool) -> list[Any]:
        """A typo of a name message (5.4): the name without one word, from the last word to the first, until a search
        gives a close record — in the source's language, then in English when the source can (8.2 of 9.1d); then its
        corrected name is searched in the source's language. Nothing close: no offers."""
        words = name.split()
        english = self._searches_in_english(kind)
        for dropped in list(reversed(range(len(words))))[:MAX_TYPO_SEARCHES]:
            shortened = " ".join(words[:dropped] + words[dropped + 1:])
            records = await self._search(kind, shortened, tolerated)
            if records is None:
                return []
            close, in_english = _closest(name, records), False
            if close is None and english:
                records = await self._search(kind, shortened, tolerated, english=True)
                if records is None:
                    return []
                close, in_english = _closest(name, records), True
            if close is None:
                continue
            corrected, record = close
            found = await self._search(kind, corrected, tolerated)
            if found is None:
                return [record]
            if in_english:  # the record of the same id has the name of the source's language; none — the English one
                return [next((r for r in found if r.external_id == record.external_id), record)]
            return gathered.matching(corrected, found) or [record]
        return []

    def _searches_in_english(self, kind: TitleKind) -> bool:
        """Whether the source of the kind gives English names by one more search (TMDb); Shikimori and IGDB give them in
        their answers already."""
        try:
            return bool(getattr(self.pollers.of(kind).source, "searches_in_english", False))
        except KeyError:
            return False


async def _listed(asked: Any) -> list[Any]:
    """A lookup that gives one record or None, as a list."""
    record = await asked
    return [] if record is None else [record]
