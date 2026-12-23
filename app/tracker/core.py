"""Tracker core facade: the only door the bot and the web app use.

`Tracker` builds the parts of the core around one shared context and passes every call on to the part that owns it
(`settings_store`, `titles`, `previews`, `statuses`, `listing`, `feed`, `polling` and `pollers/`, `queue`,
`delivery_service`, `test_samples`, `login_reports`, `backups` and `google_drive`, `inbox` and its `inbox_answers`,
`inbox_pictures` and `offers`, `playstation`, `trailers`, `zog_page`). It holds no rules of its own: at most 470 lines,
none longer than 120 characters. Clock, sender and sources come from outside, so tests can replace all three. Where new
code goes: coding-standards.md.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, time, timezone, tzinfo
from typing import Any

from sqlalchemy.orm import sessionmaker

from app.tracker import delivery
from app.tracker.backup_rows import BackupBlock
from app.tracker.backups import Backups
from app.tracker.cards import TitleCard
from app.tracker.context import Clock, CoreContext, Sender
from app.tracker.db import database_file
from app.tracker.delivery_service import DeliveryService
from app.tracker.drive_rows import DriveButton, DrivePart, DriveSetup
from app.tracker.errors import (
    BadExternalId, CannotScore, NotReleased, SettingsField, SettingsRefused, SourceFailed, SourceNotConfigured,
    TitleNotFound, UnknownCheck, UnknownEvent, UnknownInboxItem, UnknownKind, UnknownPlatform, UnknownSample,
    UnknownSeason, UnknownTitle, ZogPageRefused,
)
from app.tracker.export_rows import ExportFile
from app.tracker.exports import Exports
from app.tracker.feed import FeedReader
from app.tracker.feed_rows import Feed, FeedDay, FeedTitle, FollowOffer, Followable, RecentRow, UpcomingRow
from app.tracker.google_drive import CALLBACK_PATH as DRIVE_CALLBACK_PATH
from app.tracker.google_drive import REDIRECT as DRIVE_REDIRECT
from app.tracker.google_drive import DriveSettings, GoogleDrive, Redirect, SignInStep
from app.tracker.inbox import Inbox
from app.tracker.inbox_answers import InboxAnswers
from app.tracker.inbox_pictures import InboxPictures
from app.tracker.listing import Listing
from app.tracker.login_reports import WEB_LOGIN, WEB_LOGIN_LOCKED, LoginReports
from app.tracker.models import InboxEnding, InboxReason, InboxState, TitleKind, TitleStatus
from app.tracker.playstation import PlayStationLinks
from app.tracker.polling import Pollers, Polling
from app.tracker.posters import (
    CARD_SIZE, FULL_SIZE, IGDB_IMAGE_SITE, LIST_SIZE, TMDB_IMAGE_SITE, PosterSize, poster_url, shikimori_site,
    shikimori_subdomain,
)
from app.tracker.queue import EventQueue
from app.tracker.previews import Previews
from app.tracker.results import (
    INBOX_REASONS, MEDIA_WORDS, AddResult, ChangeResult, DeleteResult, DeliveryReport, InboxEntry, InboxOutcome,
    InboxPicture, InboxReply, IncomingMessage, ListOrder, Overview, PollReport, PreviewPart, SettingsChange,
    SettingsView, SummaryResult, TakeIn, TestEventResult, TitlePreview, TitleSummary, VariantList, VariantRow,
    WatchableSeason, ZoneOption,
)
from app.tracker.scores import ScoreView
from app.tracker.settings_store import SettingsStore
from app.tracker.statuses import Statuses
from app.tracker.test_samples import (
    DELIVERY_CHECKS, CheckOutcome, DeliveryCheck, DeliveryCheckResult, TestSample, TestSamples,
)
from app.tracker.titles import Titles
from app.tracker.trailers import Trailers
from app.tracker.zog_page import ZogPages

__all__ = [
    "DRIVE_CALLBACK_PATH", "DRIVE_REDIRECT", "DriveButton", "DrivePart", "DriveSettings", "DriveSetup", "Redirect",
    "SignInStep", "BackupBlock", "CheckOutcome", "DELIVERY_CHECKS", "DeliveryCheck", "DeliveryCheckResult",
    "ExportFile", "CARD_SIZE", "FULL_SIZE", "IGDB_IMAGE_SITE", "LIST_SIZE", "PosterSize", "TMDB_IMAGE_SITE",
    "poster_url", "shikimori_site", "shikimori_subdomain", "PreviewPart", "TitlePreview",
    "AddResult", "BadExternalId", "CannotScore", "ChangeResult", "Clock", "DeleteResult", "DeliveryReport", "Feed",
    "FeedDay", "FeedTitle", "FollowOffer", "Followable", "INBOX_REASONS", "InboxEnding", "InboxEntry",
    "InboxOutcome", "InboxPicture", "InboxReason", "InboxReply", "InboxState", "IncomingMessage", "ListOrder",
    "MEDIA_WORDS", "Overview", "PollReport", "VariantList", "RecentRow", "ScoreView", "Sender", "SettingsChange",
    "SettingsField", "SettingsRefused", "SettingsView", "SourceFailed", "SourceNotConfigured", "SummaryResult",
    "TakeIn", "TestEventResult", "TestSample", "TitleCard", "TitleNotFound", "TitleSummary", "Tracker",
    "UnknownCheck", "UnknownEvent", "UnknownInboxItem", "UnknownKind", "UnknownPlatform", "UnknownSample",
    "UnknownSeason", "UnknownTitle", "UpcomingRow", "VariantRow", "WatchableSeason", "ZoneOption", "WEB_LOGIN",
    "WEB_LOGIN_LOCKED", "ZogPageRefused", "NotReleased",
]


@dataclass
class Tracker:
    session_factory: sessionmaker
    clock: Clock
    sender: Sender
    sources: Mapping[TitleKind, Any] = field(default_factory=dict)
    sequel_sources: Mapping[TitleKind, Any] = field(default_factory=dict)  # by kind: the sources of the sequels
    default_tz: tzinfo = timezone.utc  # the zone when the owner has set none (BOT_TIMEZONE); the set one is in the base
    price_source: Any = None  # the Steam prices of the games (`SteamPriceSource`); None — prices are not checked
    follow_up_source: Any = None  # expansions and sequels of the games (`IgdbFollowUpSource`); None — not checked
    language_source: Any = None  # Steam's languages of the games (`SteamLanguageSource`); None — Russian not checked
    zog_source: Any = None  # the ZoG pages of the games (`ZogProvider`); None — fan Russian not checked
    imdb_source: Any = None  # the IMDb links sent to the bot (`TmdbFindSource`); None — they give no offer
    company_source: Any = None  # which names are companies (`IgdbGameSource`); None — the candidates are not asked
    playstation_source: Any = None  # PlayStation Store (`PlayStationProvider`), asked at a click; None: no check
    database_url: str | None = None  # the database whose copies the core makes and lists; None — no copies
    drive_settings: DriveSettings = field(default_factory=DriveSettings)  # the Google Drive copy (.env); off by default
    drive_api: Any = None  # the Google client of that copy (`GoogleDriveApi`); None — the copy is off
    _settings: SettingsStore = field(init=False, repr=False)
    _queue: EventQueue = field(init=False, repr=False)
    _polling: Polling = field(init=False, repr=False)
    _titles: Titles = field(init=False, repr=False)
    _previews: Previews = field(init=False, repr=False)
    _statuses: Statuses = field(init=False, repr=False)
    _trailers: Trailers = field(init=False, repr=False)
    _listing: Listing = field(init=False, repr=False)
    _feed: FeedReader = field(init=False, repr=False)
    _deliveries: DeliveryService = field(init=False, repr=False)
    _samples: TestSamples = field(init=False, repr=False)
    _inbox: Inbox = field(init=False, repr=False)
    _answers: InboxAnswers = field(init=False, repr=False)
    _pictures: InboxPictures = field(init=False, repr=False)
    _backups: Backups = field(init=False, repr=False)
    _drive: GoogleDrive = field(init=False, repr=False)
    _exports: Exports = field(init=False, repr=False)
    _logins: LoginReports = field(init=False, repr=False)
    _playstation: PlayStationLinks = field(init=False, repr=False)
    _zog_page: ZogPages = field(init=False, repr=False)

    def __post_init__(self) -> None:
        # the core works with TitleKind keys; a caller may hand over plain text keys ("movie"): members from here on
        self.sources = {TitleKind(kind): source for kind, source in self.sources.items()}
        self.sequel_sources = {TitleKind(kind): source for kind, source in self.sequel_sources.items()}
        ctx = CoreContext(self.session_factory, self.clock, self.sender, self.default_tz)
        self._settings = SettingsStore(ctx)
        self._queue = EventQueue(ctx)
        pollers = Pollers(
            ctx,
            self._settings,
            self._queue,
            self.sources,
            self.sequel_sources,
            self.price_source,
            self.follow_up_source,
            self.language_source,
            self.zog_source,
        )
        self._settings.after_save = pollers.after_marks  # a save of Settings ends the checks it stops at once
        self._polling = Polling(ctx, self._queue, pollers)
        self._titles = Titles(ctx, pollers)
        self._previews = Previews(ctx, pollers)
        self._statuses = Statuses(ctx, pollers)
        self._trailers = Trailers(ctx, pollers)
        self._listing = Listing(ctx, self._settings, pollers, self._trailers)
        self._feed = FeedReader(ctx, self._settings, pollers)
        self._deliveries = DeliveryService(ctx, self._settings, pollers, self._trailers)
        self._samples = TestSamples(ctx, self._queue, self._deliveries, self._settings)
        self._inbox = Inbox(ctx, self._settings, pollers)
        self._pictures = InboxPictures(ctx)
        self._answers = InboxAnswers(
            ctx, self._settings, pollers, self._titles, self._trailers, self.imdb_source, self.company_source
        )
        database = database_file(self.database_url) if self.database_url else None
        self._drive = GoogleDrive(ctx, self.drive_settings, self.drive_api, database.parent if database else None)
        self._backups = Backups(ctx, self._settings, self._queue, self.database_url, self._drive)
        self._exports = Exports(ctx, self._settings, pollers)
        self._logins = LoginReports(self._queue)
        self._playstation = PlayStationLinks(ctx, self._settings, self.playstation_source)
        self._zog_page = ZogPages(ctx, self.zog_source)

    # --- events ---------------------------------------------------------------------------------

    async def record_event(
        self,
        type: str,
        payload: dict[str, Any],
        dedup_key: str,
        title_id: int | None = None,
        at: datetime | None = None,
    ) -> int | None:
        """Store an event and queue it for delivery. Returns its id, or None if this fact is already known."""
        return await self._queue.record_event(type, payload, dedup_key, title_id, at)

    # --- settings -------------------------------------------------------------------------------

    async def part_gap_weeks(self) -> int:
        """Weeks of break between two episodes of a season after which the season is split into parts."""
        return await self._settings.part_gap_weeks()

    async def set_part_gap_weeks(self, weeks: int) -> None:
        """Change the break that splits a season into parts."""
        await self._settings.set_part_gap_weeks(weeks)

    async def delivery_rules(self) -> delivery.DeliveryRules:
        """The owner's time zone, working days, summary hour and quiet hours; what is not set is the default."""
        return await self._settings.delivery_rules()

    async def set_delivery_rules(
        self,
        *,
        tz_name: str | None = None,
        workdays: Sequence[int] | None = None,
        summary_at: time | str | None = None,
        quiet_from: time | str | None = None,
        quiet_until: time | str | None = None,
    ) -> None:
        """Change the given rules (the others stay). Nothing is stored when any value is wrong."""
        await self._settings.set_delivery_rules(
            tz_name=tz_name, workdays=workdays, summary_at=summary_at, quiet_from=quiet_from, quiet_until=quiet_until
        )

    async def settings(self) -> SettingsView:
        """The settings page in one read: every setting, the zone list and the words about this minute."""
        return await self._settings.settings()

    async def save_settings(self, change: SettingsChange) -> None:
        """Store what a form of the settings page sent: all of it, or nothing when a value is wrong; the rest stays."""
        await self._settings.save_settings(change)

    # --- titles ---------------------------------------------------------------------------------

    async def search(self, kind: TitleKind, query: str) -> list[Any]:
        """Suggestions for `query` from the source of the kind, marked with the titles already in the list."""
        return await self._titles.search(kind, query)

    async def add_title(self, kind: TitleKind, external_id: str) -> AddResult:
        """Put a search result into the list as «Хочу», or open the title that is already there."""
        return await self._titles.add_title(kind, external_id)

    async def preview(self, kind: TitleKind, external_id: str) -> TitlePreview | None:
        """«Просмотр»: what the source knows of a suggestion before adding; None when it has nothing. Stores nothing."""
        return await self._previews.preview(kind, external_id)

    async def known_title(self, kind: TitleKind, external_id: str) -> int | None:
        """The title of the list the source's id names (the look leads to its card); None: none. No source is asked."""
        return await self._previews.known_title(kind, external_id)

    async def watchable_seasons(self, title_id: int) -> list[WatchableSeason]:
        """Seasons that can be marked as watched, with their marks and records. A season with nothing out cannot."""
        return await self._statuses.watchable_seasons(title_id)

    async def set_season_watched(self, title_id: int, season_id: int, watched: bool) -> None:
        """Mark a season as watched, or take the mark off: the state asked for, not a switch."""
        await self._statuses.set_season_watched(title_id, season_id, watched)

    async def mark_all_released(self, title_id: int) -> ChangeResult:
        """«Отметить все вышедшие»: every season with a released episode gets the mark. Returns if anything changed."""
        return await self._statuses.mark_all_released(title_id)

    async def toggle_season(self, title_id: int, season_id: int) -> list[WatchableSeason]:
        """The button of a season: mark it, or take the mark off; the seasons as they are now."""
        return await self._statuses.toggle_season(title_id, season_id)

    async def set_title_score(self, title_id: int, score: int | None) -> ChangeResult:
        """The owner's score of a title, or None to take it off; only what is watched gets one."""
        return await self._statuses.set_title_score(title_id, score)

    async def set_season_score(self, title_id: int, season_id: int, score: int | None) -> ChangeResult:
        """The score of a season (by its record), or None to take it off. Only a season with its mark gets one."""
        return await self._statuses.set_season_score(title_id, season_id, score)

    async def mark_watched(self, title_id: int) -> ChangeResult:
        """«Посмотрел» of a movie, «Прошёл» of a game: the final status; the title moves to the archive."""
        return await self._statuses.mark_watched(title_id)

    async def mark_started(self, title_id: int) -> ChangeResult:
        """«Начал играть»: a game in «Хочу» is «В процессе», still followed. Anything else: nothing changes."""
        return await self._statuses.mark_started(title_id)

    async def set_platform_playing(self, title_id: int, platform: str, playing: bool) -> ChangeResult:
        """The mark «играю здесь» on a platform of a game (`UnknownTitle`, `UnknownPlatform`)."""
        return await self._statuses.set_platform_playing(title_id, platform, playing)

    async def mark_dropped(self, title_id: int) -> ChangeResult:
        """«Бросил»: the title goes to the archive, is no longer checked, and its messages not sent yet are dropped."""
        return await self._statuses.mark_dropped(title_id)

    async def restore_title(self, title_id: int) -> ChangeResult:
        """«Вернуть в список»: the title leaves the archive; its first check after that is silent."""
        return await self._statuses.restore_title(title_id)

    async def delete_title(self, title_id: int) -> DeleteResult:
        """Remove a title and everything that belongs to it, in one transaction: all of it or nothing."""
        return await self._titles.delete_title(title_id)

    async def follow(self, kind: str, external_id: str) -> AddResult:
        """«Следить»: a sequel, an expansion or a game of the series joins the list as «Хочу»."""
        return await self._titles.follow(kind, external_id)

    async def follow_sequel(self, event_id: int) -> AddResult:
        """The same for an old button, which holds only the number of the announcement."""
        return await self._titles.follow_sequel(event_id)

    async def list_titles(
        self,
        kind: TitleKind | None = None,
        statuses: Collection[TitleStatus] | None = None,
        order: ListOrder | None = None,
        query: str | None = None,
    ) -> list[TitleSummary]:
        """The rows of the list by kind, statuses and a part of the name, in the given order."""
        return await self._listing.list_titles(kind, statuses, order, query)

    async def overview(self) -> Overview:
        """The line of the web page: how many titles are in the list and when a source last answered."""
        return await self._listing.overview()

    async def title_card(self, title_id: int) -> TitleCard | None:
        return await self._listing.title_card(title_id)

    async def playstation_link(self, title_id: int) -> str | None:
        """«Открыть в PlayStation Store» of the web card: the concept page, else the search; None: no link."""
        return await self._playstation.link(title_id)

    async def trailer_link(self, title_id: int) -> str | None:
        """«Трейлер» of the card once its source has said, up to 10 s; None: a title gone or no answer."""
        return await self._trailers.link(title_id)

    async def set_zog_page(self, title_id: int, link: str) -> ChangeResult:
        """«Страница на ZoG»: the owner's link, its page asked once, saved silently."""
        return await self._zog_page.set(title_id, link)

    async def reject_zog_page(self, title_id: int) -> ChangeResult:
        """«Не та игра»: no page on ZoG for the game until a link is saved (ZoG is not asked). Twice — the same."""
        return await self._zog_page.reject(title_id)

    async def feed(self) -> Feed:
        """The feed: «Скоро» by days, «Позже» and the events of the last week («Недавно»), buttons decided."""
        return await self._feed.feed()

    # --- polling --------------------------------------------------------------------------------

    async def poll_due(self) -> PollReport:
        """Look at every title whose check time has come and queue the events found."""
        return await self._polling.poll_due()

    # --- delivery -------------------------------------------------------------------------------

    async def deliver_pending(
        self, *, now: datetime | None = None, only: frozenset[int] | None = None, force: bool = False
    ) -> DeliveryReport:
        """Send what the delivery rules let out at this moment; a failed send stays queued."""
        return await self._deliveries.deliver_pending(now=now, only=only, force=force)

    async def summary_now(self) -> SummaryResult:
        """«Сводка сейчас»: everything waiting goes out in one summary at once, whatever the hour."""
        return await self._deliveries.summary_now()

    async def finish_sends(self, timeout: float) -> bool:
        """Wait up to `timeout` s for the sends running now (each with its record); True when none is left."""
        return await self._deliveries.finish_sends(timeout)

    # --- test events ----------------------------------------------------------------------------

    def register_test_sample(self, sample: TestSample) -> None:
        self._samples.register(sample)

    def test_samples(self) -> list[TestSample]:
        return self._samples.samples()

    async def send_test_event(self, sample_id: str, at: datetime | None = None) -> TestEventResult:
        """Create a fresh sample of the given id and deliver it, at once or as if `at` were now."""
        return await self._samples.send_test_event(sample_id, at)

    async def delivery_check_moment(self, check: DeliveryCheck) -> datetime:
        """The next moment of the delivery check on the owner's clock, as an aware moment."""
        return await self._samples.delivery_check_moment(check)

    async def delivery_check(self, check_id: str) -> DeliveryCheckResult:
        """«Проверка правил доставки»: the sample as if the check moment were now, and what the rules did."""
        return await self._samples.delivery_check(check_id)

    async def record_login_report(
        self, event_type: str, unique: str, device: str, address: str | None, moment: datetime
    ) -> int | None:
        """Queue the login report of a fact, its facts and moment (worded at the send); None: reported already."""
        return await self._logins.record(event_type, unique, device, address, moment)

    # --- copies of the database ------------------------------------------------------------------

    async def backup_block(self, host: str = "") -> BackupBlock:
        """The lines of the Settings block «Копии и выгрузка» for a page opened at `host`."""
        return await self._backups.block(host)

    async def make_backup_now(self) -> str:
        """«Сделать копию сейчас»: a manual copy under the lock of the daily one; returns the notice for the page."""
        return await self._backups.press()

    async def backup_database(self) -> None:
        """The scheduler's job: a daily copy when it is due; a failed one is queued as the event `backup_failed`."""
        await self._backups.hourly()

    async def drive_sign_in(self, host: str) -> SignInStep:
        """«Подключить Google Drive» on a page opened at `host`: where to send the owner, or the notice."""
        return await self._drive.sign_in(host)

    async def drive_signed_in(self, answer: Mapping[str, str]) -> str:
        """Google sent the owner back with `answer` (the query): the notice for Settings, "" for none."""
        return await self._drive.signed_in(answer)

    async def drive_sign_out(self) -> str:
        """«Отключить Google Drive»: revoked at Google, the files removed; the notice."""
        return await self._drive.sign_out()

    async def export_list(self) -> ExportFile:
        """«Список (CSV)»: the file `tracker-list-<date>.csv`, one line per title, the archive too."""
        return await self._exports.list_file()

    async def export_all(self) -> ExportFile:
        """«Всё (JSON)»: the file `tracker-all-<date>.json`, the owner's data whole."""
        return await self._exports.all_file()

    # --- «Входящие» -----------------------------------------------------------------------------

    async def take_in(self, message: IncomingMessage) -> TakeIn:
        """Write a message of the owner as an inbox item before anything is answered."""
        return await self._inbox.take_in(message)

    async def keep_inbox_picture(self, item_id: int, picture: InboxPicture, content: bytes) -> None:
        """The picture of the post of an item, a JPEG; the first one of an item stays."""
        await self._pictures.keep(item_id, picture, content)

    async def inbox_picture(self, item_id: int) -> bytes | None:
        """The JPEG of the post of an item; None when there is none."""
        return await self._pictures.content(item_id)

    async def inbox_pause_over(self, item_id: int) -> InboxReply:
        """The pause after the last message of an item is over: its variants, or «Что это?»."""
        return await self._answers.pause_over(item_id)

    async def inbox_unanswered(self) -> list[int]:
        """The waiting items of the last 12 hours whose pause got no answer (a restart): asked at the bot's start."""
        return await self._inbox.unanswered()

    async def answer_kind(self, item_id: int, kind: TitleKind) -> InboxReply:
        """The kind the owner chose for an item: its list of variants, or «Входящие»."""
        return await self._answers.answer_kind(item_id, kind)

    async def add_offer(self, item_id: int, number: int) -> InboxReply:
        """The title of a variant of an item is added; the item stays, more can be added from it."""
        return await self._answers.add_offer(item_id, number)

    async def end_inbox_item(self, item_id: int) -> InboxReply:
        """«Готово» (something added: the item is closed) or «Ничего из этого» (to «Входящие» «не выбрано»)."""
        return await self._inbox.end(item_id)

    async def forget_inbox_item(self, item_id: int, ending: InboxEnding = InboxEnding.REMOVED) -> bool:
        """«🗑 Не сохранять» (`NOT_SAVED`) and «Убрать»: the item is closed. False when there was none any more."""
        return await self._inbox.forget(item_id, ending)

    async def resolve_inbox(
        self, item_id: int, title_id: int | None = None, query: str = "", ending: InboxEnding = InboxEnding.ADDED
    ) -> None:
        """This title of the list, found in the Поиск by `query`, closes the item (`THIS_ONE`: «Это оно»); an item gone
        already is no error."""
        await self._inbox.forget(item_id, ending, title_id=title_id, query=query)

    async def restore_inbox_item(self, item_id: int) -> bool:
        """«Вернуть»: a closed item is in «Входящие» again. False when its hour is over or there is none."""
        return await self._inbox.restore(item_id)

    async def inbox_item(self, item_id: int) -> InboxEntry | None:
        """One item, whatever its state; None when it is gone (its buttons answer «Эта запись уже разобрана.»)."""
        return await self._inbox.item(item_id)

    async def inbox_items(self) -> list[InboxEntry]:
        """The items in «Входящие», the newest arrival first; the waiting one is in the chat, not here."""
        return await self._inbox.items()

    async def inbox_count(self) -> int:
        """How many items are in «Входящие»."""
        return await self._inbox.count()

    async def expire_inbox(self) -> int:
        """Items that waited 12 hours go to «Входящие» «без ответа», silently; those closed an hour ago are deleted."""
        return await self._inbox.expire()
