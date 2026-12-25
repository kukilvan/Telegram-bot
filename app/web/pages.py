"""What every page shares: the page, a fragment, the answer to a press, the notice for the next page, «the title is gone»
and the net under an unexpected error with its error details.

A page behind the sign-in carries the menu (with the badge of «Входящие»), the Telegram warning and the notice; the
page heading is the page template's own block (spec 4 of 9.2c · 1). The pages reach all of it through
`request.app.state.web` (`WebContext`), so a page module has a router of its own and needs nothing built for it."""

import functools
import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING

from fastapi import Request, Response
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException

from app.config import AppUrl
from app.language import Phrase, say
from app.tracker.core import BadExternalId, SourceFailed, TitleNotFound, Tracker, UnknownKind
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.web import faults
from app.web.menu import with_inbox_count
from app.web.sessions import SignIns
from app.web.status_line import TELEGRAM_DOWN

if TYPE_CHECKING:
    from app.web.menu import Section
    from app.web.small_posters import SmallPosters

NOTICE_KEY = "notice"
NOTICE_LIMIT = 300  # the session lives in a cookie
TITLE_GONE = Phrase("Этого тайтла больше нет в списке", "This title is no longer in the list")
# the plain answer when even the page fails
FAILED = Phrase("Не получилось. Попробуйте ещё раз; подробности — в журнале", "That did not work. Try again; details are in the log")
FAILED_TEXT = Phrase(
    "Попробуйте ещё раз. Если ошибка повторяется — скопируйте сведения о ней и отправьте в проект трекера в приложении "
    "Claude.",
    "Try again. If the error repeats, copy its details and send them to the tracker project in the Claude app.",
)
# the error line of a press, then «. Обновить»; without that address FAILED_AGAIN
FAILED_LINE = Phrase("Не получилось", "That did not work")
FAILED_AGAIN = Phrase("Не получилось. Попробуйте ещё раз", "That did not work. Try again")
NO_SUCH_KIND = Phrase("Такого типа нет", "There is no such type")
REFRESH = Phrase("Обновить", "Reload")
MAX_ID_DIGITS = 12  # a longer number in an address is no title or season of ours


@dataclass(frozen=True)
class WebContext:
    """What `create_web_app` hands to the pages."""

    templates: Jinja2Templates
    tracker: Tracker | None
    now: Callable[[], datetime]  # the wall clock (aware) the status text of Settings compares with
    signed_in: Callable[[Request], bool]
    sections: "Sequence[Section]"
    telegram_down: Callable[[], bool] = lambda: False  # whether the bot has no connection to Telegram (the runtime knows)
    app_url: AppUrl = AppUrl()  # what APP_URL says, read once at start (the line of Settings)
    web_host: str = ""  # the environment variable WEB_HOST: «0.0.0.0» opens the web to the home network
    sign_ins: SignIns = field(default_factory=lambda: SignIns(None))  # the sign-ins (`data/web_login.json`)
    fault_book: faults.FaultBook = field(default_factory=faults.FaultBook)  # the unexpected errors since the start
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))  # when the app was made
    shikimori_site: str | None = None  # the site of SHIKIMORI_BASE_URL: the card's «Открыть в Shikimori» leads there
    small_posters: "SmallPosters | None" = None  # the posters of Shikimori the app gives itself; None: the site gives them
    language_changed: Callable[[], None] = lambda: None  # a choice of Settings changed the language (the bot tells the owner)


class Kind(Enum):
    """The kind of a button of a message page (spec 3.1 of 9.2c · 1)."""

    MAIN = "main"
    SECONDARY = "secondary"


@dataclass(frozen=True)
class Button:
    """A link that looks like a button, on a message page: the template draws it as it is."""

    address: str
    caption: str
    kind: Kind = Kind.MAIN
    icon: str = ""  # a name of `icons.html`; empty: none


FEED = "/"


def report_source_failure(kind: TitleKind, exc: SourceFailed, doing: str) -> str:
    """The source of the kind did not answer: writes to the log what `doing` was and the cause, and returns the sentence
    for the owner that names the source (any cause: the exact one is in the log)."""
    logging.warning("web %s: %s failed: %r", doing, exc, exc.__cause__)
    name = KINDS[kind].source_name
    return say(f"Не удалось связаться с {name}. Попробуйте чуть позже", f"Could not reach {name}. Try a bit later")


# a number no source has (`BadExternalId`)
NO_SUCH_NUMBER = Phrase("Такого номера тайтла не бывает. Поищите заново", "There is no title with such a number. Search again")


