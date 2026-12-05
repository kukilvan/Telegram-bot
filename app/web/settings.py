"""The settings page: one form for the time zone, the working days, the hour of the summary, the quiet hours, the break
between parts of a season, the platforms and the country of the stores. It has one button; under it are the line
«Сейчас» with the status text under it (how many titles, when the sources were last checked; read when the page is built,
spec 5 of 9.2c · 1), the state of the bot in Telegram and the block «Копии и выгрузка» (the copies of the database, with its own
button «Сделать копию сейчас» that posts to `/settings/backup`, the line of the Google Drive copy with its buttons (their
addresses are `drive_sign_in`'s), and the downloads «Скачать список (CSV)» and «Скачать всё (JSON)» at
`/settings/export.csv` and `/settings/export.json`; the two test forms under «Бот в Telegram» post to the routes of
`settings_test_event`); last comes the block «Вход» with «Выйти» (`POST /logout`) and «Выйти на всех устройствах» (`settings_sign_in`). The form is saved as a whole or not at all: a value the
core refuses is shown with the first error and everything as typed, and nothing is stored. Rules: sections 3 and 4 of the
spec of part 5.4, section 11 of the spec of part 6.1, section 2 of the spec of stage 7.1 (the downloads: section 3), section 4.5 of the spec of stage 7.2 (the block «Вход»)."""

import logging
from typing import NamedTuple

from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from starlette.datastructures import FormData

from app.tracker.core import DriveButton, ExportFile, SettingsChange, SettingsRefused, SettingsView
from app.web import pages
from app.web.address_line import address_note
from app.web.settings_sign_in import sign_in_block
from app.web.settings_test_event import check_lines, sample_lines
from app.web.status_line import NO_DATA, status_text

WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")  # Monday is 0, as in the core
DAY_VALUES = frozenset(str(number) for number in range(len(WEEKDAYS)))
SAVED = "Сохранено"
CONNECTED = "Подключён"

router = APIRouter()


class Option(NamedTuple):
    """A line of a list or a box of the form; for the zone `value` «» is the first line: the zone of the launch file."""

    value: str
    label: str
    selected: bool


class DayBox(NamedTuple):
    value: int
    label: str
    checked: bool


def _read_change(form: FormData) -> SettingsChange:
    """The form as the core reads it. Only the boxes of the days are looked at here: a value that is no day is dropped
    (only a hand-made request sends one); a missing field is an empty text, and the core names the field."""
    days = sorted({int(value) for value in form.getlist("workday") if value in DAY_VALUES})
    return SettingsChange(
        tz_name=str(form.get("timezone", "")), workdays=days, summary_at=str(form.get("summary_at", "")),
        quiet_from=str(form.get("quiet_from", "")), quiet_until=str(form.get("quiet_until", "")),
        part_gap_weeks=str(form.get("part_gap_weeks", "")), my_platforms=[str(v) for v in form.getlist("platform")],
        store_country=str(form.get("store_country", "")),
    )


async def _status(request: Request) -> str:
    """The status text of «Сейчас»; a database that does not answer must not take the page down."""
    web = pages.context_of(request)
    try:
        overview = await pages.tracker_of(request).overview()
    except Exception:
        logging.exception("web: no data from the database for the status text")
        return NO_DATA
    return status_text(overview.title_count, overview.last_check_at, web.now())


async def _show(
    request: Request, view: SettingsView, shown: SettingsChange, *, error: SettingsRefused | None = None
) -> Response:
    """The page: `shown` fills the fields (what is stored, or what was typed when the form was refused), `view` gives the
    choices, the line «Сейчас» and the rest, always as stored."""
    zones = [Option("", view.default_label, shown.tz_name == "")]
    zones += [Option(zone.name, zone.label, zone.name == shown.tz_name) for zone in view.zones]
    days = [DayBox(number, name, number in shown.workdays) for number, name in enumerate(WEEKDAYS)]
    platforms = [Option(box.value, box.label, box.value in shown.my_platforms) for box in view.platforms]
    countries = [Option(line.value, line.label, line.value == shown.store_country) for line in view.countries]
    chosen_differs = view.tz_name is not None and view.tz_name != view.default_tz_name
    log_note = (
        f"Журнал бота пишет время по поясу из файла настроек запуска ({view.default_tz_name})" if chosen_differs else ""
    )
    return await pages.page(
        request, "settings.html", status_code=400 if error is not None else 200,
        current=str(request.app.url_path_for("settings")), form_address=str(request.app.url_path_for("settings_save")),
        zones=zones, days=days, platforms=platforms, countries=countries, shown=shown, log_note=log_note,
        now_line=view.now_line, status=await _status(request), telegram_state=pages.telegram_note(request) or CONNECTED,
        samples=sample_lines(request), checks=check_lines(request),
        test_event_address=str(request.app.url_path_for("settings_test_event")),
        delivery_check_address=str(request.app.url_path_for("settings_delivery_check")),
        address=address_note(pages.context_of(request).app_url, pages.context_of(request).web_host),
        backup=await pages.tracker_of(request).backup_block(request.headers.get("host", "")),
        backup_address=str(request.app.url_path_for("settings_backup")),
        drive_connect_address=str(request.app.url_path_for("settings_drive_connect")),
        drive_disconnect_address=str(request.app.url_path_for("settings_drive_disconnect")), drive_buttons=DriveButton,
        export_csv_address=str(request.app.url_path_for("settings_export_csv")),
        export_json_address=str(request.app.url_path_for("settings_export_json")),
        sign_in=await sign_in_block(request),
        error_text=error.text if error is not None else "", invalid={error.field.value: True} if error is not None else {},
    )


@router.get("/settings", name="settings")
@pages.guarded_with_refresh("settings")
async def settings(request: Request) -> Response:
    view = await pages.tracker_of(request).settings()
    return await _show(request, view, view.saved)


@router.post("/settings", name="settings_save")
@pages.guarded_with_refresh("settings")
async def settings_save(request: Request) -> Response:
    tracker = pages.tracker_of(request)
    change = _read_change(await request.form())
    try:
        await tracker.save_settings(change)
    except SettingsRefused as refused:
        return await _show(request, await tracker.settings(), change, error=refused)
    pages.notify(request, SAVED)
    return RedirectResponse(str(request.app.url_path_for("settings")), status_code=303)


@router.post("/settings/backup", name="settings_backup")
@pages.guarded_with_refresh("settings")
async def settings_backup(request: Request) -> Response:
    """«Сделать копию сейчас»: the core makes the copy, the page shows the notice of how it went."""
    pages.notify(request, await pages.tracker_of(request).make_backup_now())
    return RedirectResponse(str(request.app.url_path_for("settings")), status_code=303)


def _download(file: ExportFile) -> Response:
    """A built export as a download; the names are plain ASCII, so the header needs no encoding."""
    return Response(
        file.content, media_type=file.media_type, headers={"Content-Disposition": f'attachment; filename="{file.name}"'}
    )


@router.get("/settings/export.csv", name="settings_export_csv")
@pages.guarded_with_refresh("settings")
async def settings_export_csv(request: Request) -> Response:
    """«Скачать список (CSV)»: the list of all the titles for Excel."""
    return _download(await pages.tracker_of(request).export_list())


@router.get("/settings/export.json", name="settings_export_json")
@pages.guarded_with_refresh("settings")
async def settings_export_json(request: Request) -> Response:
    """«Скачать всё (JSON)»: the owner's data whole."""
    return _download(await pages.tracker_of(request).export_all())
