"""The events of Steam (pure): a discount and a bundle from two price looks, the page in Steam, texts, keys, folding.

A discount and a bundle are found by comparing two price looks of a game, the page in Steam by the IGDB check; the
samples of «Тестовое событие» are here too (spec 5 of part 6.2).

Pure: no database, no network, no clock. The caller says when the check is (`now`), the owner's time zone, the lowest
price before this check and the moment of the previous look; the reference point (`game_prices.is_baseline`) is the
caller's too: then there is nothing to compare. A discount is told when it starts, when the next sale starts (the end
of the previous one has come) or when it gets deeper; an extension, a smaller percent, the end of a discount or a
change of the price without one are silent. The game's price is the cheapest option with one game (`prices.Price`), so
a discount on a bundle or on an edition dearer than the game is not one. Several discounts that go out at once in
messages of their own become one message («🎮 Скидки в Steam:», `folded_messages`); a summary and «Недавно» keep a
line each. The texts and the `line` of a discount are in both languages (`event_words`).
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, tzinfo
from typing import Any

from app.language import Phrase, say
from app.tracker.cards import games_word
from app.tracker.moment_words import local_moment
from app.tracker.dedup import moved_key
from app.tracker.event_words import DetectedEvent, both, found_in_both
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.tracker.prices import FREE_PCT, WHOLE_SET, Bundle, Lowest, Money, Price, PriceLook, edition_note, percent, until

_ICON = KINDS[TitleKind.GAME].icon

DISCOUNT = "game_discount"
BUNDLE = "game_bundle"
STEAM_PAGE = "game_steam_page"
TYPES = (DISCOUNT, BUNDLE, STEAM_PAGE)  # the one list of the types of the events of Steam

LOWEST_LINE = Phrase("Самая низкая цена с тех пор, как игра в списке", "The lowest price since the game was added")
FOLDED_HEADER = Phrase(f"{_ICON} Скидки в Steam:", f"{_ICON} Discounts on Steam:")


# --- texts ----------------------------------------------------------------------------------------------------------


def discount_text(name: str, price: Price, currency: str, ends_on: date | None, lowest: bool) -> str:
    """«🎮 Resident Evil Requiem: скидка −30 % в Steam — ₪279 → ₪195,30, до 3 ноября» (spec 5.2); 100 % — «в Steam
    раздают бесплатно до 3 ноября (обычно ₪279)»; a preorder says so after the percent, an edition ends the line in
    brackets, the lowest price is the second line. `ends_on` is the last day on the owner's clock, None — unknown."""
    original = Money(price.original or 0, currency)
    if price.pct == FREE_PCT:
        head = say(
            f"{_ICON} {name}: в Steam раздают бесплатно{until(ends_on)} (обычно {original})",
            f"{_ICON} {name}: free to keep on Steam{until(ends_on)} (usually {original})",
        )
    else:
        preorder = say(" на предзаказ", " the preorder") if price.preorder else ""
        head = say(
            f"{_ICON} {name}: скидка {percent(price.pct)}{preorder} в Steam — ",
            f"{_ICON} {name}: {price.pct}% off{preorder} on Steam — ",
        )
        head += f"{original} → {Money(price.final, currency)}{until(ends_on, comma=True)}"
    head += edition_note(price.edition)
    return f"{head}\n{LOWEST_LINE}" if lowest else head


def discount_line(name: str, price: Price, currency: str, ends_on: date | None, lowest: bool) -> str:
    """The line of a discount in the folded message (spec 5.4): «Hades II — −20 %, ₪110,95 → ₪88,76, до 5 ноября,
    самая низкая с добавления»; «Elden Ring — раздают бесплатно до 5 ноября»."""
    if price.pct == FREE_PCT:
        line = f"{name} — {say('раздают бесплатно', 'free to keep')}{until(ends_on)}"
    else:
        preorder = say(" на предзаказ", " the preorder") if price.preorder else ""
        amounts = f"{Money(price.original or 0, currency)} → {Money(price.final, currency)}{until(ends_on, comma=True)}"
        line = say(f"{name} — {percent(price.pct)}{preorder}, {amounts}", f"{name} — {price.pct}% off{preorder}, {amounts}")
    line += edition_note(price.edition)
    return line + say(", самая низкая с добавления", ", the lowest since added") if lowest else line


