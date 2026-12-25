"""What the owner reads of the Steam prices of a game: the block of the card, the line of the bot and the mark of the list.

Pure: no database, no network, no clock (spec 6 of part 6.2). The caller says what the snapshot of prices holds, the
records of the price history, the moment now and the owner's time zone. A look counts only when it asks about the game's
Steam number and the store country of now; a discount whose end has come, with no new check yet, is over (spec 6.1).
"""

from collections.abc import Collection
from datetime import date, datetime, timezone, tzinfo
from typing import Any

from app.language import say
from app.tracker.cards import SteamView, games_word
from app.tracker.moment_words import format_date, format_past_moment, local_moment
from app.tracker.platforms import STORE_COUNTRIES
from app.tracker.prices import (
    BUNDLES_ONLY, COMING_SOON, FREE, FREE_PCT, NOT_IN_COUNTRY, NOT_SOLD, UNKNOWN_APP, WHOLE_SET, Money, Price,
    PriceLook, PricedRecord, comparable, edition_note, lowest, percent, until,
)

BUNDLES_SHOWN = 5  # the card lists the first ones; the rest is «и ещё 3»



def _no_page() -> tuple[str, str]:
    """The line of the web and the one of the bot for a game with no page in Steam."""
    web = say(
        "Страницы в Steam пока нет — придёт сообщение, когда появится",
        "No page on Steam yet — a message will come when it appears",
    )
    return web, say("страницы пока нет", "no page yet")


def _not_checked() -> tuple[str, str]:
    """The same for a price nobody has looked at yet."""
    web = say("Цену ещё не проверяли — она появится через минуту-другую", "The price is not checked yet — it will appear in a minute or two")
    return web, say("ещё не проверяли", "not checked yet")


def _no_price(answer: str) -> tuple[str, str]:
    """The answers of Steam with no price to write: the line of the web and the one of the bot (table 6.1)."""
    unknown_web = say(
        "Steam не знает игру с номером из IGDB — ссылка «Открыть в Steam» может не работать",
        "Steam does not know the game with the number from IGDB — the link “Open on Steam” may not work",
    )
    lines = {
        FREE: (say("Бесплатная игра", "Free game"), say("бесплатная игра", "free game")),
        COMING_SOON: (
            say("Ещё не продаётся — скоро выйдет", "Not on sale yet — coming soon"),
            say("ещё не продаётся (скоро выйдет)", "not on sale yet (coming soon)"),
        ),
        BUNDLES_ONLY: (
            say("Отдельно не продаётся — только в бандлах", "Not sold on its own — only in bundles"),
            say("только в бандлах", "only in bundles"),
        ),
        NOT_SOLD: (say("Сейчас в Steam не продаётся", "Not sold on Steam now"), say("не продаётся", "not sold")),
        NOT_IN_COUNTRY: (
            say("В Steam в вашей стране не продаётся", "Not sold on Steam in your country"),
            say("в вашей стране не продаётся", "not sold in your country"),
        ),
        UNKNOWN_APP: (unknown_web, say("номер из IGDB неверный", "the number from IGDB is wrong")),
    }
    return lines.get(answer) or _not_checked()


def current_look(state: Any, steam_id: str, country: str) -> PriceLook | None:
    """The look a snapshot of prices keeps, when it asked about this Steam number in this country; None — nothing was
    looked at yet, or the look is of another number or country (changed since, the next check comes within a minute)."""
    look = PriceLook.from_state(state)
    return look if look is not None and look.is_of(steam_id, country) else None


def shown_price(price: Price, now: datetime) -> Price:
    """The price as it reads now (`now`: naive UTC): a discount whose end has come is over, the price is the one before it."""
    if price.discounted and price.ends_at is not None and price.ends_at <= now:
        return Price(final=price.original or 0, preorder=price.preorder, edition=price.edition)
    return price


def mark(look: PriceLook | None, now: datetime) -> str:
    """The mark of the row of the list: «−30 %» while a discount goes («−100 %» of a giveaway); empty — none."""
    if look is None or look.price is None:
        return ""
    price = shown_price(look.price, now)
    return percent(price.pct) if price.discounted else ""


