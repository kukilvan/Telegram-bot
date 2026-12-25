"""Buttons under a message or a card: the core decides which ones, the bot turns them into Telegram buttons.

A button stands in a row of its own, or beside the one before it (`Action.beside`): under a message of a game added from
the Steam wishlist «Карточка» and «Убрать» share a row (`wishlist_actions`). A button with an address (`Action.url`) is a link: it opens the page itself (the game in Steam or in the Meta store,
its translation page on ZoG, a video or a search of YouTube). «🎬 Трейлер» and «🔍 Обзоры» (`video_actions`) are the
delivery's alone, for a message of its own: `event_actions` has none, so neither the summary nor the Лента shows them.
`FOLLOW_TYPES` is the one list of the event types that offer «Следить»: a movie sequel, an expansion, a game of the
series."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.language import Phrase
from app.tracker import (
    follow_ups, game_events, movie_events, price_events, russian_events, sequel_events, wishlist_events,
)
from app.tracker.cards import TitleCard
from app.tracker.kinds import KINDS, is_seasonal
from app.tracker.models import TitleStatus
from app.tracker.platforms import steam_url
from app.tracker.sources.zog_pages import page_url

WATCHED = "watched"  # arg: title id
FOLLOW = "follow"  # arg: "<kind>:<id of the sequel in its source>" (an old button: the id of the «sequel announced» event)
SEASONS = "seasons"  # arg: title id; opens the choice of watched seasons
CARD = "card"  # arg: title id; shows the title's card (stands in for «Открыть» until there is a web app)
DELETE = "delete"  # arg: title id; asks for confirmation, then removes the title with everything that belongs to it
TAKE_OUT = "take_out"  # arg: title id; «Убрать»: a game of the wishlist in «Хочу поиграть» is deleted without a question
STEAM = "steam"  # arg: the Steam number; a link to the page of the game in Steam, never pressed through the bot
META = "meta"  # arg: the address in the Meta store (the page or the search); a link, never pressed through the bot
ZOG = "zog"  # arg: the ZoG page; a link to the game's page on ZoG (its fan translations), never pressed through the bot
TRAILER = "trailer"  # arg: the address on YouTube (the video or the search); a link, never pressed through the bot
REVIEWS = "reviews"  # arg: the address of the search of YouTube; a link, never pressed through the bot

_WATCHED_LABEL = Phrase("✅ Посмотрел", "✅ Watched")
_FOLLOW_LABEL = Phrase("👀 Следить", "👀 Follow")
_SEASONS_LABEL = Phrase("📺 Просмотренные сезоны", "📺 Watched seasons")
_CARD_LABEL = Phrase("📄 Карточка", "📄 Card")
_DELETE_LABEL = Phrase("🗑 Удалить", "🗑 Delete")
_TAKE_OUT_LABEL = Phrase("🗑 Убрать", "🗑 Remove")
STEAM_LABEL = Phrase("🛒 Открыть в Steam", "🛒 Open on Steam")
FOLDED_STEAM_LABEL = "🛒 Steam"  # under the folded discounts, one a game: «🛒 Steam: Hades II»
META_LABEL = Phrase("🛒 Открыть в магазине Meta", "🛒 Open in Meta store")
ZOG_LABEL = Phrase("🌐 Страница перевода", "🌐 Translation page")
TRAILER_LABEL = Phrase("🎬 Трейлер", "🎬 Trailer")
REVIEWS_LABEL = Phrase("🔍 Обзоры", "🔍 Reviews")

# The one list of the event types with «Следить»: the movie sequel and the two announcements of a game. Every place that
# decides "has a follow button" reads it; none compares a single type.
FOLLOW_TYPES = (sequel_events.SEQUEL_ANNOUNCED, *follow_ups.TYPES)

MOVIE_EVENTS = frozenset(
    {movie_events.DATE_ANNOUNCED, movie_events.DATE_MOVED, movie_events.RELEASED, movie_events.DIGITAL}
)
_REVIEWED = frozenset({game_events.RELEASED, game_events.EARLY_ACCESS})  # the game is out: there are reviews to look for


@dataclass(frozen=True)
class Action:
    label: str
    name: str  # WATCHED | FOLLOW | SEASONS | CARD | DELETE | TAKE_OUT | STEAM | META | ZOG | TRAILER | REVIEWS
    arg: int | str  # «Следить» carries text: "<kind>:<id in the source>"
    url: str | None = None  # a link: the button opens this address instead of calling the bot
    beside: bool = False  # it stands in the row of the button before it


def steam_action(steam_id: str, label: str = "") -> Action:
    """The link to the page of the game in Steam; `label` — another one than «Открыть в Steam»."""
    return Action(label or str(STEAM_LABEL), STEAM, steam_id, steam_url(steam_id))


def wishlist_actions(games: Sequence[tuple[int, str]]) -> list[Action]:
    """A row a game added from the Steam wishlist: «Карточка», named by the game when the message has several (`games`:
    title id and the name for the button, empty for a message of one game), and «Убрать» beside it."""
    return [
        action
        for title_id, name in games
        for action in (
            Action(f"📄 {name}" if name else str(_CARD_LABEL), CARD, title_id),
            Action(str(_TAKE_OUT_LABEL), TAKE_OUT, title_id, beside=True),
        )
    ]


def event_actions(
    event_type: str, event_id: int, title_id: int | None, data: Mapping[str, Any] | None = None, *, released: bool = False
) -> list[Action]:
    """Buttons under the message of an event. Test events have none. «Посмотрел» stands under an event of a film only when
    the film is out now (`released`, asked of `Pollers.released`): a caller that does not say it offers none. An announcement (`FOLLOW_TYPES`) offers «Следить»:
    a movie sequel alone (its title is the film already watched, whose card says nothing new), an expansion or a game
    of the series with «Карточка» of the checked game. The button names the announced title itself, so it works whether
    or not the announcement (or the game it came from) is still in the database; an event that does not say which
    title it is about falls back to its own number. A game added from the Steam wishlist has «Карточка» and «Убрать» in
    one row (`wishlist_actions`); a sample, nothing. An event of Steam (`price_events.TYPES`) and an event of Russian
    (`russian_events.TYPES`) have «Карточка», «🛒 Открыть в Steam» when the payload names the Steam number and «🌐
    Страница перевода» when it names the ZoG page; a sample, only the links. An event with the address of the Meta
    store (`meta_url`: a release of a game on Meta Quest) has «🛒 Открыть в магазине Meta» after «Карточка»; a sample,
    only that link."""
    if event_type in FOLLOW_TYPES:
        data = data or {}
        kind, external_id = data.get("kind"), data.get("sequel_id")  # the keys of a stored announcement keep their names
        follow = Action(str(_FOLLOW_LABEL), FOLLOW, f"{kind}:{external_id}" if kind and external_id else event_id)
        card = [Action(str(_CARD_LABEL), CARD, title_id)] if event_type in follow_ups.TYPES and title_id is not None else []
        return [follow, *card]
    if event_type == wishlist_events.ADDED:
        return [] if title_id is None else wishlist_actions([(title_id, "")])
    if event_type in price_events.TYPES or event_type in russian_events.TYPES:
        # an event of Steam or of Russian: the card and the page in Steam or on ZoG; a sample has no title, only the page
        steam_id, zog_page = (data or {}).get("steam_id"), (data or {}).get("zog_page")
        card = [Action(str(_CARD_LABEL), CARD, title_id)] if title_id is not None else []
        links = [steam_action(str(steam_id))] if steam_id else []
        if zog_page:
            links.append(Action(str(ZOG_LABEL), ZOG, str(zog_page), page_url(str(zog_page))))
        return card + links
    meta_url = (data or {}).get("meta_url")
    store = [Action(str(META_LABEL), META, str(meta_url), str(meta_url))] if meta_url else []
    if title_id is None:
        return store
    actions = [Action(str(_WATCHED_LABEL), WATCHED, title_id)] if released and event_type in MOVIE_EVENTS else []
    return [*actions, Action(str(_CARD_LABEL), CARD, title_id), *store]


def video_actions(event_type: str, trailer: str, reviews: str) -> list[Action]:
    """«🎬 Трейлер» under a message of its own and, when its game has come out, «🔍 Обзоры». `trailer`, `reviews`: the
    addresses on YouTube; without a trailer there is neither (an event that has none, `Trailers.for_events`)."""
    if not trailer:
        return []
    actions = [Action(str(TRAILER_LABEL), TRAILER, trailer, trailer)]
    return [*actions, Action(str(REVIEWS_LABEL), REVIEWS, reviews, reviews)] if event_type in _REVIEWED else actions


def card_actions(card: TitleCard) -> list[Action]:
    """Buttons under a title's card: «Посмотрел» once the movie is out (`released`) until it is watched, the watched seasons of a series or an anime,
    and «Удалить» for any title; a kind whose statuses change only on the web (a game) has «Удалить» alone, after «🌐
    Страница перевода» when its card shows a fan segment of Russian."""
    delete = Action(str(_DELETE_LABEL), DELETE, card.id)
    if KINDS[card.kind].web_only:
        if card.russian is not None and card.russian.zog_link:
            return [Action(str(ZOG_LABEL), ZOG, card.id, card.russian.zog_link), delete]
        return [delete]
    if is_seasonal(card.kind):
        has_seasons = card.seasons is not None and (card.seasons.current or card.seasons.announced)
        return [Action(str(_SEASONS_LABEL), SEASONS, card.id), delete] if has_seasons else [delete]
    watchable = card.status == TitleStatus.WANT and card.released
    return [Action(str(_WATCHED_LABEL), WATCHED, card.id), delete] if watchable else [delete]
