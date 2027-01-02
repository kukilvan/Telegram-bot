"""The FastAPI app, assembled: the login and the guard in front of every address, the security headers, the pages
behind them. Each section has a module and a router of its own; `create_web_app` only puts them together."""

import logging
import mimetypes
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import AppUrl
from app.language import Phrase, current, say
from app.tracker.core import PosterSize, Tracker, shikimori_site
from app.web import (
    archive, auth, card, drive_sign_in, feed, frame, inbox, pages, search, search_preview, settings, settings_sign_in,
    settings_translation, settings_wishlist, small_posters, title_list,
)
from app.web.address_line import OPEN_TO_NETWORK
from app.web.devices import device_words
from app.web.hosts import AllowedHosts, HostRules
from app.web.login_report import LoginReporter
from app.web.menu import OPEN_ADDRESSES, SECTIONS
from app.web.pages import WebContext
from app.web.posters import picture_address
from app.web.proxy import is_https, public_address
from app.web.sessions import SessionCookies, SignIns
from app.web.static_files import Static, static_address

HERE = Path(__file__).resolve().parent
mimetypes.add_type("application/manifest+json", ".webmanifest")  # the installed app's file: not every system knows it
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}
NOT_CONFIGURED = Phrase(
    "Вход в приложение не настроен: добавьте в файл .env строку WEB_PASSWORD=… (не короче 8 символов) и запустите "
    ".\\start-bot.ps1",
    "Sign-in to the app is not set up: add a line WEB_PASSWORD=… (at least 8 characters) to the .env file and run "
    ".\\start-bot.ps1",
)


def _is_open(path: str, *, always: bool = False) -> bool:
    """Whether the address needs no sign-in (`always`: and no configured password either), by `OPEN_ADDRESSES`.
    Everything else, even an address that does not exist, is closed — a new page needs no change here."""
    return any(
        (path.startswith(name) if name.endswith("/") else path == name) and (flag or not always)
        for name, flag in OPEN_ADDRESSES
    )


