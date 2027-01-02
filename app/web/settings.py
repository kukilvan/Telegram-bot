"""The settings page: the top card of this minute, the five sections that fold, and the save of one group of fields.

The page (spec 9.2c · 8) opens with every section folded; `open=<key>` unfolds one, for the app's own returns. There is no
button «Сохранить»: each group of fields (`GROUPS`) is a form of its own that is sent whole by its change to
`/settings/save/<group>`, and the core stores the fields of that group alone. HTMX puts the answer into the slot under
the fields (empty, or the sentence of the refusal) and, out of band, the fresh top card, the line under the name of the
section and the notice (`settings_saved.html`); the fields are never touched, the owner may be in one. Without HTMX it is
a `303` to the page with the section unfolded, and a refusal is the page with a `400`, everything as typed. The group
of the language is the one exception: its saved change sends HTMX to the page itself (`HX-Redirect`), so that it comes
in the new language, and the bot is told (`WebContext.language_changed`, spec 2.4 and 5 of stage 8.1).

The words of the sections are `settings_sections`, those of the top card `status_line`. The insides of «Копии и выгрузка»
(`settings_copies.html`: the copies with «Сделать копию сейчас» at `/settings/backup`, the Google Drive copy, whose
addresses are `drive_sign_in`'s, the downloads at `/settings/export.csv` and `/settings/export.json`) and of «Приложение
и вход» (`settings_sign_in`, `address_line`) are forms and links of their own. A press of the copies stays in its
section: HTMX gets the fresh body with the line of the section and the notice (`copies_answer`), a plain form a `303` to
the page with the section unfolded (`to_copies`); `drive_sign_in` answers by the same two. «Профиль Steam», the last
field of «Игры», is a group too, but the core asks Steam before it stores it: its addresses and those of the block under
it are `settings_wishlist`'s. How far the translation of the titles is stands under the language (`translation_parts`); the
block that renews itself is `settings_translation`'s."""

import logging
from collections.abc import Callable, Mapping
from dataclasses import fields, replace
from typing import NamedTuple
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from starlette.datastructures import FormData

from app.language import Language, Phrase, current, say
from app.tracker.core import BackupBlock, DriveButton, ExportFile, SettingsChange, SettingsRefused, SettingsView, TranslationBlock, WishlistBlock
from app.web import pages
from app.web.address_line import address_note
from app.web.settings_sections import (
    APP, COPIES, GAMES, MAX_WEEKS, MESSAGES, SERIES, WEEKDAYS, section, sections, weeks_words,
)
from app.web.settings_sign_in import sign_in_block
from app.web.status_line import BOT_DOWN, BOT_UP, NO_DATA, status_text

DAY_VALUES = frozenset(str(number) for number in range(7))  # Monday is 0, as in `WEEKDAYS`
SAVED = Phrase("Сохранено", "Saved")
STEAM_PROFILE = "steam-profile"  # the group «Профиль Steam»: its slot, its address is `settings_wishlist`'s
LANGUAGE = "language"  # the group of the language: the whole page comes anew after it
# each language is named in itself, in any language of the page (spec 2.4 of stage 8.1)
LANGUAGE_NAMES = ((Language.RU, Phrase("Русский", "Русский")), (Language.EN, "English"))
# what the logo of TMDb leads to (spec 4 of stage 8.3)
TMDB_ADDRESS = "https://www.themoviedb.org"

router = APIRouter()


class Option(NamedTuple):
    """A line of a list or a box; for the zone `value` «» is the first line: the zone of the launch file."""

    value: str
    label: str
    selected: bool


class DayBox(NamedTuple):
    value: int
    label: str  # «Пн», in the circle
    name: str  # «Понедельник», for a screen reader
    checked: bool


class TopCard(NamedTuple):
    sentence: str  # what a new event would do now
    facts: str  # «Сейчас вс, 13 дек, 12:40 · в списке 48 тайтлов · источники проверены в 12:38»
    bot: str
    bot_up: bool


class Group(NamedTuple):
    """A group of fields: the fields saved together by one change (spec 3.1)."""

    section: str  # the key of the section it stands in
    read: Callable[[FormData], SettingsChange]  # its fields as the core reads them; the others are «not sent»


def _days(form: FormData) -> SettingsChange:
    """No box ticked is an empty list, not «not sent». A value that is no day is dropped (only a hand-made request has it)."""
    return SettingsChange(workdays=sorted({int(value) for value in form.getlist("workday") if value in DAY_VALUES}))


def _hours(form: FormData) -> SettingsChange:
    """A missing field is an empty text, and the core names the field."""
    return SettingsChange(
        summary_at=str(form.get("summary_at", "")), quiet_from=str(form.get("quiet_from", "")),
        quiet_until=str(form.get("quiet_until", "")),
    )


