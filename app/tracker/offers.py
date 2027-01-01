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
- The language (8.4 of 8.2): TMDb is asked in the language of the post, whatever the app speaks; the variants of the list
  are then searched once more in the language of now, when it is another, for their names and posters. The typo is also
  looked for in the other language. Shikimori and IGDB give every name in one answer and are asked as always.
- The budget: at most `MAX_SEARCHES` search requests an analysis; the companies and the lookups of links do not count.
  When it ends the rest is not searched.
- A source failing before the first offer fails the analysis; after it, the failure goes to the log and what was found
  is shown.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from app.language import Language, current, using
from app.tracker import offer_ranking
from app.tracker.candidate_links import IMDB, META, STEAM, SourceLink
from app.tracker.candidates import WHOLE, Candidate, name_key
from app.tracker.errors import SourceFailed, SourceNotConfigured
from app.tracker.models import TitleKind
from app.tracker.name_forms import normal
from app.tracker.offer_analysis import Analysis, closest
from app.tracker.offer_cards import Offer, offer_of

if TYPE_CHECKING:
    from datetime import date

    from app.tracker.polling import Pollers
    from app.tracker.titles import Titles

MAX_SEARCHES = 10  # search requests of one analysis, the typo included
MAX_CANDIDATES = 4  # candidates searched
SEARCHED_SHARE = 1 / 3  # of the first candidate's weight: a lighter one is not searched
COMPANY_SHARE = 0.25  # of its weight a company of IGDB with fewer than 20 games keeps
MAX_TYPO_SEARCHES = 3  # searches of the name without one word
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


