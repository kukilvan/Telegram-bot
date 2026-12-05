"""The two addresses of the frame every page asks by itself: the Telegram warning (`GET /telegram-note`) and the notice's going (`GET /notice-seen`).

The warning renews itself every minute at the top of every signed-in page and holds the sentence of `TELEGRAM_DOWN` while
the bot is not connected, nothing otherwise (spec 4.4 of 9.2c · 1). The notice asks `/notice-seen` when it goes (after
5 s, at a click or a scroll; spec 3.5): the answer is `200` with an empty body, which HTMX swaps for the deletion — a
`204` it would not swap. Without sign-in both answer `401` with `HX-Redirect: /login`, even to a plain request
(`FRAGMENTS`, read by the guard of `app`)."""

from fastapi import APIRouter, Request, Response

from app.web import pages

TELEGRAM_NOTE = "/telegram-note"
NOTICE_SEEN = "/notice-seen"
FRAGMENTS = frozenset({TELEGRAM_NOTE, NOTICE_SEEN})  # without sign-in: a 401 that sends the page to the login

router = APIRouter()


@router.get(TELEGRAM_NOTE, name="telegram_note")
async def telegram_note(request: Request) -> Response:
    return pages.fragment(request, "telegram_note.html", telegram_note=pages.telegram_note(request))


@router.get(NOTICE_SEEN, name="notice_seen")
async def notice_seen(request: Request) -> Response:
    return Response(status_code=200)