def not_found(kind: TitleKind) -> str:
    name = KINDS[kind].source_name
    return say(f"{name} больше не знает этот тайтл. Поищите заново", f"{name} does not know this title anymore. Search again")


async def try_follow(request: Request, kind: str, external_id: str) -> str:
    """«Следить» at a sequel, an expansion or a game of the series (the card and the feed press it): asks the core and
    returns the sentence of what went wrong, or an empty string when the title joined the list. A source that did not
    answer is written to the log."""
    try:
        await tracker_of(request).follow(kind, external_id)
    except (UnknownKind, KeyError):  # no such kind, or one that announces nothing or has no source
        return str(NO_SUCH_KIND)
    except BadExternalId:  # before `TitleNotFound`, which it is
        return str(NO_SUCH_NUMBER)
    except TitleNotFound:
        return not_found(TitleKind(kind))
    except SourceFailed as exc:
        return report_source_failure(TitleKind(kind), exc, "follow")
    return ""


def context_of(request: Request) -> WebContext:
    return request.app.state.web


def tracker_of(request: Request) -> Tracker:
    """The core the page asks. A web app made without one has only the pages that need none."""
    tracker = context_of(request).tracker
    if tracker is None:
        raise RuntimeError("the web app has no tracker")
    return tracker


def is_id(number: int) -> bool:
    """Whether a number of an address (a title, a season) can be one of ours. A longer one is no title, and the database
    cannot be asked about it: the core is not asked, and the page says the title is gone (KI-25)."""
    return 0 <= number < 10**MAX_ID_DIGITS


def number_of(raw: str | None) -> int | None:
    """A number of ours from a field or an address; anything that cannot be one is none."""
    if not raw or not raw.isascii() or not raw.isdigit():
        return None
    number = int(raw)
    return number if is_id(number) else None


def is_htmx(request: Request) -> bool:
    """A press that waits for a fragment, not for a page."""
    return request.headers.get("hx-request") == "true"


def telegram_note(request: Request) -> str:
    """The sentence «Бот не подключён к Telegram…» while the bot is not connected, an empty string otherwise."""
    return str(TELEGRAM_DOWN) if context_of(request).telegram_down() else ""


async def inbox_count(request: Request) -> int | None:
    """How many items wait in «Входящие», for the number of the menu. None: no core, or it could not be read (the log
    says so): the menu must not take the page down."""
    tracker = context_of(request).tracker
    if tracker is None:
        return None
    try:
        return await tracker.inbox_count()
    except Exception as exc:
        logging.warning("web: no number of «Входящие» for the menu: %r", exc)
        return None


def menu_of(request: Request, count: int | None) -> "Sequence[Section]":
    """The menu with the badge of «Входящие» for `count` (none for 0 or None)."""
    return with_inbox_count(context_of(request).sections, count)


async def page(request: Request, name: str, *, status_code: int = 200, **context: object) -> Response:
    """A whole page. The menu, the Telegram warning and the notice belong to the pages behind the sign-in."""
    web = context_of(request)
    context.setdefault("signed_in", web.signed_in(request))
    if context["signed_in"]:
        context.setdefault("current", "")
        context["telegram_note"] = telegram_note(request)
        context["sections"] = menu_of(request, await inbox_count(request))
        context["notice"] = _take_notice(request)
    return web.templates.TemplateResponse(request, name, context, status_code=status_code)


def fragment(request: Request, name: str, *, status_code: int = 200, **context: object) -> Response:
    """A piece of a page, for HTMX to put in its place."""
    return context_of(request).templates.TemplateResponse(request, name, context, status_code=status_code)


async def message_page(
    request: Request, heading: str, text: str, status_code: int, *, buttons: Sequence[Button] = ()
) -> Response:
    """The common page with a heading, a sentence and its buttons (spec 6.2): in the card under the menu when signed in,
    a card in the middle of the screen otherwise."""
    return await page(request, "message.html", status_code=status_code, heading=heading, text=text, buttons=buttons)


def to_feed(kind: Kind = Kind.MAIN) -> Button:
    return Button(FEED, say("На Ленту", "To the Feed"), kind)


def notify(request: Request, text: str) -> None:
    """A line for the next page: shown once, then gone. It goes through the session and not the address, so a reload
    or a bookmark does not repeat it."""
    request.session[NOTICE_KEY] = text[:NOTICE_LIMIT]


def _take_notice(request: Request) -> str:
    return request.session.pop(NOTICE_KEY, "") if "session" in request.scope else ""


