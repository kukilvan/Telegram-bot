"""Process entry point, `python -m app.main`: the bot, the scheduler and the web in one process (ADR 0007).

Order: log → language (`app/language.py`) → settings → database → tracker core → web server → scheduler → bot → watchdog
(the last four start in `app/runtime.py`). A failure before the work begins exits with code 1 and is reported to the
owner in Telegram: the same failure at once and then once a day, while Docker starts the process again every minute
(`app/startup_report.py`).
"""

import asyncio
import logging
import os
import sys
import time
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import datetime as dt, timezone
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.utils.token import TokenValidationError, validate_token
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app import language
from app.bot.app_links import AppLinks
from app.bot.error_handler import send_startup_error_sync
from app.bot.language_notice import LanguageNotice
from app.bot.main import add_jobs, build_dispatcher
from app.bot.runtime_watch import GetUpdatesWatch, RunningUpdates
from app.bot.tracker_handlers import MALFORMED_TOKEN, TelegramSender, bot_commands
from app.config import AppUrl, Settings, get_settings, launch_language, time_zone_of
from app.language import Phrase, both_texts
from app.providers.anilist import AniListProvider
from app.providers.google_drive import GoogleDriveApi
from app.providers.igdb import IGDBProvider
from app.providers.playstation import PlayStationProvider
from app.providers.shikimori import ShikimoriClient
from app.providers.shikimori_pictures import ShikimoriPictures
from app.providers.steam import SteamProvider
from app.providers.tmdb import TMDbProvider
from app.providers.zog import ZogProvider
from app.runtime import Health, Runtime
from app.startup_report import forget_failure, report_failure
from app.tracker.core import DriveSettings, DriveSetup, Tracker, shikimori_site
from app.tracker.db import TRACKER_DATABASE_URL, create_session_factory, database_file
from app.tracker.google_drive import MIN_PASSWORD_LENGTH as MIN_BACKUP_PASSWORD_LENGTH
from app.tracker.models import TitleKind
from app.tracker.sources.igdb_follow_ups import IgdbFollowUpSource
from app.tracker.sources.igdb_games import IgdbGameSource
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.steam_languages import SteamLanguageSource
from app.tracker.sources.steam_library import SteamLibrarySource
from app.tracker.sources.steam_prices import SteamPriceSource
from app.tracker.sources.steam_wishlist import SteamWishlistSource
from app.tracker.sources.tmdb_find import TmdbFindSource
from app.tracker.sources.tmdb_movies import TmdbMovieSource
from app.tracker.sources.tmdb_sequels import TmdbSequelSource
from app.tracker.sources.tmdb_series import TmdbSeriesSource
from app.utils.logging_config import setup_logging
from app.web import MIN_PASSWORD_LENGTH, create_web_app, web_server
from app.web.posters import image_sources
from app.web.proxy import parse_trusted_proxies

WEB_PORT = 8080  # inside the process; the port on the PC is docker compose's business
# Not the owner's setting (not in .env.example): run from .venv on Windows the web must not open to the whole home
# network, so the default is this PC only; the Docker image sets 0.0.0.0
WEB_BIND_HOST = "WEB_BIND_HOST"
WEB_HOST = "WEB_HOST"  # the owner's setting that opens the web to the home network (docker compose reads it; the process sees it too)
WEB_STOP_GRACE_SECONDS = 5  # the started requests get this long on stop
HANDLER_GRACE = 10  # the started bot presses get this long on stop, at the same time as the web's 5 s (KI-9)
SEND_DEADLINE = 35  # the running sends get until this long after the stop began, then the session to Telegram closes (KI-78)
# ... and at least this long, however late the stop comes to the sends (KI-5). The worst case: presses 10, jobs 16, then
# the sends until SEND_DEADLINE — the stop takes about 36 s of the 45 Docker waits (`stop_grace_period`)
SEND_FLOOR = 5
WEB_SECRET_FILE = Path("data") / "web_secret"  # the key that signs the session cookie (next to the database)
WEB_LOGIN_FILE = Path("data") / "web_login.json"  # the web sign-ins, the last login and the lock (ADR 0014)
STARTUP_FAILURE_FILE = Path("data") / "startup_failure.json"  # the last failure before the start and its report
EMPTY_ALLOWLIST = Phrase(
    "ALLOWED_TELEGRAM_USER_IDS пуст: бот не запускается открытым для всех. "
    "Впишите в .env свой номер Telegram (узнать — @userinfobot)",
    "ALLOWED_TELEGRAM_USER_IDS is empty: the bot does not start open to everyone. "
    "Put your Telegram number into .env (@userinfobot tells it)",
)