GROUPS: Mapping[str, Group] = {
    "days": Group(MESSAGES, _days),
    "hours": Group(MESSAGES, _hours),
    "zone": Group(MESSAGES, lambda form: SettingsChange(tz_name=str(form.get("timezone", "")))),
    "platforms": Group(GAMES, lambda form: SettingsChange(my_platforms=[str(v) for v in form.getlist("platform")])),
    "country": Group(GAMES, lambda form: SettingsChange(store_country=str(form.get("store_country", "")))),
    "parts": Group(SERIES, lambda form: SettingsChange(part_gap_weeks=str(form.get("part_gap_weeks", "")))),
    LANGUAGE: Group(APP, lambda form: SettingsChange(language=str(form.get("language", "")))),
}


def address(request: Request, opened: str = "") -> str:
    """The address of the page, with the section `opened` unfolded."""
    page = str(request.app.url_path_for("settings"))
    return f"{page}?{urlencode({'open': opened})}" if opened else page


async def top_card(request: Request, view: SettingsView) -> TopCard:
    """The card of this minute; a database that does not answer the status must not take the page down."""
    web = pages.context_of(request)
    try:
        overview = await pages.tracker_of(request).overview()
        status = status_text(overview.title_count, overview.last_check_at, web.now())
    except Exception:
        logging.exception("web: no data from the database for the status text")
        status = str(NO_DATA)
    up = not web.telegram_down()
    facts = say(f"Сейчас {view.now.moment} · {status}", f"Now {view.now.moment} · {status}")
    return TopCard(view.now.sentence, facts, str(BOT_UP if up else BOT_DOWN), up)


def _log_note(view: SettingsView) -> str:
    """What stands in the slot of the zone when the chosen one is not that of the launch file."""
    if view.tz_name is None or view.tz_name == view.default_tz_name:
        return ""
    return say(
        f"Журнал бота пишет время по поясу из файла настроек запуска ({view.default_tz_name})",
        f"The bot log writes the time in the time zone of the launch file ({view.default_tz_name})",
    )


def _fields(view: SettingsView, shown: SettingsChange) -> dict[str, object]:
    """The fields of the groups filled from `shown`; the choices are the core's."""
    return {
        "shown": shown,
        "days": [
            DayBox(number, str(WEEKDAYS[number][0]), str(WEEKDAYS[number][1]), number in shown.workdays)
            for number in range(len(WEEKDAYS))
        ],
        "zones": [Option("", view.default_label, shown.tz_name == "")]
        + [Option(zone.name, zone.label, zone.name == shown.tz_name) for zone in view.zones],
        "platforms": [Option(box.value, box.label, box.value in shown.my_platforms) for box in view.platforms],
        "countries": [Option(line.value, line.label, line.value == shown.store_country) for line in view.countries],
        "languages": [Option(code.value, str(name), code.value == shown.language) for code, name in LANGUAGE_NAMES],
        "weeks": [
            Option(str(number), weeks_words(number), str(number) == shown.part_gap_weeks) for number in range(1, MAX_WEEKS + 1)
        ],
    }


async def show(
    request: Request, *, opened: str = "", typed: SettingsChange | None = None, typed_profile: str | None = None,
    errors: Mapping[str, str] | None = None,
) -> Response:
    """The page as it is stored. A refusal without HTMX gives what was `typed` in the fields of its group (`typed_profile`:
    in «Профиль Steam») and `errors`: the sentence for the slot of that group."""
    tracker = pages.tracker_of(request)
    view = await tracker.settings()
    sent = {field.name: getattr(typed, field.name) for field in fields(SettingsChange)} if typed is not None else {}
    shown = replace(view.saved, **{name: value for name, value in sent.items() if value is not None})
    sign_in = await sign_in_block(request)
    note = address_note(pages.context_of(request).app_url, pages.context_of(request).web_host)
    backup = await tracker.backup_block(request.headers.get("host", ""))
    wishlist = await tracker.steam_wishlist()
    folds = sections(
        view, opened=opened, devices=sign_in.devices, backup=backup, broken_address=note.broken, wishlist=wishlist
    )
    route = request.app.url_path_for
    return await pages.page(
        request, "settings.html", status_code=400 if errors else 200, current=address(request),
        top=await top_card(request, view), folds=folds, errors=errors or {},
        save_address={name: str(route("settings_save", group=name)) for name in GROUPS}
        | {STEAM_PROFILE: str(route("settings_steam_profile"))},
        steam_profile=wishlist.link if typed_profile is None else typed_profile, **wishlist_parts(request, wishlist),
        **translation_parts(request, await tracker.translation()), tmdb_address=TMDB_ADDRESS, log_note=_log_note(view), **_fields(view, shown), address=note, sign_in=sign_in, **_copies(request, backup),
    )


