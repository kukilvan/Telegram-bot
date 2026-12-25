"""Text card of a title: what the owner reads in the bot, and the views of its parts. Pure formatting, no database. The
dates and moments in its lines are written by `moment_words`.

The words of the statuses: `status_word` (the kind's word from `KINDS`) and `FILTER_WORDS` (where kinds stand together,
the rows of statuses of the Список and the Архив), spec 9.2c · 3, 4.1. The season lines in words are in `season_words`.
The web card reads the same views, the title's own source (`SourceRef`), whose page the menu «⋯» of the web card opens
(spec 9.2c · 3, 3.3), and what its status note is made of (`status_since`, `release_note`; the note is `status_notes`)
and the addresses of «Трейлер» and «Обзоры» (`CardVideos`, from `trailers`)."""

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import TYPE_CHECKING

from app.language import Phrase, say
from app.tracker import scores
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind, TitleStatus
from app.tracker.moment_words import format_date
from app.tracker.scores import ScoreView
from app.tracker.season_words import season_lines
from app.tracker.seasons import SeasonRow, SeasonsView

if TYPE_CHECKING:
    from app.tracker.sequel_events import Sequels  # it formats its dates here: a plain import would go round

# The word of a status where kinds stand together: the rows of statuses of the Список and the Архив (spec 9.2c · 3, 4.1)
FILTER_WORDS = {
    TitleStatus.WANT: Phrase("Хочу", "Want"),
    TitleStatus.IN_PROGRESS: Phrase("Смотрю, играю", "Watching, playing"),
    TitleStatus.WAITING: Phrase("Жду новый сезон", "Waiting for a new season"),
    TitleStatus.TO_FINISH: Phrase("Досмотреть", "To finish"),
    TitleStatus.WATCHED: Phrase("Посмотрел", "Watched"),
    TitleStatus.COMPLETED: Phrase("Прошёл", "Completed"),
    TitleStatus.DROPPED: Phrase("Бросил", "Dropped"),
}


def status_word(kind: TitleKind, status: TitleStatus) -> str:
    """The word of the status for the kind: «Хочу посмотреть», «Хочу поиграть», «Жду новый сезон». A pair the kind's
    table lacks (a film in «Смотрю» cannot happen; a hand-edited base) is the filter word, never an error."""
    if status in KINDS[kind].status_words:
        return str(KINDS[kind].status_words[status])
    return str(FILTER_WORDS[status])

STEAM_PRICE_LABEL = Phrase("Цена в Steam", "Price on Steam")
RUSSIAN_LABEL = Phrase("Русский", "Russian")  # «Русский: текст — официально» on both cards
PLAYSTATION_LABEL = Phrase("Открыть в PlayStation Store", "Open in PlayStation Store")
PARENT_LINE_START = Phrase("Дополнение к игре «", "Expansion of “")  # the web card links the name between start and end
PARENT_LINE_END = Phrase("»", "”")


@dataclass(frozen=True)
class MovieLine:
    """A film of an anime franchise, as the card lists it."""

    name: str
    aired_on: date | None
    released: bool
    title_id: int | None = None  # the title of the list this film is (`franchise_films`); None: not in the list
    status: TitleStatus | None = None  # of that title


NO_DATE = Phrase("дата не объявлена", "date not announced")  # «дата не объявлена»: what a row of a follow list says when it has no date


@dataclass(frozen=True)
class FollowLine:
    """One row of a follow list on the web card: a sequel of a watched movie, an expansion of a game or a game of its
    series (spec 7.1 of stage 6.3)."""

    external_id: str  # in the source of the kind: what «Следить» sends
    name: str
    when: str  # the ready date text: «15 декабря 2028», «2027», «дата не объявлена»
    title_id: int | None  # the title when the list has it already


@dataclass(frozen=True)
class SequelsView:
    """The sequels of a watched movie: whether its collection was looked at yet, and the sequels found there."""

    checked: bool
    lines: tuple[FollowLine, ...] = ()


@dataclass(frozen=True)
class FollowUpsView:
    """The expansions and the games of the series of a game for the check (spec 7.1 of stage 6.3): `checked` — the
    check has answered once; `checked_at` — when, on the owner's clock (aware); `collections` — the names of the series."""

    checked: bool
    checked_at: datetime | None = None
    expansions: tuple[FollowLine, ...] = ()
    sequels: tuple[FollowLine, ...] = ()
    collections: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParentGame:
    """The game an expansion belongs to: its name in the list when it is there (`title_id` set), else the one IGDB gave."""

    name: str
    title_id: int | None = None


