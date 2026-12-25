"""«Профиль Steam» in Settings and the block of the wishlist under it: the save of the profile, «Проверить сейчас» and the block that renews itself.

Spec 6 of stage 6.6. The core asks Steam before it stores a profile, so the field has an address of its own beside the
other groups (`settings.GROUPS`) and the same answer: `settings_saved.html`, with the block out of band. A check runs in
the background of the core; while it does, the block asks for itself every 2 seconds (`settings_wishlist.html`), and the
answer after its end has no such request. Without HTMX a press is a `303` to the page with «Игры» unfolded, a refusal the
page with a `400` and the typed text."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse

from app.tracker.core import SettingsRefused
from app.web import pages
from app.web.settings import SAVED, STEAM_PROFILE, address, show, top_card, wishlist_parts
from app.web.settings_sections import GAMES, section

router = APIRouter()


async def _block(request: Request) -> Response:
    """The block as it is now, the line of the section out of band."""
    tracker = pages.tracker_of(request)
    wishlist = await tracker.steam_wishlist()
    line = section(GAMES, await tracker.settings(), wishlist=wishlist)
    return pages.fragment(request, "settings_wishlist.html", section=line, **wishlist_parts(request, wishlist))


def _to_games(request: Request) -> Response:
    return RedirectResponse(address(request, GAMES), status_code=303)


@router.post("/settings/steam-profile", name="settings_steam_profile")
@pages.guarded_with_refresh("settings")
async def steam_profile(request: Request) -> Response:
    """The field sent by its change. HTMX gets a `200` for a refusal too: it shows no `4xx`."""
    typed = str((await request.form()).get("steam_profile", ""))
    tracker = pages.tracker_of(request)
    try:
        await tracker.save_steam_profile(typed)
    except SettingsRefused as refused:
        if pages.is_htmx(request):
            return pages.fragment(request, "settings_saved.html", error=refused.text)
        return await show(request, opened=GAMES, typed_profile=typed, errors={STEAM_PROFILE: refused.text})
    if not pages.is_htmx(request):
        pages.notify(request, str(SAVED))
        return _to_games(request)
    view, wishlist = await tracker.settings(), await tracker.steam_wishlist()
    return pages.fragment(
        request, "settings_saved.html", error="", note="", top=await top_card(request, view), saved=str(SAVED),
        section=section(GAMES, view, wishlist=wishlist), **wishlist_parts(request, wishlist),
    )


@router.post("/settings/steam-wishlist/check", name="settings_steam_wishlist_check")
@pages.guarded_with_refresh("settings")
async def steam_wishlist_check(request: Request) -> Response:
    """«Проверить сейчас»: starts a check or joins the one that runs; the page does not wait for it."""
    await pages.tracker_of(request).check_steam_wishlist()
    return await _block(request) if pages.is_htmx(request) else _to_games(request)


@router.get("/settings/steam-wishlist", name="settings_steam_wishlist")
@pages.guarded_with_refresh("settings")
async def steam_wishlist(request: Request) -> Response:
    """The block asking for itself; opened as a page it leads to Settings. The answer renews no session cookie, as those of
    `frame`: a late one would put back the session as it was before a press made meanwhile."""
    request.session.modified = False
    return await _block(request) if pages.is_htmx(request) else _to_games(request)
