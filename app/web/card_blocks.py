"""The blocks of the web card that depend on the kind: the films of a franchise, the platforms, the line of an expansion, the follow lists, the source link.

The source link is the first row of the menu «⋯»: «Открыть в TMDb», «Открыть в Shikimori» (in English
“Open on MyAnimeList”) or «Открыть в IGDB», by the key of the title's own source (`SourceRef`), from two tables (spec 9.2c · 3, 3.3); the look of a suggestion («Просмотр») builds
its link under the description with the same function. The follow lists are the sequels of a watched film and the expansions and the games of the series of a game — one row type
and one block type for all three; a name leads to the card of the title or to its look (spec 9.2e · 1, 7.1). A row of
«Фильмы франшизы» leads to the card of the film or, when it is not in the list, to the Поиск with its name (7.2). The rest of
the card, its routes and its parts every kind has, is in `card`.

The blocks are made of what the core gives (`TitleCard`) and carry the words of the page; the template compares no kind
and no status. «Следить» of a row goes to `card_follow` with the kind, the id of the row and the key of its block, so an
error can be shown in the block the press came from (spec 7.2 of stage 6.3).
"""

from datetime import datetime
from typing import NamedTuple
from urllib.parse import quote

from fastapi import Request

from app import language
from app.language import Language, Phrase, and_list, say
from app.tracker.cards import (
    PARENT_LINE_END, PARENT_LINE_START, FollowLine, FollowUpsView, SequelsView, SourceRef, TitleCard, status_word,
)
from app.tracker.moment_words import format_past_moment
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.web import search

ANNOUNCED = Phrase("анонсирован", "announced")  # under a film of the franchise that is not out
PLATFORMS_HINT = Phrase("Галочка — играю здесь", "A check mark: I play here")
IN_WISHLIST = Phrase("В вишлисте Steam", "On the Steam wishlist")  # under the links to the stores of a game of the wishlist
BOUGHT = Phrase("Куплено в Steam", "Owned on Steam")  # there instead, for a game of the library
WISH_ICON = "bookmark"  # in the button «В желаемое Steam»
OUTSIDE_SEPARATOR = " — "  # in `outside_date` of a card: «в Японии — 12 марта 2027»
OUTSIDE_HINT = Phrase(
    "Дата только {region} — не выход для вашей страны: сообщения «вышла» по ней не будет.",
    "A date only {region} is not a release for your country: no “out” message will come for it.",
)
ZOG_PLACEHOLDER = "https://www.zoneofgames.ru/games/…/"  # in the empty field of «Страница на ZoG» (a template has no address)
SETTINGS_WORD = Phrase("Настройках", "Settings")  # in the line of a game on none of the owner's platforms: a link there

NO_SEQUELS = Phrase("Продолжений пока нет. Проверяю раз в неделю", "No sequels yet. I check once a week")
NOT_CHECKED = Phrase("Ещё не проверял — проверю в ближайшие минуты", "Not checked yet — I will check within a few minutes")
CHECKED_WEEKLY = Phrase("Проверяю раз в неделю", "I check once a week")  # the hint of «Дополнения»; its moment stands at the right
NO_EXPANSIONS = Phrase("Дополнений пока нет. Проверяю раз в неделю", "No expansions yet. I check once a week")
SEQUELS_KEY = "sequels"  # the keys of the blocks: the ids of their headings and the `block` a press sends
EXPANSIONS_KEY = "expansions"
FOLLOW_UPS_KEY = "follow-ups"  # the one block of a game that was not checked yet


def address(request: Request, name: str, **path: int | str) -> str:
    return str(request.app.url_path_for(name, **path))


# --- the page of the title at its source ----------------------------------------------------------------------------


class SourceLink(NamedTuple):
    label: str  # «Открыть в TMDb»
    url: str