class TelegramPart:
    """The bot part of the runtime: aiogram's long polling without its own signal handling. Without a bot (a malformed
    token) every connect fails with the same words, and the runtime tries again by its rules. On stop it gives the
    started presses (`running`) and the running sends of the queue (`finish_sends`) their time."""

    def __init__(
        self,
        bot: Bot | None,
        dispatcher: Dispatcher,
        running: RunningUpdates,
        finish_sends: Callable[[float], Awaitable[bool]],
        *,
        handler_grace: float = HANDLER_GRACE,
        clock: Callable[[], float] = time.monotonic,  # the clock of the moment `close` is given
    ) -> None:
        self._bot = bot
        self._dispatcher = dispatcher
        self._running = running
        self._finish_sends = finish_sends
        self._handler_grace = handler_grace
        self._clock = clock
        self._receiving_began: Callable[[], None] = lambda: None
        # once, not per attempt: the dispatcher keeps its handlers
        dispatcher.startup.register(self._on_startup)

    async def connect(self) -> None:
        if self._bot is None:
            raise RuntimeError(MALFORMED_TOKEN)
        me = await self._bot.me()
        logging.info("Bot started as @%s", me.username)
        await self._bot.set_my_commands(bot_commands())

    async def receive(self, started: Callable[[], None]) -> None:
        # aiogram's `startup` comes after its preparation, right before it asks Telegram for messages
        self._receiving_began = started
        # The session stays open between the attempts: the queue sends events through it (`TelegramSender`)
        await self._dispatcher.start_polling(self._bot, handle_signals=False, close_bot_session=False)

    async def _on_startup(self) -> None:
        self._receiving_began()

    async def stop(self) -> None:
        with suppress(RuntimeError):  # "Polling is not started": the bot is connecting or waiting to connect again
            await self._dispatcher.stop_polling()
        # aiogram does not wait for the presses it started; those still running are left to end by themselves
        left = await self._running.wait(self._handler_grace)
        if left:
            logging.warning("stopping: %d presses in the bot did not end within %g s", left, self._handler_grace)

    async def close(self, stop_began: float) -> None:
        # the sends first (the web's too): a send cut by the closed session would come again after the start
        left = stop_began + SEND_DEADLINE - self._clock()
        await self._finish_sends(round(max(SEND_FLOOR, left), 1))  # rounded for the warning that names it
        if self._bot is not None:
            await self._bot.session.close()


def telegram_bot(token: str) -> Bot | None:
    """The bot, or None when aiogram refuses the token (empty, no `:`, a space…): the process goes on without it, the
    web and the polling of sources work. The token itself is never logged."""
    try:
        validate_token(token)
    except TokenValidationError:
        logging.error(MALFORMED_TOKEN)
        return None
    return Bot(token=token)


def app_links(app_url: AppUrl) -> AppLinks | None:
    """Link mode (the links of the bot lead to the app) with a valid address, chat mode (None) without one; says which
    in the log. The address itself is not logged."""
    if app_url.address is not None:
        logging.info("APP_URL: the links of the bot lead to the app")
        return AppLinks(app_url.address)
    if app_url.reason is not None:
        logging.warning(
            "APP_URL: %s — the address is not used, the Card buttons show the card in the chat",
            both_texts(app_url.reason)[1],  # the log is in English
        )
    return None


def build_tracker(settings: Settings, bot: Bot | None, links: AppLinks | None = None) -> Tracker:
    """The tracker core with its sources; the database is migrated (and copied first) here."""
    tmdb = TMDbProvider()
    # one client for the Russian texts of a game being added, its prices, the wishlist and the library, which needs the key
    steam = SteamProvider(settings.steam_api_key)
    # one client for the games and their expansions and sequels: one pace for every request to IGDB
    igdb = IGDBProvider(settings.igdb_client_id, settings.igdb_client_secret)

    def clock() -> dt:  # the core's clock, shared with the sources that compare with today (the airings, the trailers)
        return dt.now(tz=timezone.utc)

    games = IgdbGameSource(igdb, steam, clock)  # the source of the games and the one that knows the companies

    return Tracker(
        create_session_factory(),
        clock=clock,
        sender=TelegramSender(bot, settings.owner_chat, links),
        sources={
            TitleKind.MOVIE: TmdbMovieSource(tmdb, clock),
            TitleKind.SERIES: TmdbSeriesSource(tmdb, clock),
            TitleKind.ANIME: ShikimoriAnimeSource(ShikimoriClient(), AniListProvider(), clock),
            # without the keys of IGDB both sources of it are «not connected»: they ask nothing and say so
            TitleKind.GAME: games,
        },
        sequel_sources={TitleKind.MOVIE: TmdbSequelSource(tmdb)},
        default_tz=time_zone_of(settings),
        price_source=SteamPriceSource(steam),
        language_source=SteamLanguageSource(steam),  # Russian in the games: the languages in Steam
        zog_source=ZogProvider(),  # fan Russian in the games: their pages on ZoG
        follow_up_source=IgdbFollowUpSource(igdb),
        imdb_source=TmdbFindSource(tmdb),  # the IMDb links sent to the bot
        company_source=games,  # the companies among the names of a post are not searched
        playstation_source=PlayStationProvider(),  # the page of a concept, asked at a click on the web link
        wishlist_source=SteamWishlistSource(steam),  # the owner's wishlist in Steam, by the profile of Settings
        library_source=SteamLibrarySource(steam),  # the owner's library in Steam; without a key it asks nothing
        database_url=TRACKER_DATABASE_URL,  # the copies of this database are made and listed
        drive_settings=DriveSettings(
            settings.google_drive_client_id, settings.google_drive_client_secret, settings.backup_password,
            settings.web_port_number,
        ),
        drive_api=GoogleDriveApi(settings.google_drive_client_id, settings.google_drive_client_secret),
    )