def sequel_view(sequels: "Sequels", checked: bool, listed: Mapping[str, int]) -> SequelsView:
    """The parts of the collection that are sequels of the movie, by date (the ones with no date last), each with the
    number of its title when it is in the list (`listed`: id in the movie source → title)."""
    found = sorted(
        (part for part in sequels.parts if sequels.is_sequel(part)),
        key=lambda part: (part.date is None, part.date or date.max),
    )
    return SequelsView(
        checked,
        tuple(
            FollowLine(p.id, p.name, format_date(p.date) if p.date else str(NO_DATE), listed.get(p.id)) for p in found
        ),
    )


@dataclass(frozen=True)
class PlatformRow:
    """A platform of «Мои платформы» the game is on, as its card lists it."""

    platform: str  # the value of `Platform`: the address of the mark
    label: str  # «PS5»
    detail: str  # its date: «27 марта 2015 (версия для PS4)», «дата не объявлена», «отменена»
    playing: bool  # the mark «играю здесь»


@dataclass(frozen=True)
class StoreLink:
    """Where the game is sold: the web shows `label`, the bot `store` with the address."""

    label: str  # «Открыть в Steam»
    store: str  # «Steam»
    url: str
    checked: bool = False  # the address of a concept page: the web asks whether the store has the page (KI-37)
    wish: bool = False  # the link to Steam of a game that can be wished: «В желаемое Steam», the web draws a bookmark
    program: str = ""  # the same page in the program on the PC (`steam://`), the web's alone; empty: one link


@dataclass(frozen=True)
class SteamView:
    """The Steam prices of a game as its card reads them (spec 6.1 of part 6.2): ready lines for the web and the bot."""

    caption: str  # «Цены для страны «Израиль»»
    line: str  # the line of the price on the web: «Скидка −30 %: ₪279 → ₪195,30, до 3 ноября»
    bot_line: str  # what follows «Цена в Steam: » in the bot: «₪195,30 (−30 % до 3 ноября)»
    lowest: str = ""  # «Самая низкая с добавления: …»; empty: no such line
    bundles: tuple[str, ...] = ()  # «Hades + Hades II» (2 игры) — ₪250, the first five in the order of Steam
    more_bundles: str = ""  # «и ещё 3»; empty: all are listed
    checked: str = ""  # when the price was looked at: «в 14:05», «вчера в 10:02»; empty: not yet


@dataclass(frozen=True)
class RussianView:
    """Russian in a game as its card reads it (spec 5.3–5.4 of stage 9.1b): the line after «Русский: » for the bot, its
    segments (the chips of the web), the small hints under them on the web and the moment of the latest check, the game's
    page on ZoG when a fan segment is shown (the link
    «Страница перевода» on the web, «🌐 Страница перевода» under the bot card), and the form «Страница на ZoG» of the web
    (spec 5.3 item 4, ticket 9.1b.06): whether it is shown, the address in its field and whether «Не та игра» is."""

    line: str  # «текст — официально; озвучка — народная (ПК)»
    segments: tuple[str, ...]  # «Текст — официально», «Озвучка — народная»
    hints: tuple[str, ...] = ()
    checked: str = ""  # the latest check of a source: «сегодня в 14:57»; empty: none yet
    zog_link: str = ""  # «https://www.zoneofgames.ru/games/baldurs_gate_3/»; empty — no fan segment shown
    form: bool = False  # the game is in «Хочу поиграть» or «Играю» and the core checks ZoG: the owner can paste a page
    zog_value: str = ""  # the field: «https://www.zoneofgames.ru/games/baldurs_gate_3/»; empty — no page is set
    can_reject: bool = False  # a page is set: «Не та игра» is shown


@dataclass(frozen=True)
class SourceRef:
    """The title's own source and its id there: `key` the source key of the kind's poller (`tmdb_movie`, `tmdb_tv`,
    `shikimori`, `igdb`), `url` the page the source gave itself (IGDB; empty for the others, whose page the web builds)."""

    key: str
    external_id: str
    url: str = ""


@dataclass(frozen=True)
class CardVideos:
    """The addresses of the row «Трейлер» · «Обзоры» of the web card, always of YouTube (`trailers`)."""

    trailer: str  # the found video, or the search
    known: bool  # False: the source has not been asked yet, `trailer` is the search until the page asks for it
    reviews: str = ""  # the search of the reviews: a game that is out; empty: no button