def wishlist_parts(request: Request, wishlist: WishlistBlock) -> dict[str, object]:
    """What `settings_wishlist.html` draws, on the page and in the answers of `settings_wishlist`."""
    route = request.app.url_path_for
    return {
        "wishlist": wishlist, "wishlist_address": str(route("settings_steam_wishlist")),
        "wishlist_check_address": str(route("settings_steam_wishlist_check")),
    }


def translation_parts(request: Request, translation: TranslationBlock) -> dict[str, object]:
    """What `settings_translation.html` draws, on the page and in the answers of `settings_translation`."""
    return {"translation": translation, "translation_address": str(request.app.url_path_for("settings_translation"))}


def _copies(request: Request, backup: BackupBlock) -> dict[str, object]:
    """What `settings_copies.html` draws, on the page and in the answer to a press."""
    route = request.app.url_path_for
    return {
        "backup": backup, "backup_address": str(route("settings_backup")), "drive_buttons": DriveButton,
        "drive_connect_address": str(route("settings_drive_connect")),
        "drive_disconnect_address": str(route("settings_drive_disconnect")),
        "export_csv_address": str(route("settings_export_csv")),
        "export_json_address": str(route("settings_export_json")),
    }


async def copies_answer(request: Request, said: str) -> Response:
    """The answer to a press of «Копии и выгрузка» with HTMX: the body of the section as it is now, over the old one, its
    line and the notice `said` out of band. The press aims at the slot under its buttons, where an unexpected error
    stands; a done one is turned to the body by these headers."""
    backup = await pages.tracker_of(request).backup_block(request.headers.get("host", ""))
    answer = pages.fragment(
        request, "settings_copies.html", answer=True, said=said, section=section(COPIES, backup=backup),
        **_copies(request, backup),
    )
    answer.headers["HX-Retarget"] = "#fold-copies-body"
    answer.headers["HX-Reswap"] = "innerHTML"
    return answer


def to_copies(request: Request, said: str) -> Response:
    """Back to the page with «Копии и выгрузка» unfolded and the notice `said` (empty: none)."""
    if said:
        pages.notify(request, said)
    return RedirectResponse(address(request, COPIES), status_code=303)


@router.get("/settings", name="settings")
@pages.guarded_with_refresh("settings")
async def settings(request: Request, opened: str = Query("", alias="open")) -> Response:
    return await show(request, opened=opened)


@router.post("/settings/save/{group}", name="settings_save")
@pages.guarded_with_refresh("settings")
async def settings_save(request: Request, group: str) -> Response:
    """One group of fields as it stands on the page. HTMX gets a `200` for a refusal too: it shows no `4xx`."""
    if group not in GROUPS:
        raise HTTPException(404)
    key, read = GROUPS[group]
    change = read(await request.form())
    tracker = pages.tracker_of(request)
    before = current()
    try:
        await tracker.save_settings(change)
    except SettingsRefused as refused:
        if pages.is_htmx(request):
            return pages.fragment(request, "settings_saved.html", error=refused.text)
        return await show(request, opened=key, typed=change, errors={group: refused.text})
    if group == LANGUAGE:  # the whole page in the new language; the bot tells of it beside the answer (spec 5)
        if current() is not before:
            pages.context_of(request).language_changed()
        pages.notify(request, str(SAVED))
        return pages.go(request, address(request, key))
    if not pages.is_htmx(request):
        pages.notify(request, str(SAVED))
        return RedirectResponse(address(request, key), status_code=303)
    view = await tracker.settings()
    wishlist = await tracker.steam_wishlist() if key == GAMES else None  # its words stand in the line of the section
    return pages.fragment(
        request, "settings_saved.html", error="", note=_log_note(view) if group == "zone" else "",
        top=await top_card(request, view), section=section(key, view, wishlist=wishlist), saved=str(SAVED),
    )


@router.post("/settings/backup", name="settings_backup")
@pages.guarded_with_refresh("settings")
async def settings_backup(request: Request) -> Response:
    """«Сделать копию сейчас»: the core makes the copy, the section shows the notice of how it went."""
    said = await pages.tracker_of(request).make_backup_now()
    return await copies_answer(request, said) if pages.is_htmx(request) else to_copies(request, said)


def _download(file: ExportFile) -> Response:
    """A built export as a download; the names are plain ASCII, so the header needs no encoding."""
    return Response(
        file.content, media_type=file.media_type, headers={"Content-Disposition": f'attachment; filename="{file.name}"'}
    )


@router.get("/settings/export.csv", name="settings_export_csv")
@pages.guarded_with_refresh("settings")
async def settings_export_csv(request: Request) -> Response:
    """«Список (CSV)»: the list of all the titles for Excel."""
    return _download(await pages.tracker_of(request).export_list())


@router.get("/settings/export.json", name="settings_export_json")
@pages.guarded_with_refresh("settings")
async def settings_export_json(request: Request) -> Response:
    """«Всё (JSON)»: the owner's data whole."""
    return _download(await pages.tracker_of(request).export_all())
