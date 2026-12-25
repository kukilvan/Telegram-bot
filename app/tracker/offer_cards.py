"""An offer as the item keeps it, its lines in the bot's list of variants and its row for the tab (pure).

An offer — a variant to the owner — is a record of a source shown in the one list of an inbox item: how it is stored in
`inbox_items.offers` and read back, the heading of the list and the two lines of a variant (spec 5.1, 6.2 of 9.2b). Its
date is as precise as the source knows it (8.1 of 9.1d): «выйдет в 2028», never a made-up day; an offer stored before
keeps its day. An offer keeps whether it came from a corrected typo, whether it is an expansion or an update of a game
(«дополнение»), whether it is weak and whether the owner added it from this item; one stored before 9.2b.04 reads its
old `heading` for the first and the rest as false (its `shown` is no longer read).

The searches that find the records are `offers`; this module only holds what is found and how it reads.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from app.language import Phrase, say
from app.tracker.candidates import name_key
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind, TitleStatus
from app.tracker.moment_words import release_ahead
from app.tracker.platforms import shown_line
from app.tracker.release_dates import NOT_ANNOUNCED_LABEL, ReleaseDate
from app.tracker.results import VariantRow

IN_POST = Phrase("Нашёл в посте:", "Found in the post:")  # the heading of the list of a post
OF_NAME = Phrase("Нашёл:", "Found:")  # ... of a name message
CORRECTED = Phrase("Возможно, вы имели в виду:", "Did you mean:")  # ... when every variant comes from a corrected typo
IN_LIST_WORDS = Phrase("уже в списке", "already in the list")  # the title is in the list, not added from this item
ADDED_WORDS = Phrase("✅ добавлено", "✅ added")  # added from this item
NO_DATE = NOT_ANNOUNCED_LABEL
# the word of an expansion or an update, as the List says it (`pollers.game.EXPANSION_TAG`)
EXPANSION_WORD = Phrase("дополнение", "expansion")


@dataclass(frozen=True)
class Offer:
    """A record of a source in the list of an item. `corrected`: found by a corrected typo; `expansion`: an expansion
    or an update of a game; `weak`: no name of it matched its candidate (4.5 of 9.2b); `added`: the owner added it from
    this item; `title_id`: the title in the list it is, as the search found it (not stored: whether a variant's title
    is in the list is read each time the list is shown)."""

    kind: TitleKind
    external_id: str
    name: str
    original_name: str
    released: ReleaseDate
    details: str | None
    poster: str | None  # as the title stores it (`poster_path`)
    corrected: bool = False
    expansion: bool = False
    weak: bool = False
    added: bool = False
    title_id: int | None = None

    def stored(self) -> dict[str, Any]:
        """As the item keeps it (`inbox_items.offers`)."""
        return {
            "kind": self.kind.value,
            "external_id": self.external_id,
            "name": self.name,
            "original_name": self.original_name,
            "released": self.released.text,  # «2027-02-12», «2027-Q4», «2028»
            "details": self.details,
            "poster": self.poster,
            "corrected": self.corrected,
            "expansion": self.expansion,
            "weak": self.weak,
            "added": self.added,
        }

    @classmethod
    def read(cls, raw: dict[str, Any]) -> "Offer":
        """What `stored` wrote, strictly: garbage is a bug of ours (rule 9)."""
        return cls(
            kind=TitleKind(raw["kind"]),
            external_id=str(raw["external_id"]),
            name=raw["name"],
            original_name=raw.get("original_name") or "",
            released=ReleaseDate.parse(raw.get("released")),  # an old stored day reads as a day
            details=raw.get("details"),
            poster=raw.get("poster"),
            # an offer stored before 9.2b.04 has its card's heading instead
            corrected=bool(raw.get("corrected")) or raw.get("heading") == CORRECTED,
            expansion=bool(raw.get("expansion")),  # absent in an offer stored before 9.2b
            weak=bool(raw.get("weak")),
            added=bool(raw.get("added")),  # absent before 9.2b.04
        )


def offer_of(suggestion: Any, corrected: bool = False, weak: bool = False) -> Offer:
    return Offer(
        kind=suggestion.kind,
        external_id=suggestion.external_id,
        name=suggestion.name,
        original_name=suggestion.original_name,
        released=suggestion.released,
        details=suggestion.details,
        poster=suggestion.poster_path,
        corrected=corrected,
        expansion=suggestion.expansion,
        weak=weak,
        title_id=suggestion.title_id,
    )


def released_line(released: ReleaseDate, today: date) -> str:
    """An exact day after today: «выйдет 12 февраля 2027»; an approximate date whose period has not ended: «выйдет в
    2028», «выйдет во 2 квартале 2027», «выйдет в январе 2027»; anything else the year («2026»); not announced: «дата не
    объявлена»."""
    if not released.announced:
        return str(NO_DATE)
    if released.exact and released.start > today or not released.exact and released.end >= today:
        return say(f"выйдет {released.phrase}", f"coming {released.phrase}")
    return str(released.year)


def list_heading(offers: Sequence[Offer], name_message: bool) -> str:
    """The heading of the list (6.2): «Возможно, вы имели в виду:» when every variant comes from a corrected typo,
    «Нашёл:» for a name message, «Нашёл в посте:» otherwise."""
    if offers and all(offer.corrected for offer in offers):
        return str(CORRECTED)
    return str(OF_NAME if name_message else IN_POST)


def other_name(offer: Offer) -> str:
    """The original name of a variant when its key differs from the name's; else empty."""
    return offer.original_name if name_key(offer.original_name) != name_key(offer.name) else ""


def variant_text(offer: Offer, today: date, in_list: bool) -> str:
    """The two lines of a variant as the bot's list shows them (6.2): the icon and the name, « (original name)» when it
    differs; then the parts that exist of «дополнение», the date, the platforms of a game, and «уже в списке» (in the
    list, not added from this item) or «✅ добавлено» (added from this item)."""
    first = f"{KINDS[offer.kind].icon} {offer.name}"
    if original := other_name(offer):
        first += f" ({original})"
    mark = str(ADDED_WORDS) if offer.added else str(IN_LIST_WORDS) if in_list else None
    parts = (str(EXPANSION_WORD) if offer.expansion else None, released_line(offer.released, today), shown_line(offer.details), mark)
    return f"{first}\n" + " · ".join(part for part in parts if part)


def variant_row(number: int, offer: Offer, today: date, title_id: int | None, status: TitleStatus | None) -> VariantRow:
    """A variant for the bot's list (`text`, `button`) and for the tab (the fields of its row, spec 4.1 of 9.2c · 6);
    `title_id` and `status`: of the title in the list it is, None when it is none."""
    year = offer.released.year
    return VariantRow(
        number, variant_text(offer, today, title_id is not None), offer.name, offer.poster, offer.added,
        title_id is not None, title_id, offer.kind, external_id=offer.external_id, original_name=other_name(offer),
        expansion=offer.expansion, when=release_ahead(offer.released, today) or (str(year) if year else ""),
        details=shown_line(offer.details) or "", status=status, year=year,
    )


def with_added(offers: Sequence[Offer], number: int) -> list[Offer]:
    """The offers with `number` marked as added from the item."""
    return [replace(offer, added=True) if index == number else offer for index, offer in enumerate(offers)]