SHIKIMORI_SITE = "{site}"  # in an address of the table: the site of SHIKIMORI_BASE_URL
SOURCE_WORDS = {  # the key of a title's own source → the words of its row
    "tmdb_movie": Phrase("Открыть в TMDb", "Open on TMDb"), "tmdb_tv": Phrase("Открыть в TMDb", "Open on TMDb"),
    "shikimori": Phrase("Открыть в Shikimori", "Open on Shikimori"), "igdb": Phrase("Открыть в IGDB", "Open on IGDB"),
}
# In English an anime opens on MyAnimeList: the site of Shikimori is in Russian, and its numbers are those of MyAnimeList
# (spec 3.3 of stage 8.3)
MYANIMELIST = SourceLink("Open on MyAnimeList", "https://myanimelist.net/anime/{id}")
SOURCE_PAGES = {  # the address of its page (`{id}`: the id there)
    "tmdb_movie": "https://www.themoviedb.org/movie/{id}",
    "tmdb_tv": "https://www.themoviedb.org/tv/{id}",
    "shikimori": SHIKIMORI_SITE + "/animes/{id}",
}
GIVEN_PAGES = {  # a source that gives the page itself: the site the page must be on
    "igdb": "https://www.igdb.com/",
}


def source_link(request: Request, source: SourceRef | None) -> SourceLink | None:
    """The page of a title at its own source, for the card and the look alike (`TitleCard.source`,
    `TitlePreview.source`); None — no id, a key the tables do not know, the Shikimori site unknown (a SHIKIMORI_BASE_URL
    that is not an `https` site), or a source that gave no page of its own site (IGDB). An anime in English:
    MyAnimeList."""
    if source is not None and source.key in GIVEN_PAGES:
        own_site = GIVEN_PAGES[source.key]
        return SourceLink(str(SOURCE_WORDS[source.key]), source.url) if source.url.startswith(own_site) else None
    if source is None or source.key not in SOURCE_PAGES:
        return None
    number = quote(source.external_id, safe="")
    if source.key == "shikimori" and language.current() is Language.EN:
        return MYANIMELIST._replace(url=MYANIMELIST.url.format(id=number))
    pattern = SOURCE_PAGES[source.key]
    site = request.app.state.web.shikimori_site
    if SHIKIMORI_SITE in pattern and site is None:
        return None
    return SourceLink(str(SOURCE_WORDS[source.key]), pattern.format(site=site, id=number))


# --- the films of a franchise ---------------------------------------------------------------------------------------


class FilmRow(NamedTuple):
    """A row of «Фильмы франшизы»: one link over its whole width."""

    name: str
    detail: str  # «2021», «2027 · анонсирован»; empty: none
    listed: str  # in the list: the word of its status there («Посмотрел»); empty: not in the list
    link: str  # its card, else the Поиск of films with its name


def film_rows(request: Request, card: TitleCard) -> list[FilmRow]:
    """The films of the franchise: the year under the name, «анонсирован» after it when the film is not out. Both links
    name this card (`card=`), so «‹» there leads back to it."""
    rows = []
    for movie in card.franchise_movies:
        detail = " · ".join(
            part for part in (str(movie.aired_on.year) if movie.aired_on else "", "" if movie.released else str(ANNOUNCED))
            if part
        )
        if movie.title_id is not None and movie.status is not None:
            listed = status_word(TitleKind.MOVIE, movie.status)
            link = search.card_address(request, movie.title_id, card.id)
        else:
            listed = ""
            link = search.search_address(request, TitleKind.MOVIE, search.cleaned(movie.name), card=card.id)
        rows.append(FilmRow(movie.name, detail, listed, link))
    return rows


# --- the platforms of a game ----------------------------------------------------------------------------------------


class PlatformLine(NamedTuple):
    label: str  # «PS5», in bold
    detail: str  # under it: «27 марта 2015 (версия для PS4)»
    playing: bool  # the mark «играю здесь»
    address: str  # where the mark is sent


class NotePart(NamedTuple):
    text: str
    link: str  # the address the piece leads to; empty: plain text


class StoreLine(NamedTuple):
    label: str  # «Открыть в Steam»
    url: str
    ask: str = ""  # where the shown card asks for the checked address (a concept page of PlayStation Store); empty: nowhere
    icon: str = ""  # a drawing before the words; empty: none
    program: str = ""  # the same page in a program on the PC, shown there instead of `url`; empty: `url` alone


class PlatformsBlock(NamedTuple):
    """«Платформы» of a game: the rows with their marks, or the line of why there are none; the links to the stores."""

    lines: list[PlatformLine]
    note: list[NotePart]  # empty: there are rows
    stores: list[StoreLine]
    outside: str = ""  # a row after the platforms without a mark: «в Японии — 12 марта 2027»; empty: none
    outside_hint: str = ""  # «Дата только в Японии — не выход для вашей страны: …»
    steam_mark: str = ""  # «Куплено в Steam» or «В вишлисте Steam», on a line of its own under the links; empty: none


