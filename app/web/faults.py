"""The error details of an unexpected error of the web: its code, the count since the start (`FaultBook`) and the text for Claude.

An unexpected error (one that ends in `pages.failed` or the 500 handler; spec 7 of 9.2c · 1) gets a code of four
characters, which its log line carries too, so a session finds the same error in the log. The text says when it
happened, what was asked, where in the code it broke and how many times since the start, masked like a message to
Telegram (`mask_secrets`: the text leaves the log, rule 4) and capped. Nothing else of the request goes in: no cookies,
headers or form values. The book lives in memory: a restart empties it, as «since the start» says. The core is not
asked: the error may be the database."""

import os
import secrets
import traceback
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Request

from app.language import Phrase, say
from app.utils.secrets_mask import mask_secrets

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O, 1/I/L: read aloud or typed without doubt
CODE_LENGTH = 4
BOOK_LIMIT = 200  # different errors kept since the start; the oldest goes first
MESSAGE_LIMIT = 300  # characters of the message of an exception
TEXT_LIMIT = 3000  # characters of the whole text
FRAME_LIMIT = 10  # the innermost frames under `app/`
FOREIGN_FRAMES = 3  # the last frames shown when none is under `app/`
CUT = "…"
APP_DIR = Path(__file__).resolve().parent.parent  # the project's `app/`
HEADER = Phrase("Трекер релизов — сведения об ошибке", "Release tracker — error details")


def new_code() -> str:
    """A code such as `K7Q2`, drawn at random."""
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


@dataclass(frozen=True)
class Seen:
    """How many times an error of one key came since the start, and when the first one did (aware)."""

    count: int
    first: datetime


class FaultBook:
    """The count of the errors since the start, by their key (`fault_key`). It holds at most `limit` keys; the oldest
    goes first, and a key that went counts anew when it comes back."""

    def __init__(self, limit: int = BOOK_LIMIT) -> None:
        self.limit = limit
        self._seen: OrderedDict[str, Seen] = OrderedDict()

    def note(self, key: str, moment: datetime) -> Seen:
        """Counts one more error of `key` at `moment` and returns its count with this one."""
        before = self._seen.get(key)
        seen = Seen(1, moment) if before is None else Seen(before.count + 1, before.first)
        self._seen[key] = seen  # an existing key keeps its place: the first moment orders the book
        while len(self._seen) > self.limit:
            self._seen.popitem(last=False)
        return seen

    def __len__(self) -> int:
        return len(self._seen)


@dataclass(frozen=True)
class Asked:
    """What of the request goes into the details: the method, the address with its query, whether it was a press
    (`HX-Request`) and the page it came from (`HX-Current-URL` of the request's own host; empty: none)."""

    method: str
    address: str
    press: bool = False
    page: str = ""

    @property
    def kind(self) -> str:
        if self.press:
            return say("кнопка на странице", "a button on a page")
        if self.method == "GET":
            return say("открытие страницы", "opening a page")
        return say("отправка формы", "sending a form")


def page_of(request: Request) -> str:
    """The page a press came from: path and query of `HX-Current-URL` when it names the request's own host; empty for
    a request that is not a press, or one from another host."""
    if request.headers.get("hx-request") != "true":
        return ""
    parts = urlsplit(request.headers.get("hx-current-url", ""))
    if not parts.netloc or parts.netloc != request.headers.get("host", ""):
        return ""
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def asked(request: Request) -> Asked:
    address = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return Asked(request.method, address, request.headers.get("hx-request") == "true", page_of(request))


@dataclass(frozen=True)
class Fault:
    """An unexpected error as the page shows it: its code and the text of the details."""

    code: str
    text: str