@dataclass(frozen=True)
class CardPart:
    """What a card holds that depends on the kind of the title: the poller of the kind gives it, so neither the card
    nor the list asks which kind it is. The names are the ones of `TitleCard`."""

    theatrical_date: date | None = None
    digital_date: date | None = None
    seasons: SeasonsView | None = None
    franchise_movies: tuple[MovieLine, ...] = ()
    tz: tzinfo | None = None
    season_rows: tuple[SeasonRow, ...] = ()
    platforms: tuple[PlatformRow, ...] = ()
    store_links: tuple[StoreLink, ...] = ()
    in_wishlist: bool = False  # the game is in the Steam wishlist and the card has its link to Steam (spec 7 of 6.6)
    bought: bool = False  # the game is in the Steam library and the card has its link to Steam (spec 5 of 6.7)
    platform_note: str = ""
    outside_date: str = ""
    steam: SteamView | None = None
    russian: RussianView | None = None
    parent: ParentGame | None = None
    follow_ups: FollowUpsView | None = None
    source_url: str = ""  # the page the title's own source gave itself (IGDB): goes into `TitleCard.source`
    release_note: str = ""  # the release part of the status note (spec 9.2c · 3, 4.3), by the title's status; empty: none
    released: bool = True  # something of it is out by the owner's today: the web card shows its status buttons

    def fields(self) -> dict[str, object]:
        """What goes into `TitleCard` under the same name (`source_url` goes into its `source`)."""
        names = (field.name for field in dataclasses.fields(self) if field.name != "source_url")
        return {name: getattr(self, name) for name in names}


@dataclass(frozen=True)
class TitleCard:
    id: int
    kind: TitleKind
    name: str
    original_name: str
    year: int | None
    genres: list[str]
    status: TitleStatus
    theatrical_date: date | None = None
    digital_date: date | None = None
    seasons: SeasonsView | None = None  # series and anime
    franchise_movies: tuple[MovieLine, ...] = ()  # anime only
    tz: tzinfo | None = None  # the owner's time zone, where the source gives the hour of an episode (anime)
    poster_path: str | None = None  # as stored: a TMDb file name or a whole address (the web shows it)
    overview: str = ""  # the description the source gave; empty for an anime
    season_rows: tuple[SeasonRow, ...] = ()  # series and anime: a row per season, for the web
    sequels: SequelsView | None = None  # a watched movie whose sequels are looked for; for the web
    score: ScoreView | None = None  # None: the title cannot be scored now (2.3 of the spec of part 5.3), no field
    platforms: tuple[PlatformRow, ...] = ()  # a game: the platforms of «Мои платформы» it is on, in the order of the table
    store_links: tuple[StoreLink, ...] = ()  # a game: Steam, PlayStation Store, the Meta store, where the owner's platforms have them
    in_wishlist: bool = False  # a game in the Steam wishlist with its link to Steam: the web card says so under the links
    bought: bool = False  # a game bought in Steam with its link to Steam: the web card says so there instead
    platform_note: str = ""  # a game without such platforms: why the list of platforms is empty
    outside_date: str = ""  # a game: «в Японии — 12 марта 2027», a date outside the country's regions; empty: none
    steam: SteamView | None = None  # a game in «Хочу» that is told about PC: its Steam prices; the poller decides
    russian: RussianView | None = None  # a game: Russian in it (the line and the hints); the poller decides
    parent: ParentGame | None = None  # an expansion: the game it belongs to
    follow_ups: FollowUpsView | None = None  # a game for the follow-up check: its expansions and sequels; for the web
    source: SourceRef | None = None  # the title's id in its kind's own source; None: none (the web menu has no link then)
    status_since: datetime | None = None  # when the status was last changed (naive UTC, as stored); for the status note
    release_note: str = ""  # the release part of the status note the poller gave (spec 9.2c · 3, 4.3); empty: none
    released: bool = True  # a film in the cinema or at home, a game on any platform, a season of a series; before it the
    # web card has no status button (only «Удалить»)
    videos: CardVideos | None = None  # the row «Трейлер» · «Обзоры» of the web card; `Listing` always gives it


def plural(count: int, one: str, few: str, many: str) -> str:
    """The form of a word that follows the number: `one` after 1 and 21, `few` after 2–4 and 22–24, `many` otherwise
    (5, 11–14)."""
    if count % 10 == 1 and count % 100 != 11:
        return one
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return few
    return many


