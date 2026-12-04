"""An offer as the item keeps it and its lines in the list of variants (pure).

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

from app.tracker.candidates import name_key
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.tracker.release_dates import NOT_ANNOUNCED_LABEL, ReleaseDate

IN_POST = "Нашёл в посте:"  # the heading of the list of a post
OF_NAME = "Нашёл:"  # ... of a name message
CORRECTED = "Возможно, вы имели в виду:"  # ... when every variant comes from a corrected typo
IN_LIST_WORDS = "уже в списке"  # the title is in the list, not added from this item
ADDED_WORDS = "✅ добавлено"  # added from this item
NO_DATE = NOT_ANNOUNCED_LABEL
EXPANSION_WORD = "дополнение"  # the word of an expansion or an update, as the List says it (`pollers.game.EXPANSION_TAG`)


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
        return NO_DATE
    if released.exact and released.start > today:
        return f"выйдет {released.phrase}"
    if not released.exact and released.end >= today:
        return f"выйдет {released.phrase}"
    return str(released.year)


def list_heading(offers: Sequence[Offer], name_message: bool) -> str:
    """The heading of the list (6.2): «Возможно, вы имели в виду:» when every variant comes from a corrected typo,
    «Нашёл:» for a name message, «Нашёл в посте:» otherwise."""
    if offers and all(offer.corrected for offer in offers):
        return CORRECTED
    return OF_NAME if name_message else IN_POST


def variant_lines(offer: Offer, today: date) -> tuple[str, str]:
    """The two lines of a variant without its number and without a word about the list, as the tab shows them (7.1):
    the icon and the name, « (original name)» when its key differs; then «дополнение», the date, the platforms of a
    game — the parts that exist."""
    first = f"{KINDS[offer.kind].icon} {offer.name}"
    if offer.original_name and name_key(offer.original_name) != name_key(offer.name):
        first += f" ({offer.original_name})"
    parts = (EXPANSION_WORD if offer.expansion else None, released_line(offer.released, today), offer.details)
    return first, " · ".join(part for part in parts if part)


def variant_text(offer: Offer, today: date, in_list: bool) -> str:
    """The two lines of a variant as the bot's list shows them (6.2): `variant_lines`, the second one ending in «уже в
    списке» (in the list, not added from this item) or «✅ добавлено» (added from this item)."""
    first, second = variant_lines(offer, today)
    mark = ADDED_WORDS if offer.added else IN_LIST_WORDS if in_list else None
    return f"{first}\n{second}" + (f" · {mark}" if mark else "")


def with_added(offers: Sequence[Offer], number: int) -> list[Offer]:
    """The offers with `number` marked as added from the item."""
    return [replace(offer, added=True) if index == number else offer for index, offer in enumerate(offers)]
