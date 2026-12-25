"""The feed, the main page after the sign-in: the blocks «Недавно», «Скоро» and «Позже», each folding by a press on its
heading. «Недавно» holds the events of the last week, «Скоро» the next two weeks, «Позже» the nearest date of the titles
with nothing in those days, by month, quarter and year. The core decides what is shown and which buttons a row has
(`Tracker.feed()`); the page only words it: a line above the rows of each day or period («Сегодня» · «пт, 5 декабря»,
«Январь» · «2027»), each row a card with the title's name, one line and the pill of the hour or the day at the right;
«Посмотрел» and «Следить» under the pill in «Недавно». Every press asks the core and answers with the whole feed fresh,
«Недавно» open (HTMX puts it in the place of the old one; a plain form gets a redirect to `/`). Each browser remembers
which blocks it left open: a fold is sent to `/feed/blocks/{block}` and kept in the cookie `feed_blocks`. The feed is
read when the page opens: nothing refreshes it. Rules: spec 2 of 9.2c (`spec-2-feed.md`)."""

from collections.abc import Callable
from datetime import date, timedelta
from typing import NamedTuple

from fastapi import APIRouter, Form, HTTPException, Request, Response

from app.language import Phrase, counted, say
from app.tracker.cards import titles_word
from app.tracker.moment_words import format_day_month, format_short_day, format_weekday_day, past_day_words, weekday_name
from app.tracker.core import (
    DRIVE_REDIRECT, Feed, FeedDay, NotReleased, Redirect, RecentRow, UnknownTitle, UpcomingRow,
)
from app.tracker.kinds import KINDS, not_out_text
from app.web import drive_sign_in, pages
from app.tracker.core import LIST_SIZE
from app.web.proxy import is_https

NOTHING_RECENT = Phrase("За неделю ничего не случилось", "Nothing happened this week")
NOTHING_SOON = Phrase("В ближайшие 14 дней ничего не выходит", "Nothing comes out in the next 14 days")
NOTHING_LATER = Phrase("Дальше 14 дней пока ничего не объявлено", "Nothing announced beyond 14 days yet")
EMPTY_LIST = Phrase("В списке пока ничего нет.", "The list is empty so far.")

BLOCKS = ("recent", "soon", "later")  # in the order of the page
OPEN_AT_FIRST = frozenset({"soon"})  # a browser that never folded anything
FOLDS_COOKIE = "feed_blocks"  # the open blocks joined by «-», or `NONE_OPEN`; not signed: it only folds blocks
NONE_OPEN = "none"
FOLDS_AGE = 400 * 24 * 60 * 60  # seconds: the longest a browser keeps a cookie

router = APIRouter()
refreshing = pages.guarded_with_refresh("feed")  # an unexpected error on the feed ends in «Обновить»


class Follow(NamedTuple):
    """«Следить» under an announcement (a sequel, an expansion, a game of the series), or «В списке» when the list has it
    already."""

    listed: str | None  # the card of the announced title
    kind: str  # what the form sends
    external_id: str


class Row(NamedTuple):
    """A row, a card of its own: the poster, the name and the line lead to the card; the pill of the hour (or of the date in
    «Позже») stands at the right, above the button or «В списке» when the row has one."""

    address: str  # the card
    poster: str | None
    icon: str
    name: str  # the title's name
    line: str  # what comes out («Сезон 2, серия 7»), or what happened («Вышла серия 5 из 10»)
    pill: str  # «17:30»; in «Позже» the day of an exact date («9 янв»); empty: none
    watched: str  # the address of «Посмотрел»; empty: no button
    follow: Follow | None

    @property
    def side(self) -> bool:
        """The row has a button or «В списке»: the pill goes above it, at the right."""
        return bool(self.watched) or self.follow is not None


class Day(NamedTuple):
    """The rows under one date line, of a day or of a period of «Позже»: the big word («Сегодня», «Среда», «Январь») and
    the small one («пт, 5 декабря», «10 декабря», «2027»; empty for a year)."""

    big: str
    small: str
    rows: list[Row]