def _note_parts(request: Request, note: str) -> list[NotePart]:
    """The line of why a game lists no platform, with «Настройках» as a link to them where it says so."""
    before, word, after = note.partition(str(SETTINGS_WORD))
    if not word:
        return [NotePart(note, "")]
    parts = [NotePart(before, ""), NotePart(word, address(request, "settings"))]
    return parts + [NotePart(after, "")] if after else parts


def platforms(request: Request, card: TitleCard) -> PlatformsBlock | None:
    """The block of a game, which always has either rows or the line of why there are none; other kinds have none."""
    if not (card.platforms or card.platform_note):
        return None
    lines = [
        PlatformLine(
            row.label, row.detail, row.playing,
            str(request.app.url_path_for("card_platform", title_id=card.id, platform=row.platform)),
        )
        for row in card.platforms
    ]
    note = [] if lines else _note_parts(request, card.platform_note)
    stores = [
        StoreLine(
            link.label, link.url, address(request, "card_playstation", title_id=card.id) if link.checked else "",
            WISH_ICON if link.wish else "", link.program,
        )
        for link in card.store_links
    ]
    hint = OUTSIDE_HINT.format(region=card.outside_date.partition(OUTSIDE_SEPARATOR)[0]) if card.outside_date else ""
    steam_mark = str(BOUGHT) if card.bought else str(IN_WISHLIST) if card.in_wishlist else ""
    return PlatformsBlock(lines, note, stores, card.outside_date, hint, steam_mark)


# --- the line of an expansion ---------------------------------------------------------------------------------------


class ParentLine(NamedTuple):
    """«Дополнение к игре «Ведьмак 3: Дикая охота»»: the name is a link to the card when the game is in the list."""

    start: str  # «Дополнение к игре «»
    name: str
    link: str  # the card of the game; empty: plain text
    end: str  # «»»


def parent_of(request: Request, card: TitleCard) -> ParentLine | None:
    if card.parent is None:
        return None
    link = search.card_address(request, card.parent.title_id, card.id) if card.parent.title_id is not None else ""
    return ParentLine(str(PARENT_LINE_START), card.parent.name, link, str(PARENT_LINE_END))


# --- the follow lists -----------------------------------------------------------------------------------------------


class FollowRow(NamedTuple):
    name: str
    when: str  # «15 декабря 2028», «2027» or «дата не объявлена»
    external_id: str  # what «Следить» sends
    link: str  # where the name leads: the card of a title in the list, else its look («Просмотр»)
    listed: bool  # in the list already: «В списке» instead of «Следить»


class FollowBlock(NamedTuple):
    """A list of titles to follow: a heading, a sentence, the rows (maybe none), where «Следить» is sent, and when it was
    checked (at the right of the heading)."""

    key: str  # `SEQUELS_KEY`, `EXPANSIONS_KEY` or `FOLLOW_UPS_KEY`
    heading: str
    sentence: str  # empty: none
    rows: list[FollowRow]
    address: str  # where «Следить» is sent
    kind: str  # the kind «Следить» sends: the one of the card
    error: str = ""  # what went wrong with the last «Следить» of this block; empty: nothing
    checked: str = ""  # «вчера в 15:25»; empty: the block says no moment

    @property
    def mark(self) -> str:
        """The code of the block's colour mark (spec 9.2c · 3, 2.9): the one block of a game not checked yet is marked as
        «Дополнения»."""
        return EXPANSIONS_KEY if self.key == FOLLOW_UPS_KEY else self.key


class FollowError(NamedTuple):
    """What went wrong with a «Следить» and the block it came from; empty `text`: nothing went wrong."""

    block: str = ""
    text: str = ""


def _link(request: Request, card: TitleCard, line: FollowLine) -> str:
    """Both addresses name this card (`card=`), so «‹» there leads back to it."""
    if line.title_id is not None:
        return search.card_address(request, line.title_id, card.id)
    return search.preview_address(request, card.kind, line.external_id, card=card.id)


def _rows(request: Request, card: TitleCard, lines: tuple[FollowLine, ...]) -> list[FollowRow]:
    return [
        FollowRow(line.name, line.when, line.external_id, _link(request, card, line), line.title_id is not None)
        for line in lines
    ]