def go(request: Request, address: str) -> Response:
    """The way on after a press (a title added or deleted). HTMX is sent by a header, a plain form by a 303."""
    if is_htmx(request):
        return Response(status_code=200, headers={"HX-Redirect": address})
    return RedirectResponse(address, status_code=303)


async def answer(request: Request, address: str, make: Callable[[], Awaitable[Response]]) -> Response:
    """The answer to a press on a page. HTMX gets the fragment `make` builds, and a `200` even when the fragment is
    an error («the title is gone»): HTMX 2 does not show a `4xx` or `5xx`. A plain form gets a 303 back to the page."""
    if is_htmx(request):
        return await make()
    return RedirectResponse(address, status_code=303)


async def title_gone(request: Request, text: str | None = None) -> Response:
    """The title was deleted somewhere else (in the bot, in another tab) while its card stayed open."""
    address = str(request.app.url_path_for("list"))
    text = str(TITLE_GONE) if text is None else text
    open_list = say("Открыть Список", "Open the List")
    if is_htmx(request):
        return fragment(request, "title_gone.html", text=text, link=(address, open_list))
    buttons = (to_feed(), Button(address, open_list, Kind.SECONDARY))
    return await message_page(request, say("Тайтла нет", "No such title"), text, 404, buttons=buttons)


def fault_of(request: Request, exc: BaseException) -> faults.Fault:
    """Counts an unexpected error and writes its details (spec 7)."""
    web = context_of(request)
    return faults.describe(exc, faults.asked(request), web.fault_book, web.started_at, web.now())


def renew_address(request: Request, refresh: str | None = None) -> str | None:
    """The address of «Обновить» (spec 7.5): the page of the route, else the page a press came from (our own host), else
    the address of a plain `GET`; None: there is nothing to renew."""
    if refresh is not None:
        return refresh
    if page := faults.page_of(request):
        return page
    if request.method == "GET" and not request.headers.get("hx-request"):
        return request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return None


async def failed(request: Request, fault: faults.Fault, refresh: str | None = None, *, whole: bool = False) -> Response:
    """«Не получилось» with the error details (spec 7.5, 7.6): a press gets the error line, «Обновить» when there is an
    address to renew and the two link buttons; a page (`whole`: even for a press, as the 500 handler answers) gets
    «Обновить», «На Ленту» and the block «Сведения для Claude». `refresh` is the page of the route
    (`guarded_with_refresh`)."""
    address = renew_address(request, refresh)
    if is_htmx(request) and not whole:
        text, link = (str(FAILED_LINE), (address, str(REFRESH))) if address else (str(FAILED_AGAIN), None)
        return fragment(request, "failed.html", fault=fault, text=text, link=link)
    buttons = [Button(address, str(REFRESH), icon="refresh"), to_feed(Kind.SECONDARY)] if address else [to_feed()]
    return await page(
        request, "message.html", status_code=500, heading=str(FAILED_LINE), text=str(FAILED_TEXT), buttons=buttons, fault=fault
    )


def _under_net(
    handler: Callable[..., Awaitable[Response]], refresh: tuple[str, ...] | None
) -> Callable[..., Awaitable[Response]]:
    @functools.wraps(handler)
    async def wrapper(request: Request, *args: object, **kwargs: object) -> Response:
        try:
            return await handler(request, *args, **kwargs)
        except HTTPException:
            raise
        except Exception as exc:
            fault = fault_of(request, exc)
            logging.exception("web: unexpected error %s in %s %s", fault.code, request.method, request.url.path)
            address = None
            if refresh is not None:
                name, *names = refresh
                address = str(request.app.url_path_for(name, **{n: request.path_params[n] for n in names}))
            return await failed(request, fault, address)

    return wrapper


def guarded(handler: Callable[..., Awaitable[Response]]) -> Callable[..., Awaitable[Response]]:
    """A handler under the net: an error nobody expected goes to the log with its code and traceback, and the owner gets
    «Не получилось» with the error details (a fragment for HTMX, a page with a `500` otherwise) instead of an empty
    place. What the framework itself answers with (`HTTPException`) is let through."""
    return _under_net(handler, None)


def guarded_with_refresh(route: str, *params: str) -> Callable[[Callable[..., Awaitable[Response]]], Callable[..., Awaitable[Response]]]:
    """`guarded`, and «Обновить» leads to the page of the route `route` (its address takes the path parameters `params`
    of the request, such as the number of the title)."""
    return lambda handler: _under_net(handler, (route, *params))