def titles_word(count: int) -> str:
    """«тайтл» in the form that follows the number: 1 тайтл, 2 тайтла, 5 тайтлов, 11 тайтлов, 21 тайтл."""
    return say(plural(count, "тайтл", "тайтла", "тайтлов"), "title" if count == 1 else "titles")


def games_word(count: int) -> str:
    """«2 игры», «5 игр», «21 игра»: the number of games of a bundle of Steam."""
    return say(f"{count} {plural(count, 'игра', 'игры', 'игр')}", f"{count} game{'' if count == 1 else 's'}")


MOVIES_SHOWN = 5  # a long list shows the latest ones


def movie_line(movie: MovieLine) -> str:
    """«Магическая битва 0. Фильм (2021)»; an unreleased one: «… — анонсирован»."""
    text = movie.name + (f" ({movie.aired_on.year})" if movie.aired_on else "")
    return text if movie.released else say(f"{text} — анонсирован", f"{text} — announced")


def franchise_movies_line(movies: tuple[MovieLine, ...]) -> str:
    if len(movies) <= MOVIES_SHOWN:
        every = ", ".join(movie_line(m) for m in movies)
        return say(f"Фильмы франшизы: {every}", f"Films of the franchise: {every}")
    latest = ", ".join(movie_line(m) for m in movies[-MOVIES_SHOWN:])
    return say(
        f"Фильмы франшизы ({len(movies)}), последние: {latest}",
        f"Films of the franchise ({len(movies)}), the latest: {latest}",
    )


def movie_date_lines(card: TitleCard) -> list[str]:
    """The two dates of a film: «Премьера в кино: 12 марта 2027», «Цифровой релиз: не объявлена»."""
    cinema, digital = format_date(card.theatrical_date), format_date(card.digital_date)
    return [
        say(f"Премьера в кино: {cinema}", f"In cinemas: {cinema}"),
        say(f"Цифровой релиз: {digital}", f"Digital release: {digital}"),
    ]


def platform_lines(card: TitleCard) -> list[str]:
    """The platforms of a game, an unmarked one «(не отмечена)», or the line that says why there are none; then the
    date outside the country's regions, if any; then the price in Steam when the card has its block; then «Русский: …»
    when the card has it; then the stores as text: «Steam: https://…»."""
    unmarked = say(" (не отмечена)", " (not marked)")
    lines = [f"{row.label} — {row.detail}" + ("" if row.playing else unmarked) for row in card.platforms]
    if not lines:
        lines.append(card.platform_note)
    if card.outside_date:
        lines.append(card.outside_date)
    if card.steam is not None:
        lines.append(f"{STEAM_PRICE_LABEL}: {card.steam.bot_line}")
    if card.russian is not None:
        lines.append(f"{RUSSIAN_LABEL}: {card.russian.line}")
    lines.extend(f"{link.store}: {link.url}" for link in card.store_links)
    return lines


def parent_line(parent: ParentGame) -> str:
    """«Дополнение к игре «Ведьмак 3: Дикая охота»»: the line of an expansion under its names (the web builds its own,
    with a link)."""
    return f"{PARENT_LINE_START}{parent.name}{PARENT_LINE_END}"


def format_card(card: TitleCard) -> str:
    kind = KINDS[card.kind]
    names = card.name
    if card.original_name and card.original_name != card.name:
        names = f"{card.name} · {card.original_name}"
    lines = [f"{kind.icon} {kind.label} · {status_word(card.kind, card.status)}", names]
    if card.parent is not None:
        lines.append(parent_line(card.parent))
    if card.year:
        lines.append(say(f"Год: {card.year}", f"Year: {card.year}"))
    if card.genres:
        genres = ", ".join(card.genres)
        lines.append(say(f"Жанры: {genres}", f"Genres: {genres}"))
    if card.score is not None and card.score.shown is not None:
        average = say(" (среднее по сезонам)", " (average of the seasons)") if card.score.by_seasons else ""
        score = scores.label(card.score.shown)
        lines.append(say(f"Оценка: {score}{average}", f"Score: {score}{average}"))
    if card.seasons is not None:
        lines.extend(season_lines(card.seasons, card.tz))
        if card.franchise_movies:
            lines.append(franchise_movies_line(card.franchise_movies))
    elif card.platforms or card.platform_note:  # a game always has one of the two
        lines.extend(platform_lines(card))
    else:
        lines.extend(movie_date_lines(card))
    return "\n".join(lines)