def bundle_text(name: str, bundle: Bundle, currency: str) -> str:
    """«🎮 Hades II продаётся в бандле «Hades + Hades II» (2 игры) — ₪250, цена набора целиком» (KI-43: the price of the
    whole set, whatever the owner already has)."""
    money = Money(bundle.final, currency)
    return say(
        f"{_ICON} {name} продаётся в бандле «{bundle.name}» ({games_word(bundle.games)}) — {money}, {WHOLE_SET}",
        f"{_ICON} {name}: in the bundle “{bundle.name}” on Steam ({bundle.games} games) — "
        f"{money} for the whole set",
    )


def steam_page_text(name: str) -> str:
    return say(f"{_ICON} {name}: появилась страница в Steam", f"{_ICON} {name}: now has a page on Steam")


def discount_payload(
    name: str, steam_id: str, price: Price, currency: str, ends_on: date | None, lowest: bool
) -> dict[str, Any]:
    """The payload of a discount with its text and its line of the folded message (spec 5.3), without `expires_at`."""
    return {
        "text": discount_text(name, price, currency, ends_on, lowest), "name": name, "steam_id": steam_id,
        "pct": price.pct, "final": price.final, "original": price.original, "currency": currency,
        "ends_at": price.ends_at.isoformat() if price.ends_at is not None else None, "lowest": lowest,
        "edition": price.edition, "preorder": price.preorder, "line": discount_line(name, price, currency, ends_on, lowest),
    }


def bundle_payload(name: str, steam_id: str, bundle: Bundle, currency: str) -> dict[str, Any]:
    return {
        "text": bundle_text(name, bundle, currency), "name": name, "steam_id": steam_id, "bundle": bundle.name,
        "games": bundle.games, "final": bundle.final, "currency": currency,
    }


# --- detection ------------------------------------------------------------------------------------------------------


def _new_discount(old: PriceLook, new: Price, now: datetime) -> bool:
    before = old.price
    if before is None or not before.discounted:
        return True  # it started (or the game came out with a discount)
    if before.ends_at is not None and before.ends_at <= now:
        return True  # the previous sale is over: this is the next one
    return new.pct > before.pct  # deeper in the same sale; the same or smaller, or another end, is silent


@found_in_both
def detect_events(
    title_id: int,
    name: str,
    old: PriceLook,
    new: PriceLook,
    now: datetime,
    tz: tzinfo | None,
    lowest: Lowest | None,
    previous_look: datetime,
) -> list[DetectedEvent]:
    """The events between the previous look (taken at `previous_look`) and the new one (taken `now`) of a game that is
    not at its reference point. `lowest` is «самая низкая» by the history before this check; the discount is the
    lowest when it costs no more than it (and there is a record of the same currency)."""
    events: list[DetectedEvent] = []
    price = new.price
    if price is not None and price.discounted and new.currency is not None and _new_discount(old, price, now):
        ends_on = local_moment(price.ends_at, tz).date() if price.ends_at is not None else None
        is_lowest = lowest is not None and lowest.money.currency == new.currency and price.final <= lowest.money.cents
        key = f"game:{title_id}:discount:{price.pct}"
        key = f"{key}:{price.ends_at.isoformat()}" if price.ends_at is not None else moved_key(f"{key}:none", previous_look)
        payload = discount_payload(name, new.appid, price, new.currency, ends_on, is_lowest)
        # the message is old once the discount is over (spec 5.6)
        data = {**payload, "expires_at": payload["ends_at"]}
        events.append(DetectedEvent(DISCOUNT, key, data.pop("text"), data))
    known = {bundle.id for bundle in old.bundles}
    for bundle in new.bundles:
        if bundle.id in known or new.currency is None:
            continue
        data = bundle_payload(name, new.appid, bundle, new.currency)
        events.append(DetectedEvent(BUNDLE, f"game:{title_id}:bundle:{bundle.id}", data.pop("text"), data))
    return events


def steam_page_event(title_id: int, name: str, steam_id: str) -> DetectedEvent:
    """«Появилась страница в Steam»: IGDB gave the Steam number of a game whose prices are checked now (spec 5.1); the
    caller decides that the previous IGDB look had none. Once a game."""
    [event] = both(lambda: [DetectedEvent(
        STEAM_PAGE, f"game:{title_id}:steam_page", steam_page_text(name), {"name": name, "steam_id": steam_id}
    )])
    return event