async def main() -> int:
    settings = get_settings()
    logging.info("Starting bot...")

    allowed_ids = settings.allowed_telegram_user_ids
    if not allowed_ids:
        raise RuntimeError(str(EMPTY_ALLOWLIST))  # a failure before the start, reported as any other
    if settings.owner_chat_id.strip() and settings.owner_chat_id_number is None:
        logging.warning("OWNER_CHAT_ID is not a number; messages for the owner go to the first allowed user")

    if len(settings.web_password) < MIN_PASSWORD_LENGTH:
        logging.warning("WEB_PASSWORD is not set or is shorter than %s characters: signing in to the web is closed", MIN_PASSWORD_LENGTH)

    app_url = settings.app_url_reading  # read once: the bot's links and the line of Settings
    links = app_links(app_url)
    bot = telegram_bot(settings.telegram_bot_token)
    tracker = build_tracker(settings, bot, links)
    await tracker.follow_language()  # a language changed by `.env` or a restored base: before a message goes out
    if tracker.drive_settings.setup is DriveSetup.NO_PASSWORD:
        logging.warning(
            "BACKUP_PASSWORD is not set or is shorter than %s characters: the Google Drive copy will not turn on", MIN_BACKUP_PASSWORD_LENGTH
        )

    health = Health()
    host = os.environ.get(WEB_BIND_HOST, "").strip() or "127.0.0.1"
    site = shikimori_site(settings.shikimori_base_url)  # without a valid one the web shows the posters as they are stored
    pictures = ShikimoriPictures(site, settings.shikimori_user_agent) if site is not None else None
    web_app = create_web_app(
        health=health.report, password=settings.web_password, secret_file=WEB_SECRET_FILE, login_file=WEB_LOGIN_FILE,
        tracker=tracker,
        image_sources=image_sources(settings.shikimori_base_url), telegram_down=lambda: health.telegram_down,
        app_url=app_url, web_host=os.environ.get(WEB_HOST, "").strip(), shikimori_base_url=settings.shikimori_base_url,
        pictures=pictures, on_language_change=LanguageNotice(bot, settings.owner_chat, links).changed,
    )
    proxies = parse_trusted_proxies(settings.trusted_proxies)
    for item in proxies.skipped:
        logging.warning("TRUSTED_PROXIES: %r is neither an address nor a network, skipped", item)
    server = web_server(
        web_app, host=host, port=WEB_PORT, stop_grace=WEB_STOP_GRACE_SECONDS, trusted_proxies=proxies.items
    )
    scheduler = AsyncIOScheduler()
    add_jobs(scheduler, tracker)

    def telegram_down(down: bool) -> None:
        health.telegram_down = down

    if bot is not None:  # the web's line «Бот не подключён к Telegram» follows the answers to getUpdates (KI-33)
        bot.session.middleware(GetUpdatesWatch(telegram_down))
    running = RunningUpdates()
    dispatcher = build_dispatcher(
        tracker, allowed_ids, links, settings.shikimori_base_url, running, owner_chat=settings.owner_chat
    )
    runtime = Runtime(
        web=server, scheduler=scheduler, bot=TelegramPart(bot, dispatcher, running, tracker.finish_sends), health=health,
    )
    forget_failure(STARTUP_FAILURE_FILE)  # everything is assembled: the start succeeded
    try:
        return await runtime.run()
    finally:
        if pictures is not None:
            await pictures.close()


def report_startup_error(exc: BaseException) -> None:
    """Send the failure to the owner over plain HTTP (the bot may not be up), if it is due; best effort. Nowhere to
    send it (the settings do not read, no owner's chat) — no report, and the record of the failure stays as it is."""
    try:
        settings = get_settings()
    except Exception:
        return  # the failure is the settings themselves: run() has logged it
    chat = settings.owner_chat
    if chat is None:
        return
    try:
        report_failure(
            exc,
            send=lambda heading: send_startup_error_sync(settings.telegram_bot_token, chat, exc, heading),
            file=STARTUP_FAILURE_FILE,
            now=dt.now(tz=timezone.utc),
        )
    except Exception:
        logging.exception("the report of the failed start was not sent")  # it must not hide the failure itself


def run() -> int:
    setup_logging(level="INFO")
    try:
        language.start(database_file(), launch_language())  # before the settings: a failed start is told in it
        return asyncio.run(main())
    except KeyboardInterrupt:
        # Windows, Ctrl+C before the parts started or a second Ctrl+C during the stop: leave quietly
        logging.info("stopped")
        return 0
    except Exception as exc:
        logging.critical("the start failed", exc_info=True)
        report_startup_error(exc)
        return 1


if __name__ == "__main__":
    sys.exit(run())
