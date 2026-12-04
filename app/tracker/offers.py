"""The searches of the variants of an inbox item: its links, its name candidates, the companies, the bridge, the budget.

Section 4 of stage 9.2b; which records are variants and their order are `offer_ranking`, the offer and its card
`offer_cards`.

An offer («предложение», the owner's «вариант») is a record of a source shown for the item; a search suggestion of the
source is a `Suggestion`. Every request goes through `Titles` (the search of the kind, or a lookup by the number of a
link): ahead of the paced polling, and each record marked with its title when it is in the list.

- Links: each of the first 3 links of a source is looked up; a Steam number IGDB does not know gives the name Steam
  calls it, a Meta store number it does not know the slug of its address (KI-94): a name of a game, searched at once.
  The item's kind is the kind of the first offer. A kind press looks the links of that kind up again (8.3 of 9.1d).
- Companies: before the searches the candidates are asked about once; the companies of IGDB with 20 games or more are
  dropped, those with fewer keep `COMPANY_SHARE` of their weight, and the order is made again (4.2). The first candidate
  left is never lowered: «Rust Games» (2 games) and «Dispatch Games» (6) are studios of IGDB, «Rust» and «Dispatch» at
  the head of a post are the games.
- Candidates searched: those whose weight is at least a third of the first one's, at most 4, each name once (4.1).
- The queries of a candidate, each only while it has no variant and the budget lasts (4.3): its normal form, as written
  when that differs, for a game the bridge (a Russian name ending in a number: the name without the number, the English
  name of its exact record, that name with the number), and for the first candidate of a name message the typo (5.4 of
  6.4, 8.2 of 9.1d). A candidate with no match gives its answer's first record as a weak variant when it is the first
  one, a quote or a whole bold piece.
- The budget: at most `MAX_SEARCHES` search requests an analysis; the companies and the lookups of links do not count.
  When it ends the rest is not searched.
- A source failing before the first offer fails the analysis; after it, the failure goes to the log and what was found
  is shown.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any

from app.tracker import offer_ranking
from app.tracker.candidate_links import IMDB, META, STEAM, SourceLink
from app.tracker.candidates import WHOLE, Candidate, name_key
from app.tracker.errors import SourceFailed, SourceNotConfigured
from app.tracker.models import TitleKind
from app.tracker.name_forms import normal
from app.tracker.offer_cards import CORRECTED, HEADING, Offer, offer_of

if TYPE_CHECKING:
    from datetime import date

    from app.tracker.polling import Pollers
    from app.tracker.titles import Titles

MAX_SEARCHES = 10  # search requests of one analysis, the typo included
MAX_CANDIDATES = 4  # candidates searched
SEARCHED_SHARE = 1 / 3  # of the first candidate's weight: a lighter one is not searched
COMPANY_SHARE = 0.25  # of its weight a company of IGDB with fewer than 20 games keeps
MAX_TYPO_SEARCHES = 3  # searches of the name without one word
CLOSE = 0.85  # `difflib` ratio of the keys of a close name (5.4)
MAX_COMPANY_ASKED = 10  # candidates asked about at once: which of them are companies of IGDB
_LATIN_LETTER = re.compile(r"[A-Za-z]")
_CYRILLIC_WORD = re.compile(r"[А-Яа-яЁё]{2,}")
_BRIDGE_NUMBER = re.compile(r"[1-9]\d?")  # the last word of a name the bridge shortens: 1–99, or a Roman II–XX

_IMDB_KINDS = (TitleKind.MOVIE, TitleKind.SERIES)  # what TMDb's `/find` of an IMDb link may answer


@dataclass(frozen=True)
class Found:
    """What the searches of an item gave. No offers: `not_connected` (games without the keys of IGDB) or `failed` (a
    source did not answer) says why, else nothing was found."""

    offers: tuple[Offer, ...] = ()
    kind: TitleKind | None = None  # of the links: the kind of the first offer; None — the links gave nothing
    failed: bool = False
    not_connected: bool = False


def searched(candidates: Sequence[Candidate]) -> list[Candidate]:
    """The candidates searched: those whose weight is at least `SEARCHED_SHARE` of the first one's, at most
    `MAX_CANDIDATES`, each name key once; the first one always, also with a weight under zero (the subject of a plural
    verb)."""
    if not candidates:
        return []
    least = min(candidates[0].weight * SEARCHED_SHARE, candidates[0].weight)
    once = {name_key(c.name): c for c in reversed(candidates)}  # the first of each key
    return [c for c in candidates if c.weight >= least and once[name_key(c.name)] is c][:MAX_CANDIDATES]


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


def _closest(name: str, records: Sequence[Any]) -> tuple[str, Any] | None:
    """The corrected name and its record: the closest name to `name` at a ratio of `CLOSE` or more (the earlier record
    on a tie); None — nothing close."""
    scored = [(_close_name(name, record), index, record) for index, record in enumerate(records)]
    close = [s for s in scored if s[0][0] >= CLOSE]
    if not close:
        return None
    (_, corrected), _, record = max(close, key=lambda s: (s[0][0], -s[1]))
    return corrected, record


def _bridged(name: str) -> tuple[str, str] | None:
    """A name the bridge shortens — one with a Russian word whose last word is a number, 1–99 or Roman II–XX — split
    into the name without the number and the number; None for any other."""
    words = name.split()
    if len(words) < 2 or not _CYRILLIC_WORD.search(name):
        return None
    if not (_BRIDGE_NUMBER.fullmatch(words[-1]) or offer_ranking.is_roman(words[-1])):
        return None
    return " ".join(words[:-1]), words[-1]


class _Analysis:
    """One analysis of an item: what it found so far (the offers of the links, the variants of each searched candidate,
    the weak ones), the search requests spent, and whether the searches stopped (the budget, a failure after an offer)."""

    def __init__(self, years: Sequence[int], new_since: "date") -> None:
        self.years = set(years)
        self.new_since = new_since
        self.linked: list[Offer] = []
        self.chosen: list[list[Offer]] = []
        self.weak: list[Offer] = []
        self.searches = 0
        self.stopped = False

    @property
    def found(self) -> bool:
        return bool(self.linked or any(self.chosen) or self.weak)

    def offers(self) -> tuple[Offer, ...]:
        return tuple(offer_ranking.listed(self.linked, self.chosen, self.weak))

    def ranked(self, names: Sequence[str], records: Sequence[Any]) -> list[Any]:
        return offer_ranking.ranked(names, records, years=self.years, new_since=self.new_since)

    def first_exact(self, name: str, records: Sequence[Any]) -> Any | None:
        return offer_ranking.first_exact(name, records, years=self.years, new_since=self.new_since)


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
        name_message: bool, years: Sequence[int], new_since: "date",
    ) -> Found:
        """The offers of the links of the kind the owner chose, looked up again (8.3 of 9.1d: an IMDb link for a movie
        or a series; a link of another kind is not looked up), then of the name candidates in the source of the kind."""
        analysis = _Analysis(years, new_since)
        candidates = await self._weighed(candidates)
        ours = [link for link in links if link.kind is kind or (link.source == IMDB and kind in _IMDB_KINDS)]
        _, named, not_connected = await self._of_links(ours, analysis, kind)
        ranked = [*(candidate for candidate, _ in named), *candidates]  # a name of a link weighs `WHOLE`: it comes first
        try:
            await self._of_candidates(kind, ranked, name_message, analysis)
        except SourceNotConfigured:
            return Found(kind=kind, not_connected=True)
        except SourceFailed as exc:
            logging.warning("searching the offers of an inbox item failed: %r", exc)
            return Found(kind=kind, failed=True)
        offers = analysis.offers()
        if not offers and not_connected:
            return Found(kind=kind, not_connected=True)
        return Found(offers, kind)

    async def by_links(
        self, links: Sequence[SourceLink], candidates: Sequence[Candidate], *, years: Sequence[int], new_since: "date"
    ) -> Found:
        """The offers of the links, then of the name candidates in the source of the kind of the first one. A link that
        fails or that nobody knows gives nothing; no offer at all — the item goes on as one without links."""
        analysis = _Analysis(years, new_since)
        kind, named, not_connected = await self._of_links(links, analysis)
        # the kind of the first link that gave an offer; none did — the kind of a name of a link, searched below
        kind = kind or next((of_kind for _, of_kind in named), None)
        if kind is None:
            return Found(not_connected=not_connected)
        candidates = await self._weighed(candidates)  # asked only when the names are searched (review 9.1d, F3)
        ours = [candidate for candidate, of_kind in named if of_kind is kind]  # a name of a link is a name of a game
        ranked = sorted([*ours, *candidates], key=lambda c: (-c.weight, c.first))
        try:
            await self._of_candidates(kind, ranked, False, analysis)
        except (SourceFailed, SourceNotConfigured) as exc:  # no offer yet: the item goes on as one without links
            logging.warning("searching the names of an inbox item with links failed: %r", exc)
        offers = analysis.offers()
        return Found(offers, kind if offers else None)

    async def _of_links(
        self, links: Sequence[SourceLink], analysis: _Analysis, only: TitleKind | None = None
    ) -> tuple[TitleKind | None, list[tuple[Candidate, TitleKind]], bool]:
        """The records of the links into `analysis` (`only`: those of this kind), and what the lookups say: the kind of
        the first record, the names of the numbers IGDB does not know (Steam's name, the Meta slug) with the kind of
        their link, and whether a source had no keys. A link that fails goes to the log and gives nothing."""
        named: list[tuple[Candidate, TitleKind]] = []
        kind: TitleKind | None = None
        not_connected = False
        for link in links:
            try:
                records, name = await self._look_up(link)
            except SourceNotConfigured:
                not_connected = True
                continue
            except SourceFailed as exc:
                logging.warning("looking up a link of an inbox item failed: %r", exc)
                continue
            records = [record for record in records if only is None or record.kind is only]
            analysis.linked += [offer_of(record, HEADING) for record in records]
            if records and kind is None:
                kind = records[0].kind
            if name:
                named.append((Candidate(name, WHOLE, -1), link.kind))
        return kind, named, not_connected

    # --- the requests ---------------------------------------------------------------------------

    async def _look_up(self, link: SourceLink) -> tuple[list[Any], str | None]:
        """The records a link names, and the name of a number IGDB does not know: the one Steam gives, the slug of a
        Meta store address (nothing is asked of the Meta store)."""
        if link.source == IMDB:  # TMDb's `/find` answers a movie or a series
            if self.imdb_source is None:
                return [], None
            source = self.imdb_source
            return await self.titles.look_up(source, lambda: _listed(source.suggest_by_imdb(link.ref))), None
        try:
            source = self.pollers.of(link.kind).source
        except KeyError:  # the core has no source of that kind
            return [], None
        if link.source == META:
            records = await self.titles.look_up(source, lambda: source.suggest_by_meta(link.ref))
            return records, (None if records else link.slug or None)
        if link.source != STEAM:
            return await self.titles.look_up(source, lambda: _listed(source.suggest_by_id(link.ref))), None
        records = await self.titles.look_up(source, lambda: source.suggest_by_steam(link.ref))
        return records, (None if records else await source.steam_name(link.ref))

    async def _search(
        self, kind: TitleKind, query: str, analysis: _Analysis, english: bool = False
    ) -> list[Any] | None:
        """The search of the kind (`english`: the English names), counted in the budget. None — the searches stopped:
        the budget is spent, or a source failed after an offer was found (then the failure goes to the log). A failure
        before any offer raises."""
        if analysis.stopped or analysis.searches >= MAX_SEARCHES:
            analysis.stopped = True
            return None
        analysis.searches += 1
        try:
            return await self.titles.search(kind, query, english, expansions=True)
        except KeyError as exc:  # the core has no source of that kind: as if it failed
            failure = SourceFailed(kind.value)
            failure.__cause__ = exc
        except SourceFailed as exc:
            failure = exc
        if not analysis.found:
            raise failure
        logging.warning("a search of an inbox item failed after an offer was found: %r", failure)
        analysis.stopped = True
        return None

    # --- the candidates -------------------------------------------------------------------------

    async def _weighed(self, candidates: Sequence[Candidate]) -> list[Candidate]:
        """The candidates weighed by the companies of IGDB (4.2): one request for the first `MAX_COMPANY_ASKED` with a
        Latin letter, none to ask — none sent; a name message and a name of a link (weight `WHOLE`) are not asked. A
        company with 20 games or more is dropped, one with fewer keeps `COMPANY_SHARE` of its weight unless it is the
        first candidate left; the order is made again. No keys, a failure or a 429: the warning goes to the log and the
        candidates stay as they are."""
        asked = [c.name for c in candidates if c.weight < WHOLE and _LATIN_LETTER.search(c.name)][:MAX_COMPANY_ASKED]
        if self.company_source is None or not asked:
            return list(candidates)
        try:
            companies = await self.company_source.companies(asked)
        except Exception as exc:  # the answer of a service never fails the analysis
            logging.warning("asking IGDB which candidates of an inbox item are companies failed: %r", exc)
            return list(candidates)
        kept = [c for c in candidates if name_key(c.name) not in companies.dropped]
        weighed = [
            replace(c, weight=c.weight * COMPANY_SHARE) if number and name_key(c.name) in companies.lowered else c
            for number, c in enumerate(kept)
        ]
        return sorted(weighed, key=lambda c: (-c.weight, c.first))

    async def _of_candidates(
        self, kind: TitleKind, candidates: Sequence[Candidate], name_message: bool, analysis: _Analysis
    ) -> None:
        for number, candidate in enumerate(searched(candidates)):
            if analysis.stopped:
                return
            await self._of_candidate(kind, candidate, number == 0, name_message, analysis)

    async def _of_candidate(
        self, kind: TitleKind, candidate: Candidate, first: bool, name_message: bool, analysis: _Analysis
    ) -> None:
        """The queries of one candidate (4.3) until one gives a variant; none does — the weak variant, then the typo."""
        names = list(dict.fromkeys([normal(candidate.name), candidate.name]))  # the normal form first
        answer: list[Any] = []  # the first answer with a record: its first record may be the weak variant
        for query in names:
            records = await self._search(kind, query, analysis)
            if records is None:
                return
            answer = answer or records
            picked = analysis.ranked(names, records)
            if picked:
                analysis.chosen.append([offer_of(record, HEADING) for record in picked])
                return
        if kind is TitleKind.GAME and (bridged := _bridged(names[0])):
            picked = await self._bridge(*bridged, analysis)
            if picked:
                analysis.chosen.append([offer_of(record, HEADING) for record in picked])
                return
        if answer and (first or candidate.strong):  # found by a name the source does not return; listed last
            analysis.weak.append(offer_of(answer[0], HEADING, weak=True))
        if first and name_message and len(candidate.name.split()) >= 2:
            if corrected := await self._corrected(kind, candidate.name, analysis):
                analysis.chosen.append([offer_of(record, CORRECTED) for record in corrected])

    async def _bridge(self, shortened: str, number: str, analysis: _Analysis) -> list[Any]:
        """From a Russian series name to the English one (4.3): «Ведьмак» is searched, the English name of its first
        exact record with the number («The Witcher 4») is searched, and what matches it is a variant. Two requests;
        nothing exact at the first — no second."""
        records = await self._search(TitleKind.GAME, shortened, analysis)
        record = None if records is None else analysis.first_exact(shortened, records)
        if record is None or not record.original_name:
            return []
        english = f"{record.original_name} {number}"
        found = await self._search(TitleKind.GAME, english, analysis)
        return [] if found is None else analysis.ranked([english], found)

    async def _corrected(self, kind: TitleKind, name: str, analysis: _Analysis) -> list[Any]:
        """A typo of a name message (5.4): the name without one word, from the last word to the first, until a search
        gives a close record — in the source's language, then in English when the source can (8.2 of 9.1d); then its
        corrected name is searched in the source's language. Nothing close: no offers."""
        words = name.split()
        english = self._searches_in_english(kind)
        for dropped in list(reversed(range(len(words))))[:MAX_TYPO_SEARCHES]:
            shortened = " ".join(words[:dropped] + words[dropped + 1:])
            records = await self._search(kind, shortened, analysis)
            if records is None:
                return []
            close, in_english = _closest(name, records), False
            if close is None and english:
                records = await self._search(kind, shortened, analysis, english=True)
                if records is None:
                    return []
                close, in_english = _closest(name, records), True
            if close is None:
                continue
            corrected, record = close
            found = await self._search(kind, corrected, analysis)
            if found is None:
                return [record]
            if in_english:  # the record of the same id has the name of the source's language; none — the English one
                return [next((r for r in found if r.external_id == record.external_id), record)]
            return analysis.ranked([corrected], found) or [record]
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