class Block(NamedTuple):
    """One of «Недавно», «Скоро», «Позже»: its heading folds and unfolds it."""

    key: str  # `recent`, `soon`, `later`: the ids of the box, the heading and the body, the class of the block
    name: str
    count: str  # «5 за неделю», «7 за 14 дней», «12 тайтлов»; empty for an empty block
    open: bool
    fold: str  # the address a fold or an unfold is sent to
    days: list[Day]
    empty: str  # the words of an empty block
    search_too: bool = False  # the empty words end with the link to the Search


def _soon_words(day: date, today: date) -> tuple[str, str]:
    """«Сегодня» · «пт, 5 декабря», «Завтра» · «сб, 6 декабря», then «Среда» · «10 декабря»."""
    if day == today:
        return say("Сегодня", "Today"), format_weekday_day(day)
    if day == today + timedelta(days=1):
        return say("Завтра", "Tomorrow"), format_weekday_day(day)
    return weekday_name(day), format_day_month(day)


def _card(request: Request, title_id: int) -> str:
    return str(request.app.url_path_for("card", title_id=title_id))


def _coming(request: Request, row: UpcomingRow) -> Row:
    """A row of «Скоро»: the hour of an exact moment in the pill («17:30»), none for a day-only date."""
    title = row.title
    pill = "" if row.at is None else f"{row.at:%H:%M}"
    return Row(_card(request, title.id), title.poster_path, KINDS[title.kind].icon, title.name, row.text, pill, "", None)


def _later(request: Request, row: UpcomingRow) -> Row:
    """A row of «Позже»: the day of an exact date in the pill («9 янв»), none for an approximate one (the date line of its
    group says it)."""
    title = row.title
    pill = "" if row.rough is not None else format_short_day(row.day)
    return Row(_card(request, title.id), title.poster_path, KINDS[title.kind].icon, title.name, row.text, pill, "", None)


def _happened(request: Request, row: RecentRow) -> Row:
    """A row of «Недавно»: the event line, the hour it was found in the pill (none for a row from the schedule), the
    buttons the core gave."""
    title = row.title
    watched = str(request.app.url_path_for("feed_watched", title_id=title.id)) if row.watched else ""
    follow = None
    if row.follow is not None:
        offer = row.follow
        listed = None if offer.title_id is None else _card(request, offer.title_id)
        follow = Follow(listed, offer.target.kind.value, offer.target.external_id)
    pill = "" if row.at is None else f"{row.at:%H:%M}"
    return Row(_card(request, title.id), title.poster_path, KINDS[title.kind].icon, title.name, row.event, pill, watched, follow)


def _days[Item](
    days: tuple[FeedDay[Item], ...], words: Callable[[date, date], tuple[str, str]], make: Callable[[Request, Item], Row],
    request: Request, today: date,
) -> list[Day]:
    return [Day(*words(day.day, today), [make(request, row) for row in day.rows]) for day in days]


def _count(days: list[Day], word: Callable[[int], str]) -> str:
    rows = sum(len(day.rows) for day in days)
    return word(rows) if rows else ""


def _open_blocks(request: Request) -> set[str]:
    """The blocks this browser left open (spec 2.4): by the cookie; without it, or with no known word in it, as at the
    first opening."""
    stored = request.cookies.get(FOLDS_COOKIE)
    if stored == NONE_OPEN:
        return set()
    return set(BLOCKS).intersection((stored or "").split("-")) or set(OPEN_AT_FIRST)


def _blocks(request: Request, feed: Feed, *, pressed: bool) -> list[Block]:
    """The three blocks in the order of the page, open as this browser left them; the answer to a press in «Недавно»
    draws it open whatever the cookie says."""
    opened = _open_blocks(request)
    if pressed:
        opened.add("recent")
    recent = _days(feed.recent, past_day_words, _happened, request, feed.today)
    soon = _days(feed.upcoming, _soon_words, _coming, request, feed.today)
    later = [Day(group.label, group.year, [_later(request, row) for row in group.rows]) for group in feed.later]

    def block(key: str, name: str, days: list[Day], word: Callable[[int], str], empty: str, **more: bool) -> Block:
        fold = str(request.app.url_path_for("feed_block", block=key))
        return Block(key, name, _count(days, word), key in opened, fold, days, empty, **more)

    return [
        block("recent", say("Недавно", "Recent"), recent, lambda n: say(f"{n} за неделю", f"{n} this week"), str(NOTHING_RECENT)),
        block("soon", say("Скоро", "Soon"), soon, lambda n: say(f"{n} за 14 дней", f"{n} in 14 days"), str(NOTHING_SOON)),
        block(
            "later", say("Позже", "Later"), later,
            lambda n: say(f"{n} {titles_word(n)}", counted(n, "title", "titles")), str(NOTHING_LATER), search_too=not soon,
        ),
    ]


