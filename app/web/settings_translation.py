"""The block under «Язык · Language» in Settings that renews itself while the titles are being translated.

Spec 4.3 of stage 8.2. The pass runs in the background of the core; while it has titles to ask, the block asks for
itself every 3 seconds (`settings_translation.html`). The answer after the last of them says how it ended and asks no
more."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse

from app.web import pages
from app.web.settings import address, translation_parts
from app.web.settings_sections import APP

router = APIRouter()


@router.get("/settings/translation", name="settings_translation")
@pages.guarded_with_refresh("settings")
async def settings_translation(request: Request) -> Response:
    """The block as it is now; opened as a page it leads to Settings. The answer renews no session cookie, as those of
    `frame`: a late one would put back the session as it was before a press made meanwhile."""
    request.session.modified = False
    if not pages.is_htmx(request):
        return RedirectResponse(address(request, APP), status_code=303)
    translation = await pages.tracker_of(request).translation()
    return pages.fragment(request, "settings_translation.html", answer=True, **translation_parts(request, translation))