def series_sentence(collections: tuple[str, ...]) -> str:
    """«Новые игры серии «The Witcher» на ваших платформах»; two series or more: «серий «A», «B»»; none: «серии»."""
    if not collections:
        return say("Новые игры серии на ваших платформах", "New games of the series on your platforms")
    russian = ", ".join(f"«{name}»" for name in collections)
    english = and_list([f"“{name}”" for name in collections])
    return say(
        f"Новые игры {'серии' if len(collections) == 1 else 'серий'} {russian} на ваших платформах",
        f"New games of the series {english} on your platforms",
    )


def _film_block(request: Request, card: TitleCard, view: SequelsView, where: str) -> FollowBlock:
    if not view.checked:  # the first look runs right after «Посмотрел»
        source = KINDS[card.kind].source_name
        sentence = say(
            f"Ищу продолжения в коллекции {source} — обновите страницу через минуту",
            f"Looking for sequels in the {source} collection — reload the page in a minute",
        )
    else:
        sentence = "" if view.lines else str(NO_SEQUELS)
    heading = say("Продолжения", "Sequels")
    return FollowBlock(SEQUELS_KEY, heading, sentence, _rows(request, card, view.lines), where, card.kind.value)


def _game_blocks(request: Request, card: TitleCard, view: FollowUpsView, where: str, now: datetime) -> list[FollowBlock]:
    kind = card.kind.value
    if not view.checked or view.checked_at is None:
        heading = say("Дополнения и продолжения", "Expansions and sequels")
        return [FollowBlock(FOLLOW_UPS_KEY, heading, str(NOT_CHECKED), [], where, kind)]
    expansions = FollowBlock(
        EXPANSIONS_KEY, say("Дополнения", "Expansions"), str(CHECKED_WEEKLY if view.expansions else NO_EXPANSIONS),
        _rows(request, card, view.expansions), where, kind,
        checked=format_past_moment(view.checked_at, now.astimezone(view.checked_at.tzinfo)),
    )
    sequels = FollowBlock(
        SEQUELS_KEY, say("Продолжения", "Sequels"), series_sentence(view.collections) if view.sequels else str(NO_SEQUELS),
        _rows(request, card, view.sequels), where, kind,
    )
    return [expansions, sequels]


def follow_blocks(request: Request, card: TitleCard, now: datetime, error: FollowError) -> list[FollowBlock]:
    """The follow lists of the card, in the order they are shown: a watched film's sequels, or a game's expansions and
    sequels (one block while it was not checked yet); none for any other title. The error of a press stands in the block
    it came from, else in the first one. `now` is any aware moment."""
    where = address(request, "card_follow", title_id=card.id)
    blocks: list[FollowBlock] = []
    if card.sequels is not None:
        blocks.append(_film_block(request, card, card.sequels, where))
    if card.follow_ups is not None:
        blocks += _game_blocks(request, card, card.follow_ups, where, now)
    if error.text and blocks:
        index = next((i for i, block in enumerate(blocks) if block.key == error.block), 0)
        blocks[index] = blocks[index]._replace(error=error.text)
    return blocks


# --- «Страница на ZoG» of a game --------------------------------------------------------------------------------------


class ZogError(NamedTuple):
    """The refusal of the form «Страница на ZoG»: what the core said (`text`, empty — none) and what the owner typed, which
    stays in the field."""

    typed: str = ""
    text: str = ""


class ZogForm(NamedTuple):
    """The form «Страница на ZoG» of a game in «Хочу» or «В процессе»: the field, «Сохранить» and «Не та игра»."""

    address: str  # where «Сохранить» sends the link
    reject_address: str  # where «Не та игра» goes
    placeholder: str  # in the empty field
    value: str  # in the field: the typed text after a refusal, else the page of the game; empty — none
    error: str  # under the field; empty — none
    can_reject: bool  # a page is set


def zog_form(request: Request, card: TitleCard, error: ZogError) -> ZogForm | None:
    """The form of the card as the core says it (`RussianView.form`); None — the card has none."""
    view = card.russian
    if view is None or not view.form:
        return None
    return ZogForm(
        address(request, "card_zog", title_id=card.id), address(request, "card_zog_reject", title_id=card.id),
        ZOG_PLACEHOLDER, error.typed if error.text else view.zog_value, error.text, view.can_reject,
    )
