"""The sign-in and the sign-out of the Google Drive copy from Settings: «Подключить Google Drive», Google's return and «Отключить Google Drive».

`GET /settings/google-drive/connect` sends the owner to Google's page (or back to Settings with a notice), Google sends
them back to `GET /settings/google-drive/callback` (or, with the switch `DRIVE_REDIRECT` on `ROOT`, to the Feed's
address, which hands the answer here), and `POST /settings/google-drive/disconnect` ends the connection. Every rule is
the core's (`Tracker.drive_sign_in`, `drive_signed_in`, `drive_sign_out`); the pages are behind the sign-in like every
other. Every way back to Settings has «Копии и выгрузка» unfolded, and the disconnection with HTMX is answered in the
section (`settings.copies_answer`). Rules: section 4.2 of the spec of stage 7.1, section 4.4 of 9.2c · 8.
"""

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse

from app.tracker.core import DRIVE_CALLBACK_PATH
from app.web import pages
from app.web.settings import copies_answer, to_copies

GOOGLE_ANSWER = frozenset({"code", "error"})  # with `state`, the query Google sends the owner back with

router = APIRouter()


def is_google_answer(request: Request) -> bool:
    """Whether the request is Google sending the owner back (the Feed's address asks it under the switch `ROOT`)."""
    query = request.query_params
    return "state" in query and not GOOGLE_ANSWER.isdisjoint(query.keys())


async def finish(request: Request) -> Response:
    """Google's answer goes to the core; Settings shows its notice."""
    notice = await pages.tracker_of(request).drive_signed_in(dict(request.query_params))
    return to_copies(request, notice)


@router.get("/settings/google-drive/connect", name="settings_drive_connect")
@pages.guarded_with_refresh("settings")
async def connect(request: Request) -> Response:
    """«Подключить Google Drive»: the page opened at its `Host` decides whether the sign-in may begin here."""
    step = await pages.tracker_of(request).drive_sign_in(request.headers.get("host", ""))
    if step.address:
        return RedirectResponse(step.address, status_code=303)
    return to_copies(request, step.notice)


@router.get(DRIVE_CALLBACK_PATH, name="settings_drive_callback")
@pages.guarded_with_refresh("settings")
async def callback(request: Request) -> Response:
    return await finish(request)


@router.post("/settings/google-drive/disconnect", name="settings_drive_disconnect")
@pages.guarded_with_refresh("settings")
async def disconnect(request: Request) -> Response:
    """«Отключить Google Drive»."""
    said = await pages.tracker_of(request).drive_sign_out()
    return await copies_answer(request, said) if pages.is_htmx(request) else to_copies(request, said)