# --- folding --------------------------------------------------------------------------------------------------------


def foldable(event_type: str, data: Mapping[str, Any]) -> bool:
    """A discount that folds with the others of its sending (it has its line); a sample of the old format does not."""
    return event_type == DISCOUNT and "line" in data and "steam_id" in data


def folded_messages(members: Sequence[Mapping[str, Any]], limit: int) -> list[tuple[str, list[int]]]:
    """The folded message of the discounts (their payloads, in queue order) and the members each part holds: a text
    longer than `limit` is split by lines, each part with the header; a sample keeps the words it starts with."""
    header = f"{members[0].get('prefix', '')}{FOLDED_HEADER}"
    parts: list[tuple[str, list[int]]] = []
    lines: list[str] = []
    held: list[int] = []
    size = len(header)
    for number, data in enumerate(members):
        line = data["line"]
        if held and size + len(line) + 1 > limit:
            parts.append(("\n".join([header, *lines]), held))
            lines, held, size = [], [], len(header)
        lines.append(line)
        held.append(number)
        size += len(line) + 1
    parts.append(("\n".join([header, *lines]), held))
    return parts


# --- «Тестовое событие» (spec 5.7) ----------------------------------------------------------------------------------

_SAMPLE_GAME = ("Resident Evil Requiem", "3764200")  # the buttons of the samples open the page of a real game
_SAMPLE_CURRENCY = "₪{}"
_SAMPLE_END = date(2026, 11, 3)


def _sample_discount(name: str, steam_id: str, price: Price, lowest: bool) -> tuple[str, dict[str, Any]]:
    """A discount as a real event would have it, without `expires_at`: a sample never gets old."""
    return DISCOUNT, discount_payload(name, steam_id, price, _SAMPLE_CURRENCY, _SAMPLE_END, lowest)


def _sample_bundle() -> tuple[str, dict[str, Any]]:
    bundle = Bundle("bundle:1", "Resident Evil Requiem + Village", 2, 25000)
    return BUNDLE, bundle_payload(*_SAMPLE_GAME, bundle, _SAMPLE_CURRENCY)


def _sample_page() -> tuple[str, dict[str, Any]]:
    name, steam_id = _SAMPLE_GAME
    return STEAM_PAGE, {"text": steam_page_text(name), "name": name, "steam_id": steam_id}


def _sample_many() -> list[tuple[str, dict[str, Any]]]:
    return [
        _sample_discount(*_SAMPLE_GAME, Price(19530, 27900, 30), False),
        _sample_discount("Hades II", "1145350", Price(8876, 11095, 20), True),
        _sample_discount("Elden Ring", "1245620", Price(0, 19900, 100), False),
    ]


# (id, menu label, the events of the sample: type and payload each) — the samples are events of Steam, not «test», so
# that their buttons open Steam as the real ones do
TEST_SAMPLES: list[tuple[str, Phrase, Any]] = [
    (
        "steam-discount",
        Phrase("Игра: скидка в Steam", "Game: discount on Steam"),
        lambda: [_sample_discount(*_SAMPLE_GAME, Price(19530, 27900, 30), True)],
    ),
    (
        "steam-free",
        Phrase("Игра: раздают бесплатно в Steam", "Game: free to keep on Steam"),
        lambda: [_sample_discount(*_SAMPLE_GAME, Price(0, 27900, 100), False)],
    ),
    ("steam-bundle", Phrase("Игра: бандл в Steam", "Game: bundle on Steam"), lambda: [_sample_bundle()]),
    ("steam-page", Phrase("Игра: страница в Steam", "Game: page on Steam"), lambda: [_sample_page()]),
    ("steam-many", Phrase("Игра: скидки на несколько игр", "Game: discounts on several games"), _sample_many),
]


def steam_ids(members: Iterable[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """(name, Steam number) of the games of folded discounts, in the order of their lines, each game once."""
    seen: dict[str, str] = {}
    for data in members:
        seen.setdefault(data["steam_id"], data["name"])
    return [(name, steam_id) for steam_id, name in seen.items()]