def describe(
    exc: BaseException, request: Asked, book: FaultBook, started_at: datetime, now: datetime, code: str | None = None
) -> Fault:
    """Counts the error in `book` and writes its details (spec 7.4). `now` and `started_at` are aware moments."""
    code = code or new_code()
    seen = book.note(fault_key(exc), now)
    zone, zone_name = process_zone(now)
    at, utc = _moment(now, zone, seconds=True), f"{now.astimezone(timezone.utc):%H:%M:%S}"
    lines = [
        str(HEADER),
        say(f"Код: {code}", f"Code: {code}"),
        say(f"Когда: {at} ({zone_name}) · {utc} UTC", f"When: {at} ({zone_name}) · {utc} UTC"),
        say(f"Запрос: {request.method} {request.address} — {request.kind}",
            f"Request: {request.method} {request.address} — {request.kind}"),
    ]
    if request.page:
        lines.append(say(f"Страница: {request.page}", f"Page: {request.page}"))
    since, since_zone = _moment(started_at, zone), process_zone(started_at)[1]
    lines.append(say(f"Приложение запущено: {since} ({since_zone})", f"App started: {since} ({since_zone})"))
    if seen.count == 1:
        times = say("впервые", "for the first time")
    else:
        first = _moment(seen.first, zone)
        times = say(f"{seen.count}-я, первая — {first}", f"{seen.count} times, the first at {first}")
    lines.append(say(f"Такая ошибка с запуска: {times}", f"This error since the start: {times}"))
    lines.append(say(f"Ошибка: {one_line(exc)}", f"Error: {one_line(exc)}"))
    cause = cause_of(exc)
    if cause is not None:
        lines.append(say(f"Причина: {one_line(cause)}", f"Cause: {one_line(cause)}"))
    lines.append(say("Где:", "Where:"))
    lines.extend(f"  {frame}" for frame in where(exc))
    return Fault(code, _cap(mask_secrets("\n".join(lines)), TEXT_LIMIT))


def fault_key(exc: BaseException) -> str:
    """The type of the exception and its innermost frame under `app/` (`path:line`), or the innermost of all."""
    frames = traceback.extract_tb(exc.__traceback__)
    ours = [frame for frame in frames if _under_app(frame.filename)]
    place = ours[-1] if ours else frames[-1] if frames else None
    where_ = "" if place is None else f" {_path(place.filename)}:{place.lineno}"
    return f"{type(exc).__name__}{where_}"


def one_line(exc: BaseException) -> str:
    """`Type: message`, the message on one line, masked and only then cut at `MESSAGE_LIMIT` characters: a secret the cut
    goes through would be no shape the mask knows."""
    message = mask_secrets(" ".join(str(exc).split()))
    return f"{type(exc).__name__}: {_cap(message, MESSAGE_LIMIT)}" if message else type(exc).__name__


def cause_of(exc: BaseException) -> BaseException | None:
    if exc.__cause__ is not None:
        return exc.__cause__
    return None if exc.__suppress_context__ else exc.__context__


def where(exc: BaseException) -> Sequence[str]:
    """The frames under `app/`, outermost first, at most the `FRAME_LIMIT` innermost; without one, the last
    `FOREIGN_FRAMES` frames by their file name."""
    frames = traceback.extract_tb(exc.__traceback__)
    ours = [frame for frame in frames if _under_app(frame.filename)]
    if ours:
        return [f"{_path(frame.filename)}:{frame.lineno}, {frame.name}" for frame in ours[-FRAME_LIMIT:]]
    return [f"{Path(frame.filename).name}:{frame.lineno}, {frame.name}" for frame in frames[-FOREIGN_FRAMES:]]


def process_zone(moment: datetime) -> tuple[tzinfo, str]:
    """The zone of the process and its name: the `TZ` variable when it names a zone (in Docker `BOT_TIMEZONE` sets
    it), otherwise the zone of the system written as its offset at `moment` (`UTC+03:00`)."""
    name = os.environ.get("TZ", "").strip()
    if name:
        try:
            return ZoneInfo(name), name
        except (ZoneInfoNotFoundError, ValueError):
            pass
    local = moment.astimezone()
    offset = local.utcoffset()
    minutes = int(offset.total_seconds() // 60) if offset is not None else 0
    sign = "-" if minutes < 0 else "+"
    hours, rest = divmod(abs(minutes), 60)
    return local.tzinfo or timezone.utc, f"UTC{sign}{hours:02d}:{rest:02d}"


def _moment(moment: datetime, zone: tzinfo, *, seconds: bool = False) -> str:
    return moment.astimezone(zone).strftime("%d.%m.%Y %H:%M:%S" if seconds else "%d.%m.%Y %H:%M")


def _under_app(filename: str) -> bool:
    try:
        return Path(filename).resolve().is_relative_to(APP_DIR)
    except (OSError, ValueError):
        return False


def _path(filename: str) -> str:
    """`app/…` for a file under the project's `app/`, the file as it is otherwise."""
    path = Path(filename).resolve()
    if path.is_relative_to(APP_DIR):
        return "app/" + path.relative_to(APP_DIR).as_posix()
    return filename


def _cap(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - len(CUT)] + CUT