def _web_line(price: Price, currency: str, ends_on: date | None) -> str:
    final = Money(price.final, currency)
    edition = edition_note(price.edition)
    if not price.discounted:
        head = say("Предзаказ", "Preorder") if price.preorder else say("Цена", "Price")
        return f"{head}: {final}{edition}"
    original = Money(price.original or 0, currency)
    if price.pct == FREE_PCT:
        return say(
            f"Раздают бесплатно{until(ends_on)} (обычно {original}){edition}",
            f"Free to keep{until(ends_on)} (usually {original}){edition}",
        )
    head = say("Предзаказ со скидкой", "Discounted preorder") if price.preorder else say("Скидка", "Discount")
    return f"{head} {percent(price.pct)}: {original} → {final}{until(ends_on, comma=True)}{edition}"


def _bot_line(price: Price, currency: str, ends_on: date | None) -> str:
    final = Money(price.final, currency)
    if not price.discounted:
        return say(f"предзаказ {final}", f"preorder {final}") if price.preorder else str(final)
    if price.pct == FREE_PCT:
        usual = Money(price.original or 0, currency)
        return say(f"бесплатно{until(ends_on)} (обычно {usual})", f"free{until(ends_on)} (usually {usual})")
    inside = ([say("предзаказ", "preorder")] if price.preorder else []) + [f"{percent(price.pct)}{until(ends_on)}"]
    return f"{final} ({', '.join(inside)})"


def _lowest_line(records: Collection[PricedRecord], look: PriceLook, price: Price, tz: tzinfo) -> str:
    """«Самая низкая с добавления» (spec 6.1): lower than the price now — its amount and day; the price now is the
    lowest, in a discount, and the history has a dearer record — «Сейчас — самая низкая…»; else nothing."""
    if look.currency is None:
        return ""
    found = lowest(records, look.appid, look.country, look.currency)
    if found is None:
        return ""
    if found.money.cents < price.final:
        day = format_date(local_moment(found.seen_at, tz).date())
        return say(f"Самая низкая с добавления: {found.money} ({day})", f"Lowest since added: {found.money} ({day})")
    same = comparable(records, look.appid, look.country, look.currency)
    if price.discounted and found.money.cents == price.final and any(r.final > price.final for r in same):
        return say("Сейчас — самая низкая цена с добавления", "The lowest price since added is now")
    return ""


def _bundle_lines(look: PriceLook) -> tuple[tuple[str, ...], str]:
    lines = tuple(
        say(
            f"«{bundle.name}» ({games_word(bundle.games)}) — {look.money(bundle.final)}, {WHOLE_SET}",
            f"“{bundle.name}” ({games_word(bundle.games)}) — {look.money(bundle.final)}, {WHOLE_SET}",
        )
        for bundle in look.bundles[:BUNDLES_SHOWN]
    )
    rest = len(look.bundles) - BUNDLES_SHOWN
    return lines, say(f"и ещё {rest}", f"and {rest} more") if rest > 0 else ""


def steam_view(
    country: str,
    steam_id: str | None,
    look: PriceLook | None,
    observed_at: datetime | None,
    records: Collection[PricedRecord],
    now: datetime,
    tz: tzinfo,
) -> SteamView:
    """The block of Steam of a game for the card. `steam_id` None: the game has no page yet; `look` None: no price was
    looked at yet (`current_look`); `observed_at` (naive UTC) is when it was. `records`: the price history of the game."""
    label = STORE_COUNTRIES[country].label
    caption = say(f"Цены для страны «{label}»", f"Prices for {label}")
    if steam_id is None:
        return SteamView(caption, *_no_page())
    if look is None:
        return SteamView(caption, *_not_checked())
    checked = ""
    if observed_at is not None:
        owner_now = now.replace(tzinfo=timezone.utc).astimezone(tz)
        checked = format_past_moment(observed_at.replace(tzinfo=timezone.utc), owner_now)
    bundles, more = _bundle_lines(look)
    price = look.price
    if price is None:
        web, bot = _no_price(look.answer)
        return SteamView(caption, web, bot, "", bundles, more, checked)
    price = shown_price(price, now)
    ends_on = local_moment(price.ends_at, tz).date() if price.ends_at is not None else None
    currency = look.currency or ""
    return SteamView(
        caption, _web_line(price, currency, ends_on), _bot_line(price, currency, ends_on),
        _lowest_line(records, look, price, tz), bundles, more, checked,
    )
