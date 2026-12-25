"""What the owner reads of a game: the lines of its platforms on the card, its status note's release part, the date outside the country, the store links, the feed pieces.

Pure: no database, no network. The dates are the ones of `games` for the country of the stores, which comes as a
parameter with «Мои платформы» and the marks «играю здесь» (rule 2 of `docs/coding-standards.md`); everything that
depends on a platform or a country is read from the tables of `platforms` (rule 6). Whether a game is bought in Steam
(`bought`), can be put in the Steam wishlist or is in it (`can_wish`, `in_wishlist`) is here too: the card, the filter
of the Список and the price check ask the same.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from typing import NamedTuple
from urllib.parse import quote

from app.language import Phrase, say
from app.tracker.cards import PLAYSTATION_LABEL, PlatformRow, StoreLink
from app.tracker import status_notes
from app.tracker.feed_rows import FeedTitle, Piece
from app.tracker.game_events import older_tells, platforms_text
from app.tracker.models import TitleStatus
from app.tracker.games import (
    FULL, GameState, PlatformDates, come_by, has_platform, igdb_numbers, platform_dates, released_by,
)
from app.tracker.release_dates import NOT_ANNOUNCED_LABEL, ReleaseDate
from app.tracker.platforms import (
    NO_REGION, PLATFORMS, REGION_WORDS, STORE_COUNTRIES, Platform, meta_store_url, steam_program_url,
    steam_url,
)

CANCELLED_LABEL = Phrase("отменена", "canceled")
NO_PLATFORMS = Phrase("Платформы пока не объявлены", "Platforms not announced yet")
NONE_OF_MINE = Phrase(
    "Игры нет на ваших платформах — выбрать платформы можно в Настройках",
    "The game is not on your platforms — you can choose platforms in Settings",
)

PLAYSTATION_URL = "https://store.playstation.com/{locale}/{path}"


# --- the card -------------------------------------------------------------------------------------------------------


def _date_text(dates: PlatformDates, today: date) -> str:
    """«27 марта 2015 (версия для PS4)», «дата не объявлена, ранний доступ с 6 мая 2024», «отменена»."""
    if dates.cancelled:
        return str(CANCELLED_LABEL)
    line = dates.full.label if dates.full is not None else str(NOT_ANNOUNCED_LABEL)
    early = dates.early
    if early is not None and early.date.announced and not released_by(dates.full.date if dates.full else None, today):
        line += say(f", ранний доступ с {early.label}", f", early access from {early.label}")
    return line


def platform_rows(
    game: GameState, mine: Collection[Platform], playing: Mapping[str, bool], country: str, today: date
) -> tuple[PlatformRow, ...]:
    """The platforms of «Мои платформы» the game is on, in the order of the table, with the mark «играю здесь». A
    platform without a stored row yet (IGDB added it after the last check) counts as marked, as the events count it."""
    rows = []
    for platform in Platform:
        dates = platform_dates(game, platform, country) if platform in mine else None
        if dates is not None:
            label, detail = str(PLATFORMS[platform].label), _date_text(dates, today)
            rows.append(PlatformRow(platform.value, label, detail, playing.get(platform.value, True)))
    return tuple(rows)


def release_note(game: GameState, rows: tuple[PlatformRow, ...], country: str, today: date, status: TitleStatus) -> str:
    """The release part of the status note (spec 9.2c · 3, 4.3), over the rows of the card. «Играю»: «играю на ПК и PS5»,
    the platforms marked «играю здесь» (none: empty). «Хочу поиграть», over every marked row, else over all of them, each
    platform once, platforms of one date together: what has come («Вышла на ПК и PS5 25 февраля 2022, на Switch 2 — 28
    августа 2026»), then what is ahead, exact or approximate («выйдет на Switch 2 в 2027»), then the ones without a date
    («на Switch дата не объявлена»), joined with « · »; nothing dated: «Дата выхода не объявлена»; no rows: «Нет на ваших
    платформах». An approximate date whose period is over has come («Вышла на ПК в 1997»). A cancelled platform is left
    out. Any other status: empty."""
    if status == TitleStatus.IN_PROGRESS:
        playing = [row.label for row in rows if row.playing]
        if not playing:
            return ""
        labels = status_notes.platforms_words(playing)
        return say(f"играю на {labels}", f"playing on {labels}")
    if status != TitleStatus.WANT:
        return ""
    if not rows:
        return str(status_notes.NONE_OF_MINE)
    out: list[tuple[PlatformRow, ReleaseDate]] = []
    ahead: list[tuple[PlatformRow, ReleaseDate]] = []
    unknown: list[str] = []
    for row in [row for row in rows if row.playing] or list(rows):
        dates = platform_dates(game, Platform(row.platform), country)
        if dates is None or dates.cancelled:
            continue
        day = dates.full.date if dates.full is not None else None
        if day is None or not day.announced:
            unknown.append(row.label)
        else:
            (out if come_by(day, today) else ahead).append((row, day))
    parts = []
    if out:
        parts.append(say(f"Вышла {_by_date(out)}", f"Out {_by_date(out)}"))
    if ahead:
        word = say("выйдет", "coming") if parts else say("Выйдет", "Coming")
        parts.append(f"{word} {_by_date(ahead)}")
    if unknown and parts:
        labels = status_notes.platforms_words(unknown)
        parts.append(say(f"на {labels} дата не объявлена", f"date not announced on {labels}"))
    return status_notes.JOIN.join(parts) if parts else str(status_notes.NO_DATE)


def _by_date(dated: list[tuple[PlatformRow, ReleaseDate]]) -> str:
    """«на ПК и PS5 25 февраля 2022, на Switch 2 — 28 августа 2026»: the platforms of one date together (in the order of
    the rows), the exact dates from the earliest, then the approximate ones."""
    days = sorted({day for _, day in dated}, key=lambda day: (not day.exact, day.start, day.end))
    groups = []
    for day in days:
        labels = status_notes.platforms_words([row.label for row, other in dated if other == day])
        joint = " " if not groups else " — "
        groups.append(say(f"на {labels}{joint}{day.phrase}", f"on {labels}{joint}{day.phrase}"))
    return ", ".join(groups)


def _come(game: GameState, country: str, today: date) -> list[date]:
    """The days of the full releases and early accesses that have come by `today` (`games.come_by`; an approximate one
    stands on the last day of its period), on the platforms of the tracker that are not cancelled."""
    days = []
    for platform in Platform:
        dates = platform_dates(game, platform, country)
        if dates is None or dates.cancelled:
            continue
        for dated in (dates.full, dates.early):
            if dated is not None and come_by(dated.date, today):
                days.append(dated.date.end)
    return days


def is_out(game: GameState, country: str, today: date, year: int | None = None) -> bool:
    """Whether the game can be played yet: a full release or an early access that has come by `today`, on any platform of
    the tracker that is not cancelled. A game with no date at all for the country (an old one IGDB dates only elsewhere)
    is out by `year`, the year of the title, when it is before this one, as an old film is (`movie_events.is_out`).
    Before it the card has no «Начал играть» and no «Прошёл»; the row «Выход» of the Список asks the same (spec 9.2c · 4,
    4.1; review 9.2c, F1)."""
    if _come(game, country, today):
        return True
    return year is not None and year < today.year and not _dated_or_cancelled(game, country)


def _dated_or_cancelled(game: GameState, country: str) -> bool:
    """Whether a platform of the tracker says anything of the release: a date, exact or approximate, or «cancelled»."""
    found = [dates for platform in Platform if (dates := platform_dates(game, platform, country)) is not None]
    return any(
        dates.cancelled or any(d is not None and d.date.announced for d in (dates.full, dates.early)) for dates in found
    )


def last_day(game: GameState, country: str, today: date) -> date | None:
    """The day of the game's last release by `today` (`is_out`'s days, the latest); None — nothing has come."""
    return max(_come(game, country, today), default=None)


def outside_date(game: GameState, mine: Collection[Platform], country: str) -> str:
    """«в Японии — 12 марта 2027»: the earliest announced full release in a region outside the country's (KI-35), which
    is no release for the owner but worth a line. Over the platforms of «Мои платформы» the game is on and that are not
    cancelled (a record of the platform's own IGDB number or of its older one); a platform counts only when that date
    ends earlier than its own date for the country, or it has none. Empty: no such line."""
    regions = STORE_COUNTRIES[country].regions
    found: list[tuple[ReleaseDate, int]] = []
    for platform in Platform:
        dates = platform_dates(game, platform, country) if platform in mine else None
        if dates is None or dates.cancelled:
            continue
        numbers = igdb_numbers(platform)
        outside = [
            release for release in game.releases
            if release.platform in numbers and release.type == FULL and release.region not in regions
            and release.date.announced
        ]
        if not outside:
            continue
        earliest = min(outside, key=lambda release: release.date.start)
        own = dates.full.date if dates.full is not None else None
        if own is None or not own.announced or earliest.date.end < own.end:
            found.append((earliest.date, earliest.region))
    if not found:
        return ""
    day, region = min(found, key=lambda item: item[0].start)
    return f"{REGION_WORDS[region if region in REGION_WORDS else NO_REGION]} — {day.label}"


def platform_note(game: GameState, rows: Collection[PlatformRow]) -> str:
    """Why the card lists no platform: the game is on none of the tracker, or on none of the owner's. Empty: it lists some."""
    if rows:
        return ""
    if not any(has_platform(game, platform) for platform in Platform):
        return str(NO_PLATFORMS)
    return str(NONE_OF_MINE)


@dataclass(frozen=True)
class PlayStationLink:
    """Where a game is in PlayStation Store for the country of the stores: the page of its concept (None — the game
    has no number there) and the search by its original name, the address the store sends from a concept it lacks to."""

    locale: str
    concept: str | None
    search_url: str

    @property
    def concept_url(self) -> str | None:
        return PLAYSTATION_URL.format(locale=self.locale, path=f"concept/{self.concept}") if self.concept else None

    @property
    def url(self) -> str:
        """The page of the concept, else the search."""
        return self.concept_url or self.search_url


def playstation_link(
    game: GameState, mine: Collection[Platform], country: str, original_name: str
) -> PlayStationLink | None:
    """The link of the game in PlayStation Store: when PS5 is one of the owner's, the game is on PS5 or PS4 and the
    country has the store. None: no link."""
    locale = STORE_COUNTRIES[country].playstation_locale
    if not locale or Platform.PS5 not in mine or not has_platform(game, Platform.PS5):
        return None
    search = PLAYSTATION_URL.format(locale=locale, path=f"search/{quote(original_name, safe='')}")
    return PlayStationLink(locale, game.ps_concept or None, search)


# --- the Steam wishlist ---------------------------------------------------------------------------------------------


class WishMarks(NamedTuple):
    """The games of the Steam wishlist as last read, by both numbers (spec 4.4 of stage 6.6): a game is in it when a
    game there has its Steam number or its IGDB number."""

    steam: frozenset[str]
    igdb: frozenset[str]


def has_steam_link(game: GameState, mine: Collection[Platform]) -> bool:
    """Whether the card links to the game in Steam: IGDB gave its Steam number and ПК is one of the owner's."""
    return bool(game.steam_id) and Platform.PC in mine


def in_wishlist(game: GameState, igdb_id: str | None, mine: Collection[Platform], marks: WishMarks | None) -> bool:
    """Whether the card says «В вишлисте Steam»: there are marks, the link to Steam is shown and the game is among them,
    in any status (spec 7)."""
    return marks is not None and has_steam_link(game, mine) and (game.steam_id in marks.steam or igdb_id in marks.igdb)


def bought(game: GameState, library: Collection[str]) -> bool:
    """The one rule of «a game is bought in Steam» (spec 5 of stage 6.7): its Steam number is in the library as last
    read, in any status of the game; no number or no library — not bought."""
    return bool(game.steam_id) and game.steam_id in library


def can_wish(
    game: GameState, igdb_id: str | None, mine: Collection[Platform], status: TitleStatus, marks: WishMarks | None,
    library: Collection[str],
) -> bool:
    """The one rule of «a game can be wished» (spec 7 of stage 6.6), asked by the card and by the filter of the Список:
    there are marks (a wishlist was read for the profile), the game is in «Хочу поиграть», the card links to it in Steam,
    it is not bought and it is not in the wishlist."""
    return (
        marks is not None and status == TitleStatus.WANT and has_steam_link(game, mine)
        and not bought(game, library) and not in_wishlist(game, igdb_id, mine, marks)
    )


def store_links(
    game: GameState, mine: Collection[Platform], country: str, original_name: str, wish: bool = False
) -> tuple[StoreLink, ...]:
    """Steam, when the game has its number and ПК is one of the owner's; PlayStation Store (`playstation_link`): the
    page of the concept, else a search by the original name. The link of a concept is `checked` for the web: the
    card asks whether the store has the page (KI-37). The Meta store (`meta_store_url`: the page, else a search), when Meta Quest
    is one of the owner's and the game is on it. `wish` (`can_wish`): the link to Steam reads «В желаемое Steam», the
    address is the same. The web gets the program link of Steam beside it (`program`), the bot does not."""
    links = []
    if has_steam_link(game, mine):
        label = say("В желаемое Steam", "Add to Steam wishlist") if wish else say("Открыть в Steam", "Open on Steam")
        program = steam_program_url(game.steam_id)
        links.append(StoreLink(label, "Steam", steam_url(game.steam_id), wish=wish, program=program))
    if (found := playstation_link(game, mine, country, original_name)) is not None:
        links.append(StoreLink(str(PLAYSTATION_LABEL), "PS Store", found.url, checked=found.concept is not None))
    if Platform.META_QUEST in mine and has_platform(game, Platform.META_QUEST):
        url = meta_store_url(game.meta_store_id, original_name)
        links.append(StoreLink(say("Открыть в магазине Meta", "Open in Meta store"), say("Магазин Meta", "Meta store"), url))
    return tuple(links)


# --- the feed -------------------------------------------------------------------------------------------------------


def feed_pieces(
    title: FeedTitle, game: GameState, told: Collection[Platform], country: str, today: date
) -> list[Piece]:
    """What comes out of a game from today on, on the platforms the owner is told about (`game_events.reported`) and
    that are not cancelled: the full release on an exact day, the early access on an exact day while the full release
    is not out, the full release on an approximate date (only for «Позже»). Platforms of one day (or one approximate
    date) and one type are one piece: «Выход на ПК и PS5»; a date of the older platform: «Выход на PS4 (идёт на PS5)»."""
    grouped: dict[tuple[int, date, ReleaseDate | None], list[tuple[Platform, str]]] = {}
    for platform in Platform:
        dates = platform_dates(game, platform, country) if platform in told else None
        if dates is None or dates.cancelled:
            continue
        found = []
        full = dates.full
        if full is not None and full.date.announced and full.date.end >= today:
            found.append((0, full, full.date.end, None if full.date.exact else full.date))
        early = dates.early
        if early is not None and early.date.exact and early.date.start >= today:
            # a full release on that day or before it leaves the early access nothing to open
            full_day = full.date.start if full is not None and full.date.exact else None
            if full_day is None or full_day > early.date.start:
                found.append((1, early, early.date.start, None))
        for order, dated, day, rough in found:
            if dated.via and older_tells(platform, told):
                continue  # the older platform is in the piece itself
            grouped.setdefault((order, day, rough), []).append((platform, dated.via or ""))

    def words(early_access: bool, where: str) -> str:
        if early_access:
            return say(f"Ранний доступ на {where}", f"Early access on {where}")
        return say(f"Выход на {where}", f"Release on {where}")

    return [
        Piece(title, day, None, (order,), words(bool(order), platforms_text(entries)), rough)
        for (order, day, rough), entries in grouped.items()
    ]