class HeadAsGet:
    """`HEAD` for every address that answers `GET`: the same code and headers, no body. Done here once and not at every
    route (FastAPI routes of `GET` do not take `HEAD`); an external monitor asks `/health` this way."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "HEAD":
            await self.app(scope, receive, send)
            return

        async def without_body(message: Message) -> None:
            if message["type"] == "http.response.body":
                message = {"type": "http.response.body", "body": b"", "more_body": message.get("more_body", False)}
            await send(message)

        await self.app({**scope, "method": "GET"}, receive, without_body)


def create_web_app(
    *,
    health: Callable[[], tuple[int, dict[str, object]]],
    password: str = "",
    secret_file: Path | None = None,
    login_file: Path | None = None,
    clock: Callable[[], float] = time.time,
    tracker: Tracker | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    image_sources: Sequence[str] = (),
    telegram_down: Callable[[], bool] = lambda: False,
    app_url: AppUrl = AppUrl(),
    web_host: str = "",
    shikimori_base_url: str = "",
    pictures: small_posters.PictureSource | None = None,
    on_language_change: Callable[[], None] = lambda: None,
) -> FastAPI:
    """The web app. `health` is the process's own report (`Health.report`): it reads neither the database nor the
    network, so `/health` answers even when they are slow. `password` is WEB_PASSWORD (without it, or when it is
    short, the login is closed); `secret_file` keeps the key that signs the session cookie, `login_file` the sign-ins,
    the last login and the lock (`data/web_login.json`; None: in memory only); `clock` is the wall clock in UTC seconds
    they run on. `tracker` is the one door into the core (without it the status text of Settings has no data);
    `now` is the wall clock (aware) that text compares with. `image_sources` are the sites pictures may be loaded
    from (`posters.image_sources`); without them the page loads none. `telegram_down` tells whether the bot has no
    connection to Telegram (the warning at the top of every page, `frame`); the web knows nothing of the runtime or of aiogram.
    `app_url` is what APP_URL said and `web_host` the environment variable WEB_HOST, both read by `app.main` (the line of
    Settings about the address, and the names the web answers under: `AllowedHosts`). `shikimori_base_url` is
    SHIKIMORI_BASE_URL: the posters of Shikimori are shown from its site, wherever they were stored (KI-21), and the card's
    «Открыть в Shikimori» leads to it. `pictures` loads the originals of those posters, which the app gives small from its own
    address (`small_posters`, ADR 0025); the caller closes it. Without it, or without a valid site, they come from the site.
    `on_language_change` is called after a choice of Settings changed the language; the web knows nothing of the bot."""
    # No /docs, /redoc or /openapi.json: they would describe every address to anyone who asks
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=HERE / "templates")
    configured = auth.login_configured(password)
    key = auth.load_key(secret_file) if configured else b""
    expected = auth.fingerprint(key, password) if configured else ""
    sign_ins = SignIns(login_file if configured else None, clock, auth.login_mark(key, password) if configured else None)
    guard = sign_ins.guard
    reports = LoginReporter(tracker, now)
    security_headers = {**SECURITY_HEADERS}
    if image_sources:
        security_headers["Content-Security-Policy"] += "; img-src 'self' " + " ".join(image_sources)

    def signed_in(request: Request) -> bool:
        # The cookie is signed and has a lifetime (SessionCookies); the fingerprint dies with the password; the sign-in
        # it names must live in the store (KI-8). Outside the session middleware (the foreign-origin answer) nobody is
        # signed in
        return (
            configured and "session" in request.scope and auth.same(request.session.get("pw"), expected)
            and sign_ins.live(request.session.get("sid"))
        )

    site = shikimori_site(shikimori_base_url)
    small = small_posters.SmallPosters(pictures) if pictures is not None and site is not None else None

    def poster_address(stored: str | None, size: PosterSize) -> str | None:
        return picture_address(stored, size, site, small=small is not None)

    templates.env.globals["poster_url"] = poster_address
    templates.env.globals["say"] = say  # a text of a template: `{{ say("Да", "Yes") }}` (ADR 0027)
    templates.env.globals["language"] = current  # the language of now, for `<html lang>`
    templates.env.globals["style_address"] = static_address("style.css")  # read once: the sheet changes only with an update
    templates.env.globals["htmx_address"] = static_address("htmx.min.js")
    templates.env.globals["copy_address"] = static_address("copy.js")  # a script of our own (ADR 0020, 0021)
    templates.env.globals["outside_address"] = static_address("outside.js")  # and the other one (ADR 0024)
    templates.env.globals["tmdb_logo_address"] = static_address("tmdb.svg")  # as TMDb gives it, unchanged (its terms)
    app.state.web = WebContext(
        templates=templates, tracker=tracker, now=now, signed_in=signed_in, sections=SECTIONS, telegram_down=telegram_down,
        app_url=app_url, web_host=web_host, sign_ins=sign_ins, started_at=now(), shikimori_site=site,
        small_posters=small, language_changed=on_language_change,
    )

    async def message(request: Request, heading: str, text: str, status: int, *, to_feed: bool = True) -> Response:
        return await pages.message_page(request, heading, text, status, buttons=(pages.to_feed(),) if to_feed else ())

    async def login_page(
        request: Request, next_address: str, error: str = "", status: int = 200, farewell: str = ""
    ) -> Response:
        return await pages.page(
            request, "login.html", status_code=status, signed_in=False, next=next_address, error=error, farewell=farewell
        )

    async def locked_page(request: Request, next_address: str, seconds: int) -> Response:
        minutes = -(-seconds // 60)
        text = say(
            f"Слишком много неверных попыток. Вход снова откроется через {minutes} мин.",
            f"Too many wrong attempts. Sign-in opens again in {minutes} min.",
        )
        response = await login_page(request, next_address, text, status=429)
        response.headers["Retry-After"] = str(seconds)
        return response

    # Middleware: the one registered last is the outermost. Order of a request: headers and origin → session → guard.

    @app.middleware("http")
    async def guard_sign_in(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        path = request.url.path
        if _is_open(path, always=True):
            return await call_next(request)
        if not configured:
            heading = say("Вход не настроен", "Sign-in is not set up")
            return await message(request, heading, str(NOT_CONFIGURED), 503, to_feed=False)  # nothing opens
        if _is_open(path):
            return await call_next(request)
        if signed_in(request):
            request.session["pw"] = expected  # writing it again makes the middleware send a fresh cookie: 30 days from now
            await sign_ins.touch(request.session["sid"])
            return await call_next(request)
        if request.headers.get("hx-request") or path in frame.FRAGMENTS:
            return Response(status_code=401, headers={"HX-Redirect": "/login"})
        target = "/login"
        if request.method == "GET":
            address = path + (f"?{request.url.query}" if request.url.query else "")
            target += f"?next={quote(address, safe='/')}"
        return RedirectResponse(target, status_code=303)

    app.add_middleware(SessionCookies, key=key or auth.unused_key(), secure=is_https)

    @app.middleware("http")
    async def protect_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        origin = request.headers.get("origin")
        host = request.headers.get("host", "")
        foreign = origin is not None and origin not in (f"http://{host}", f"https://{host}")
        if request.method not in SAFE_METHODS and foreign:
            heading = say("Запрос отклонён", "Request refused")
            text = say("Запрос с чужой страницы отклонён", "A request from another site's page was refused")
            response = await message(request, heading, text, 403)
        else:
            response = await call_next(request)
        policy = response.headers.get("Content-Security-Policy")  # a picture of `/static` has its own
        response.headers.update(security_headers)
        if policy is not None:
            response.headers["Content-Security-Policy"] = policy
        if not _is_open(request.url.path):
            # after the sign-out "Back" must not show a page; only a small poster says for itself that it may be kept
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/health")
    async def health_check() -> JSONResponse:
        status, body = health()
        return JSONResponse(body, status_code=status)

    @app.get("/login")
    async def login_form(request: Request, next: str = "/", out: str = "") -> Response:
        if signed_in(request):
            return RedirectResponse("/", status_code=303)
        farewell = str(settings_sign_in.SIGNED_OUT_EVERYWHERE) if out == settings_sign_in.OUT_EVERYWHERE else ""
        return await login_page(request, auth.safe_next(next), farewell=farewell)

    @app.post("/login")
    async def login(request: Request, password_typed: str = Form("", alias="password"), next: str = Form("/")) -> Response:
        target = auth.safe_next(next)
        address = public_address(request.client.host if request.client else None)  # only behind a trusted proxy (5.2)
        from_address = f" from {address}" if address else ""
        device = device_words(request.headers.get("user-agent", ""))
        seconds = guard.locked_for()
        await sign_ins.save_guard()  # the end of a lock starts the count anew
        if seconds:
            return await locked_page(request, target, seconds)  # the password is not even looked at
        if not auth.password_matches(password_typed.strip(), password):
            left = guard.wrong()
            await sign_ins.save_guard()
            logging.warning("web login: wrong password (%s in a row)%s", guard.wrong_in_a_row, from_address)
            if left == 0:
                logging.warning("web login blocked for %s min", auth.LOCK_SECONDS // 60)
                await reports.locked(guard.state[1], device, address)
                return await locked_page(request, target, guard.locked_for())
            text = say(f"Неверный пароль. До блокировки осталось попыток: {left}", f"Wrong password. Attempts left before the lock: {left}")
            return await login_page(request, target, text, status=401)
        guard.right()  # written with the new sign-in
        sid = await sign_ins.sign_in(device, address, replacing=request.session.get("sid"))
        await reports.logged_in(sid, device, address)
        logging.info("web login: ok%s", from_address)
        request.session.clear()
        request.session.update(pw=expected, sid=sid)
        return RedirectResponse(target, status_code=303)

    @app.post("/logout")
    async def logout(request: Request) -> Response:
        await sign_ins.end(request.session.get("sid"))  # a copy of this cookie no longer works (KI-8)
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    app.include_router(frame.router)
    app.include_router(card.router)
    app.include_router(feed.router)
    app.include_router(archive.router)
    app.include_router(search.router)
    app.include_router(search_preview.router)
    app.include_router(inbox.router)
    app.include_router(small_posters.router)
    app.include_router(title_list.router)
    app.include_router(settings.router)
    app.include_router(settings_sign_in.router)
    app.include_router(drive_sign_in.router)
    app.include_router(settings_wishlist.router)
    app.include_router(settings_translation.router)

    @app.exception_handler(404)
    async def not_found(request: Request, exc: HTTPException) -> Response:
        heading = say("Страница не найдена", "Page not found")
        return await message(request, heading, say("Такого адреса нет.", "There is no such address."), 404)

    @app.exception_handler(405)
    async def not_allowed(request: Request, exc: HTTPException) -> Response:
        # a press-only address opened from the address bar (`/logout`): the common page, and `Allow` as the framework gave it
        heading = say("Так не открывается", "This does not open like that")
        text = say("Этот адрес работает только по кнопке на странице", "This address works only by a button on a page")
        response = await message(request, heading, text, 405)
        response.headers.update(exc.headers or {})
        return response

    @app.exception_handler(Exception)
    async def server_error(request: Request, exc: Exception) -> Response:
        # Runs in the outermost layer of Starlette, outside the middleware above: the headers are put on here. The
        # traceback goes to the log from the server, which gets the exception once this answer is sent; the line here
        # gives it the code of the error details (spec 7.2 of 9.2c · 1)
        try:
            fault = pages.fault_of(request, exc)
            logging.error("web: unexpected error %s in %s %s", fault.code, request.method, request.url.path)
            response = await pages.failed(request, fault, whole=True)
        except Exception:
            logging.exception("web: the page of the 500 could not be built")
            response = PlainTextResponse(str(pages.FAILED), status_code=500)
        response.headers.update({**security_headers, "Cache-Control": "no-store"})
        return response

    # The names the web answers under (KI-12): outside everything else, so a stranger's name reaches no page, no session
    # and not the lock count
    app.add_middleware(
        AllowedHosts, rules=HostRules(app_url.host, web_host.strip() == OPEN_TO_NETWORK), headers=security_headers
    )
    app.add_middleware(HeadAsGet)  # the last one added is the outermost: a `HEAD` is a `GET` for all the layers inside

    app.mount("/static", Static(), name="static")
    return app