def _bridged(name: str) -> tuple[str, str] | None:
    """A name the bridge shortens — one with a Russian word whose last word is a number, 1–99 or Roman II–XX — split
    into the name without the number and the number; None for any other."""
    words = name.split()
    if len(words) < 2 or not _CYRILLIC_WORD.search(name):
        return None
    if not (_BRIDGE_NUMBER.fullmatch(words[-1]) or offer_ranking.is_roman(words[-1])):
        return None
    return " ".join(words[:-1]), words[-1]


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
        name_message: bool, years: Sequence[int], new_since: "date", language: Language | None = None,
    ) -> Found:
        """The offers of the links of the kind the owner chose, looked up again (8.3 of 9.1d: an IMDb link for a movie
        or a series; a link of another kind is not looked up), then of the name candidates in the source of the kind.
        `language`: that of the post (`candidates.language_of`), None — of now."""
        analysis = Analysis(years, new_since, language)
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
        self, links: Sequence[SourceLink], candidates: Sequence[Candidate], *, years: Sequence[int], new_since: "date",
        language: Language | None = None,
    ) -> Found:
        """The offers of the links, then of the name candidates in the source of the kind of the first one. A link that
        fails or that nobody knows gives nothing; no offer at all — the item goes on as one without links."""
        analysis = Analysis(years, new_since, language)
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
        self, links: Sequence[SourceLink], analysis: Analysis, only: TitleKind | None = None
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
            analysis.linked += [offer_of(record) for record in records]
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
        self, kind: TitleKind, query: str, analysis: Analysis, language: Language | None = None
    ) -> list[Any] | None:
        """The search of the kind, counted in the budget; TMDb answers in `language`, None — in that of the analysis.
        None — the searches stopped: the budget is spent, or a source failed after an offer was found (then the failure
        goes to the log). A failure before any offer raises."""
        if analysis.stopped or analysis.searches >= MAX_SEARCHES:
            analysis.stopped = True
            return None
        analysis.searches += 1
        try:
            if not self._answers_in_one_language(kind):
                return await self.titles.search(kind, query, expansions=True)
            with using(language or analysis.post_language):
                return await self.titles.search(kind, query, expansions=True)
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
        self, kind: TitleKind, candidates: Sequence[Candidate], name_message: bool, analysis: Analysis
    ) -> None:
        for number, candidate in enumerate(searched(candidates)):
            if analysis.stopped:
                return  # a search more would be refused too
            await self._of_candidate(kind, candidate, number == 0, name_message, analysis)
        await self._in_the_language_of_now(kind, analysis)

    async def _in_the_language_of_now(self, kind: TitleKind, analysis: Analysis) -> None:
        """The variants TMDb gave in another language are searched once more in the language of now for their names and
        posters (8.4 of 8.2), last, with what the budget has left: a name in the other language is better than a variant
        not found."""
        if analysis.post_language is current() or not self._answers_in_one_language(kind):
            return
        for query in analysis.shown_queries():
            records = await self._search(kind, query, analysis, current())
            if records is None:
                return
            analysis.rename(records)

    async def _of_candidate(
        self, kind: TitleKind, candidate: Candidate, first: bool, name_message: bool, analysis: Analysis
    ) -> None:
        """The queries of one candidate (4.3) until one gives a variant; none does — the weak variant, then the typo."""
        names = list(dict.fromkeys([normal(candidate.name), candidate.name]))  # the normal form first
        answer, asked = [], ""  # the first answer with a record: its first record may be the weak variant
        for query in names:
            records = await self._search(kind, query, analysis)
            if records is None:
                return
            if records and not answer:
                answer, asked = records, query
            picked = analysis.ranked(names, records)
            if picked:
                analysis.choose(query, picked)
                return
        if kind is TitleKind.GAME and (bridged := _bridged(names[0])):
            picked = await self._bridge(*bridged, analysis)
            if picked:
                analysis.choose(names[0], picked)
                return
        if answer and (first or candidate.strong):  # found by a name the source does not return; listed last
            analysis.add_weak(asked, answer[0])
        if first and name_message and len(candidate.name.split()) >= 2:
            corrected, query = await self._corrected(kind, candidate.name, analysis)
            if corrected:
                analysis.choose(query, corrected, corrected=True)

    async def _bridge(self, shortened: str, number: str, analysis: Analysis) -> list[Any]:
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

    async def _corrected(self, kind: TitleKind, name: str, analysis: Analysis) -> tuple[list[Any], str]:
        """A typo of a name message (5.4): the name without one word, from the last word to the first, until a search
        gives a close record — in the language of the analysis, then in the other one when an answer has one (8.2 of
        9.1d, 8.4 of 8.2); then its corrected name is searched in the language of the analysis. The records and the query
        that finds them; nothing close: no records."""
        words = name.split()
        languages = [analysis.post_language]
        if self._answers_in_one_language(kind):
            languages.append(Language.RU if analysis.post_language is Language.EN else Language.EN)
        for dropped in list(reversed(range(len(words))))[:MAX_TYPO_SEARCHES]:
            shortened = " ".join(words[:dropped] + words[dropped + 1:])
            close, language = None, analysis.post_language
            for language in languages:
                records = await self._search(kind, shortened, analysis, language)
                if records is None:
                    return [], ""
                if close := closest(name, records):
                    break
            if close is None:
                continue
            corrected, record = close
            found = await self._search(kind, corrected, analysis)
            if found is None:
                return [record], corrected
            if language is not analysis.post_language:  # the same record in the language of the analysis; none — the one found
                return [next((r for r in found if r.external_id == record.external_id), record)], corrected
            return analysis.ranked([corrected], found) or [record], corrected
        return [], ""

    def _answers_in_one_language(self, kind: TitleKind) -> bool:
        """Whether an answer of the source of the kind has names of one language, so the others are one more search
        (TMDb); Shikimori and IGDB give every name in their answers."""
        try:
            return bool(getattr(self.pollers.of(kind).source, "answers_in_one_language", False))
        except KeyError:
            return False


async def _listed(asked: Any) -> list[Any]:
    """A lookup that gives one record or None, as a list."""
    record = await asked
    return [] if record is None else [record]