def _view(request: Request, feed: Feed, notice: str = "", *, pressed: bool = False) -> dict[str, object]:
    """What the feed template shows, in the words of the page. Nothing in the template compares a kind or a status: the
    core has decided what each row shows and which buttons it has."""
    return {
        "feed_notice": notice,
        "empty_list": not feed.has_titles,
        "empty_text": str(EMPTY_LIST),
        "blocks": _blocks(request, feed, pressed=pressed),
        "size": LIST_SIZE,
        "search_address": str(request.app.url_path_for("search")),
        "follow_address": str(request.app.url_path_for("feed_follow")),
    }


async def _fresh(request: Request, notice: str = "") -> Response:
    """The feed as it is in the database now, after a press in «Недавно»: the block `#feed` with «Недавно» open, with a
    line on top when something went wrong."""
    feed = await pages.tracker_of(request).feed()
    return pages.fragment(request, "feed_body.html", **_view(request, feed, notice, pressed=True))


async def _pressed(request: Request, notice: str) -> Response:
    """The answer to a press: the fresh feed, with `notice` on top. Without HTMX the line crosses to the page."""
    if notice and not pages.is_htmx(request):
        pages.notify(request, notice)
    return await pages.answer(request, str(request.app.url_path_for("feed")), lambda: _fresh(request, notice))


@router.get("/", name="feed")
@refreshing
async def show_feed(request: Request) -> Response:
    if DRIVE_REDIRECT is Redirect.ROOT and drive_sign_in.is_google_answer(request):
        return await drive_sign_in.finish(request)  # Google sends the owner back to this address under that switch
    feed = await pages.tracker_of(request).feed()
    return await pages.page(request, "feed.html", current=str(request.app.url_path_for("feed")), **_view(request, feed))


@router.post("/feed/blocks/{block}", name="feed_block")
async def remember_block(request: Request, block: str, checked: str = Form("", alias="open")) -> Response:
    """A fold or an unfold of a block: `open` comes when the block is open now. The cookie of this browser gets the one
    block set or cleared and is written whole; the page swaps nothing."""
    if block not in BLOCKS:
        raise HTTPException(404)
    opened = _open_blocks(request)
    if checked:
        opened.add(block)
    else:
        opened.discard(block)
    response = Response(status_code=204)
    response.set_cookie(
        FOLDS_COOKIE, "-".join(key for key in BLOCKS if key in opened) or NONE_OPEN, max_age=FOLDS_AGE, path="/",
        httponly=True, samesite="lax", secure=is_https(request.scope),
    )
    return response


@router.post("/feed/titles/{title_id:int}/watched", name="feed_watched")
@refreshing
async def mark_watched(request: Request, title_id: int) -> Response:
    """«Посмотрел» under an event of a film that is wanted. A film that is watched already (in another tab) changes
    nothing: the fresh feed just has no button. A film that is not out (a page opened before its date moved) gets the
    line that says so."""
    notice = ""
    try:
        if not pages.is_id(title_id):
            raise UnknownTitle(title_id)
        await pages.tracker_of(request).mark_watched(title_id)
    except UnknownTitle:
        notice = str(pages.TITLE_GONE)
    except NotReleased as early:
        notice = not_out_text(early.kind)
    return await _pressed(request, notice)


@router.post("/feed/follow", name="feed_follow")
@refreshing
async def follow_title(request: Request, kind: str = Form(""), external_id: str = Form("")) -> Response:
    """«Следить» under an announcement: the title joins the list, and its row now says «В списке». What went wrong is a
    line on top of the fresh feed."""
    notice = await pages.try_follow(request, kind, external_id)
    return await _pressed(request, notice)
