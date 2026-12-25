"""What the tracker core hands back to its callers. Plain data, no database. Re-exported by `core`.

Among them the look of a suggestion before adding («Просмотр», spec 9.2c · 5, 4.2): `TitlePreview` with the part that
depends on the kind, `PreviewPart`, which the poller of the kind gives."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from enum import StrEnum

from app.language import Phrase
from app.tracker.cards import SourceRef
from app.tracker.delivery import NowWords
from app.tracker.models import InboxReason, InboxState, TitleKind, TitleStatus


@dataclass(frozen=True)
class AddResult:
    title_id: int
    created: bool  # False: the title was already in the list and is simply opened
    name: str = ""  # the name of the title when `created`, for the notice of the web; empty otherwise


@dataclass(frozen=True)
class PreviewPart:
    """What a look («Просмотр») shows that depends on the kind (spec 9.2c · 5, 4.2): the heading of its card («Выход»,
    «Платформы»; empty — no card), its lines («В кино — 16 сентября 2021») and the platforms of a game as (label, detail)
    pairs («ПК», «4 сентября 2025»), and the page the source gave itself (a game's IGDB page), which goes into
    `TitlePreview.source` as the card's `CardPart.source_url` does."""

    heading: str = ""
    lines: tuple[str, ...] = ()
    platforms: tuple[tuple[str, str], ...] = ()
    source_url: str = ""


@dataclass(frozen=True)
class TitlePreview:
    """A suggestion as its source knows it now, before it is added («Просмотр»): nothing of it is stored."""

    kind: TitleKind
    name: str
    original_name: str
    year: int | None
    genres: tuple[str, ...]
    poster_path: str | None  # as a title would store it: a TMDb file name or a whole address
    overview: str  # empty: the source gave none
    source: SourceRef  # the source key of the kind's poller and the id there; `url` for a game (its IGDB page)
    part: PreviewPart


@dataclass(frozen=True)
class ChangeResult:
    """What a press on a mark or a score did."""

    changed: bool  # False: the press changed nothing


@dataclass(frozen=True)
class DeleteResult:
    name: str  # the title that was removed, for the message to the owner


class ListOrder(StrEnum):
    """The order of the rows of the list."""

    ADDED = "added"  # the title added last first; the same moment: the larger number first
    NAME = "name"  # by name, case and «ё» ignored: digits, then Latin, then Cyrillic; the same name: the smaller number first
    SCORE = "score"  # by the shown score, the exact one, the highest first; no score last; the same: the later change of status, then the larger number
    ARCHIVED = "archived"  # the latest change of status first (for the archive, the day it went there); the same: the larger number first
    RELEASE = "release"  # «По выходу»: the next release, the nearest first; then the last release, the latest first; then the rest; ties by name (`list_releases.release_key`)


@dataclass(frozen=True)
class TitleSummary:
    """One row of the list."""

    id: int
    kind: TitleKind
    name: str
    year: int | None
    status: TitleStatus
    poster_path: str | None = None  # as the title stores it (a TMDb file name or a whole address); the web turns it into a picture
    score: int | None = None  # what the owner reads: the own score, else the average of the seasons to the nearest step; None: none shown
    score_by_seasons: bool = False  # `score` is the average of the seasons
    mark: str = ""  # the mark at the right, before the status («−30 %»: a Steam discount going); empty: none
    tag: str = ""  # the word after the name («дополнение»: a game that is an expansion); empty: none
    released: bool = False  # «Вышло»: the card of the title is `released` (its status buttons show)
    when: str = ""  # «Ближайший выход» in words: «завтра», «18 дек», «янв 2027» (`list_releases.pill`); empty: none ahead
    when_rough: bool = False  # `when` is an approximate date (a month, a quarter, a year)
    genres: tuple[str, ...] = ()  # the merged genres in the title's own order (`genres.names_of`)
    since: date | None = None  # the day the title got its status, on the owner's clock: its day in the Архив
    seasons_score: int | None = None  # the average of the seasons to the nearest step; None: none scored, or not seen
    can_wish: bool = False  # a game that can be put in the Steam wishlist: the filter «Нет в вишлисте Steam»


@dataclass(frozen=True)
class Overview:
    """What the web page says about the whole list: how many titles, and when a source last answered."""

    title_count: int  # every title in the list, the archive included
    last_check_at: datetime | None  # aware, on the owner's clock; None: no source was ever checked


@dataclass(frozen=True)
class WatchableSeason:
    """A season the owner can mark as watched: it has at least one released episode."""

    id: int  # the record of the season: what a mark is sent with (the number of an anime season may change)
    number: int
    watched: bool


@dataclass(frozen=True)
class TestEventResult:
    __test__ = False

    delivered: bool  # every event of the sample reached the owner
    delivered_at_once: bool = False  # ... at the moment it was queued (false when the rules made it wait)
    held_until: datetime | None = None  # aware UTC; set when the rules made the sample wait for this moment


@dataclass(frozen=True)
class SummaryResult:
    """«Сводка сейчас»: how many events were waiting and whether the summary went out."""

    events: int
    delivered: bool


@dataclass
class DeliveryReport:
    delivered: int = 0
    failed: int = 0


@dataclass
class PollReport:
    polled: int = 0
    failed: int = 0
    events: int = 0  # new events found (already queued for delivery)
    notices: int = 0  # «could not check» messages queued for the owner


@dataclass(frozen=True)
class ZoneOption:
    """One choice of the time zone list: the name that is stored and the text the owner reads."""

    name: str  # «Asia/Jerusalem»
    label: str  # «Asia/Jerusalem (UTC+2)»: with today's offset


@dataclass(frozen=True)
class Choice:
    """One choice of a setting: the value that is stored (and sent by the form) and the text the owner reads."""

    value: str
    label: str


@dataclass(frozen=True)
class SettingsChange:
    """What a form of the settings page sent, as it came: the core reads the texts, so the web has no part in the rules.
    A field that is None was not sent: it is neither looked at nor stored. A new setting is one more field here, one
    more check in `settings_store` and one more field on the page."""

    tz_name: str | None = None  # «»: the zone of the launch file
    workdays: Collection[int] | None = None  # none of them: every day is a day off
    summary_at: str | None = None
    quiet_from: str | None = None
    quiet_until: str | None = None
    part_gap_weeks: str | None = None
    my_platforms: Collection[str] | None = None  # the values of `Platform`
    store_country: str | None = None  # the code of the country
    language: str | None = None  # the code of the language, «ru» or «en»


@dataclass(frozen=True)
class SettingsView:
    """What the settings page shows: the stored values (the defaults where nothing is stored), the choices and the
    words about this minute."""

    tz_name: str | None  # the zone chosen in the settings; None: none chosen, the one of the launch file (`.env`) works
    default_tz_name: str  # the zone of the launch file
    zones: tuple[ZoneOption, ...]  # the choices, by name; a stored zone outside the usual list is one of them
    default_label: str  # «Как в файле настроек запуска: Asia/Jerusalem (UTC+2)»: the first line of the list
    workdays: frozenset[int]  # weekday numbers, Monday is 0
    summary_at: str  # «15:00»
    quiet_from: str  # «21:00»
    quiet_until: str  # «07:30»
    part_gap_weeks: int
    saved: SettingsChange  # all of the above and the rest, as the forms send them: the page fills itself from it
    platforms: tuple[Choice, ...]  # «Мои платформы»: the boxes, in the order of the table
    countries: tuple[Choice, ...]  # «Страна магазинов»: the list, by label
    platforms_short: tuple[str, ...]  # «Мои платформы» that are chosen, as the card names them: «ПК», «PS5»
    now: NowWords  # what the stored rules would do with an event at this minute


# --- «Входящие» -------------------------------------------------------------------------------------

MEDIA_WORDS: Mapping[str, str] = {  # what came without text, as the owner reads it: «(картинка без подписи)»
    "photo": Phrase("картинка", "picture"),
    "video": Phrase("видео", "video"),
    "animation": Phrase("гифка", "GIF"),
    "document": Phrase("файл", "file"),
    "sticker": Phrase("стикер", "sticker"),
    "voice": Phrase("голосовое", "voice message"),  # a voice message and a round video
    "message": Phrase("сообщение", "message"),  # anything else
}

INBOX_REASONS: Mapping[InboxReason, str] = {
    InboxReason.NOT_FOUND: Phrase("не нашёл", "not found"),
    InboxReason.NO_ANSWER: Phrase("без ответа", "no answer"),
    InboxReason.NO_TEXT: Phrase("нет текста", "no text"),
    InboxReason.SOURCE_FAILED: Phrase("источник не ответил", "the source did not answer"),
    InboxReason.NOT_CONNECTED: Phrase("игры не подключены", "games not connected"),
    InboxReason.NOT_CHOSEN: Phrase("не выбрано", "none chosen"),
}


@dataclass(frozen=True)
class IncomingMessage:
    """One message of the owner as the bot read it (spec 1.1 of stage 6.4): the input of `Tracker.take_in`."""

    text: str = ""  # `text` or `caption`
    bold: tuple[str, ...] = ()  # the bold pieces of 1–8 words
    links: tuple[str, ...] = ()  # the addresses of the entities `url` and `text_link`
    media: str | None = None  # a key of `MEDIA_WORDS` when the message has no text
    post_url: str | None = None  # `https://t.me/<channel>/<number>`: a forward from a public channel only
    forwarded: bool = False
    media_group_id: str | None = None  # the album the message belongs to


@dataclass(frozen=True)
class TakeIn:
    """What taking in a message did."""

    item_id: int
    joined: bool  # the message joined the newest item (an album, a forward after its comment): the pause starts again
    moved: int  # how many items that waited for an answer went to «Входящие» «без ответа» (0 when it joined)


class InboxOutcome(StrEnum):
    """What the bot says next about an inbox item (spec 6 of 9.2b); the texts are the bot's."""

    NOTHING = "nothing"  # the pause is over for an item that is gone or no longer waits: nothing to say
    ASK = "ask"  # «Что это?»
    NO_TEXT = "no_text"  # the item went to «Входящие» «нет текста»
    VARIANTS = "variants"  # the album of posters and the list of variants
    IN_LIST = "in_list"  # an add of a title in the list already: «Уже в списке» and the card; the variant is added
    ADDED = "added"  # «✅ Добавлено в список» and the card (a series, an anime: the seasons); the item stays
    NOT_FOUND = "not_found"  # «Не нашёл — сохранил во «Входящие»…»
    SOURCE_FAILED = "source_failed"  # the source of the kind did not answer: the item went to «Входящие»
    NOT_CONNECTED = "not_connected"  # a game without the keys of IGDB: the item went to «Входящие»
    ADD_FAILED = "add_failed"  # an add: the source did not answer; the buttons stay, the item stays where it is
    ADD_NOT_CONNECTED = "add_not_connected"  # an add of a game without the keys of IGDB; the item stays
    GONE_FROM_SOURCE = "gone_from_source"  # an add: the source no longer knows the record
    DEAD = "dead"  # an add of a number of a variant the item does not have
    DONE = "done"  # «Готово»: the item with added variants is deleted (`count`: how many were added)
    NOT_CHOSEN = "not_chosen"  # «Ничего из этого»: the item went to «Входящие» «не выбрано»


@dataclass(frozen=True)
class VariantRow:
    """A variant of an inbox item as the bot's list and the tab show it (6.2, 7.1)."""

    number: int  # 0-based place in the item
    text: str  # the two lines of the variant, without the number and «трейлер»: the bot's
    button: str  # the name for the button
    poster: str | None  # as the title stores it
    added: bool  # added from this item
    in_list: bool  # its title is in the list now (read each time the list is shown)
    title_id: int | None  # that title
    kind: TitleKind
    # what the tab's row shows beside the name (spec 4.1 of 9.2c · 6)
    external_id: str = ""  # its number at the source: the address of its look
    original_name: str = ""  # only when it differs from the name
    expansion: bool = False  # an expansion or an update of a game: «дополнение»
    when: str = ""  # «выйдет 11 дек 2026» of a release still to come, else the year; empty: no date
    details: str = ""  # the platforms of a game; empty: none
    status: TitleStatus | None = None  # of its title in the list; None: not in the list
    # the link «трейлер» of the bot's list (7.2 of part 2 of 9.2e)
    year: int | None = None  # of its release: the search of a film's trailer names it
    trailer: str = ""  # the address on YouTube, only in the list the bot sends (`InboxAnswers`); empty: no link


@dataclass(frozen=True)
class VariantList:
    """The list of variants of an inbox item: its heading and its rows in the item's order."""

    item_id: int
    heading: str  # «Нашёл в посте:», «Нашёл:», «Возможно, вы имели в виду:»
    rows: tuple[VariantRow, ...]

    @property
    def any_added(self) -> bool:
        """The last button reads «Готово», not «Ничего из этого»."""
        return any(row.added for row in self.rows)


@dataclass(frozen=True)
class InboxReply:
    """The answer of the core about an inbox item: what to say, the kind whose source a text names, the list of
    variants, the title of the list."""

    outcome: InboxOutcome
    kind: TitleKind | None = None
    variants: VariantList | None = None  # VARIANTS; ADDED and IN_LIST of an item still there (its buttons change)
    title_id: int | None = None  # IN_LIST, ADDED
    count: int = 0  # DONE: how many variants were added from the item
    name: str = ""  # ADDED: the name of the new title


@dataclass(frozen=True)
class InboxPicture:
    """The picture of a post («Картинка поста») without its content: what the page needs to lay it out."""

    width: int
    height: int
    video: bool = False  # one frame of a video, not a photo


@dataclass(frozen=True)
class InboxEntry:
    """An inbox item as the bot and the web read it."""

    id: int
    state: InboxState
    reason: InboxReason | None
    kind: TitleKind | None
    text: str
    media: str | None
    bold: tuple[str, ...]
    links: tuple[str, ...]
    post_url: str | None
    forwarded: bool
    query: str
    received_at: datetime  # naive UTC
    moved_at: datetime | None  # naive UTC; None: it still waits
    variants: tuple[VariantRow, ...] = ()  # in the item's order; a press of another number is a dead button
    heading: str = ""  # of its variants, as the bot's list has it: «Нашёл в посте:»; empty: no variants
    names: tuple[str, ...] = ()  # what its text looks like it names, without the names of its variants (5 of 9.2c · 6)
    tz: tzinfo | None = None  # the owner's zone, set in the list of the web (dates on the owner's clock)
    picture: InboxPicture | None = None  # of its post; the content is asked by itself (`Tracker.inbox_picture`)
