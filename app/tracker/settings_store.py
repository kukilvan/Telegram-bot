"""The owner's settings in the `settings` table: the break that splits a season into parts, the delivery rules, the time
zone, the platforms of the games and the country of the stores. Each is read where it is needed, so a change applies at
once. The settings page reads them all (`settings`) and stores what one of its forms sent (`save_settings`): a field
that was not sent stays as it is stored (spec 9.2c · 8, 3.2).

Each field has one check (`check_…`), shared by the page, by the older methods and by the reading of what is stored: a
value that fails it is a `ValueError` whose text is the phrase for the owner; a save turns it into `SettingsRefused`.
A save of the page runs the press hook the core gives (`after_save`) in its write session: «Мои платформы» without PC
ends every price check at once (spec 3.1 of stage 9.1b).
"""

import asyncio
import logging
import re
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import time, timedelta, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.tracker import delivery, zones
from app.tracker import seasons as season_logic
from app.tracker.context import CoreContext
from app.tracker.errors import SettingsField, SettingsRefused
from app.tracker.models import SettingRecord
from app.tracker.platforms import DEFAULT_COUNTRY, DEFAULT_PLATFORMS, PLATFORMS, STORE_COUNTRIES, Platform
from app.tracker.results import Choice, SettingsChange, SettingsView

logger = logging.getLogger(__name__)

PART_GAP_SETTING = "part_gap_weeks"
DEFAULT_PART_GAP_WEEKS = season_logic.DEFAULT_PART_GAP // timedelta(weeks=1)  # the default lives in `seasons`
MAX_PART_GAP_WEEKS = 52

# settings of the delivery rules (absent: the default of `delivery`; the time zone falls back to the one the core was given)
TIMEZONE_SETTING = "timezone"
WORKDAYS_SETTING = "workdays"  # weekday numbers, Monday is 0
SUMMARY_AT_SETTING = "summary_at"  # "15:00"
QUIET_FROM_SETTING = "quiet_from"
QUIET_UNTIL_SETTING = "quiet_until"
_TIME_FIELDS = {  # the settings that hold a time of day, and the field of `DeliveryRules` each one fills
    SUMMARY_AT_SETTING: "summary_at", QUIET_FROM_SETTING: "quiet_from", QUIET_UNTIL_SETTING: "quiet_until"
}
MY_PLATFORMS_SETTING = "my_platforms"  # the values of `Platform`
STORE_COUNTRY_SETTING = "store_country"  # the code of the country
_WEEKS = re.compile(r"[0-9]{1,3}")

SUMMARY_AT_PHRASE = "Час сводки: время пишется так — 15:00"
QUIET_PHRASE = "Тихие часы: время пишется так — 21:00"


class _Bad(ValueError):
    """A value a field does not take. `text` is the phrase for the owner."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.text = text


def check_zone(name: object) -> str:
    """A name of `zones.known_names()`; the synonyms are in it, `posixrules` and the like are not."""
    if not isinstance(name, str) or name not in zones.known_names():
        raise _Bad("Такого часового пояса нет — выберите его из списка")
    return name


def check_workdays(days: object) -> list[int]:
    """Weekday numbers from 0 (Monday) to 6, each once, in order; none at all is allowed."""
    try:
        ordered = sorted(set(days))  # type: ignore[arg-type]
    except TypeError:  # not a collection, or numbers mixed with texts
        ordered = [None]
    if any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in ordered):
        raise _Bad("Рабочие дни: выберите дни недели из списка")
    return ordered


def check_clock(value: object, phrase: str) -> time:
    """A time of day written «7:30» or «07:30» (or a `time`); `phrase` is what the owner reads when it is not."""
    try:
        return delivery.parse_time(value)  # type: ignore[arg-type]
    except ValueError:
        raise _Bad(phrase) from None


def check_part_gap_weeks(value: object) -> int:
    """Whole weeks from one to `MAX_PART_GAP_WEEKS`: a number, or the text of the form."""
    if isinstance(value, str):
        value = int(value.strip()) if _WEEKS.fullmatch(value.strip()) else None
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= MAX_PART_GAP_WEEKS:
        raise _Bad(f"Части сезона: число недель — целое, от 1 до {MAX_PART_GAP_WEEKS}")
    return value


def check_platforms(values: object) -> list[str]:
    """At least one platform, all of the table: their values, in the order of the table."""
    try:
        chosen = set(values) if isinstance(values, (list, tuple, set, frozenset)) else {None}
    except TypeError:  # a list inside
        chosen = {None}
    if not chosen:
        raise _Bad("Мои платформы: отметьте хотя бы одну платформу")
    if not chosen <= {platform.value for platform in PLATFORMS}:
        raise _Bad("Мои платформы: выберите платформы из списка")
    return [platform.value for platform in PLATFORMS if platform.value in chosen]


def check_country(code: object) -> str:
    """A code of `STORE_COUNTRIES`."""
    if not isinstance(code, str) or code not in STORE_COUNTRIES:
        raise _Bad("Страна магазинов: выберите страну из списка")
    return code


@contextmanager
def _refusing(field: SettingsField) -> Iterator[None]:
    """A value the field does not take is a refusal of the form that names the field."""
    try:
        yield
    except _Bad as bad:
        raise SettingsRefused(field, bad.text) from None


class SettingsStore:
    def __init__(self, ctx: CoreContext) -> None:
        self.ctx = ctx
        # the press hook of the core (`Pollers.after_marks`), run in the write session of a save of the page
        self.after_save: Callable[[Any], None] = lambda session: None
        self._spoiled: set[tuple[str, str]] = set()  # stored values that are not valid, as the log has told: once each

    def _spoiled_once(self, key: str, value: Any, works: str) -> None:
        mark = (key, repr(value))
        if mark not in self._spoiled:
            self._spoiled.add(mark)
            logger.warning("the stored %s %r is not valid; %s works", key, value, works)

    # --- read inside a session someone else opened ----------------------------------------------

    def part_gap_weeks_in(self, session) -> int:
        """The weeks of break that split a season into parts. Nothing stored, or a stored value that is not a whole
        number of weeks from 1 to 52 (`check_part_gap_weeks`): the default (the log says so once)."""
        record = session.get(SettingRecord, PART_GAP_SETTING)
        if record is None:
            return DEFAULT_PART_GAP_WEEKS
        try:
            return check_part_gap_weeks(record.value)
        except _Bad:
            self._spoiled_once(PART_GAP_SETTING, record.value, "the default")
            return DEFAULT_PART_GAP_WEEKS

    def part_gap(self, session) -> timedelta:
        return timedelta(weeks=self.part_gap_weeks_in(session))

    def stored_zone(self, session) -> str | None:
        """The name of the zone chosen in the settings; None when none is chosen. A stored value that is not a zone of
        the list (`check_zone`) reads as «none chosen» (it would otherwise break the feed and the queue), and the log
        says so once."""
        record = session.get(SettingRecord, TIMEZONE_SETTING)
        if record is None:
            return None
        try:
            return check_zone(record.value)
        except _Bad:
            self._spoiled_once(TIMEZONE_SETTING, record.value, "the zone of the launch file")
            return None

    def time_zone(self, session) -> tzinfo:
        """The owner's time zone: the stored setting, else the one the core was given. Read where it is needed, so a
        change applies at once."""
        name = self.stored_zone(session)
        return ZoneInfo(name) if name is not None else self.ctx.default_tz

    def my_platforms_in(self, session) -> tuple[Platform, ...]:
        """The platforms the owner plays on, in the order of the table. Nothing stored, or a stored value that is not a
        non-empty set of platforms: ПК and PS5 (the log says so once)."""
        record = session.get(SettingRecord, MY_PLATFORMS_SETTING)
        if record is None:
            return DEFAULT_PLATFORMS
        try:
            return tuple(Platform(value) for value in check_platforms(record.value))
        except _Bad:
            self._spoiled_once(MY_PLATFORMS_SETTING, record.value, "the default platforms")
            return DEFAULT_PLATFORMS

    def store_country_in(self, session) -> str:
        """The code of the country of the stores; nothing stored or not a country of the table: Israel."""
        record = session.get(SettingRecord, STORE_COUNTRY_SETTING)
        if record is None:
            return DEFAULT_COUNTRY
        try:
            return check_country(record.value)
        except _Bad:
            self._spoiled_once(STORE_COUNTRY_SETTING, record.value, "the default country")
            return DEFAULT_COUNTRY

    def rules(self, session) -> delivery.DeliveryRules:
        """The delivery rules. Each stored field is checked alone (`check_workdays`, `check_clock`): one that fails
        reads as the default of that field, and the log says so once. The rules as a whole (a summary hour inside the
        quiet hours) are the form's check, not this one's."""
        keys = (WORKDAYS_SETTING, SUMMARY_AT_SETTING, QUIET_FROM_SETTING, QUIET_UNTIL_SETTING)
        stored = {r.key: r.value for r in session.scalars(select(SettingRecord).where(SettingRecord.key.in_(keys)))}
        return delivery.DeliveryRules(
            tz=self.time_zone(session),
            workdays=frozenset(self._read(stored, WORKDAYS_SETTING, check_workdays, delivery.DEFAULT_WORKDAYS)),
            summary_at=self._read_clock(stored, SUMMARY_AT_SETTING, SUMMARY_AT_PHRASE, delivery.DEFAULT_SUMMARY_AT),
            quiet_from=self._read_clock(stored, QUIET_FROM_SETTING, QUIET_PHRASE, delivery.DEFAULT_QUIET_FROM),
            quiet_until=self._read_clock(stored, QUIET_UNTIL_SETTING, QUIET_PHRASE, delivery.DEFAULT_QUIET_UNTIL),
        )

    def _read(self, stored: dict[str, Any], key: str, check: Callable[[object], Any], default: Any) -> Any:
        """The stored value of `key` through its `check`; not stored or failing it: `default` (once in the log)."""
        if key not in stored:
            return default
        try:
            return check(stored[key])
        except _Bad:
            self._spoiled_once(key, stored[key], "the default")
            return default

    def _read_clock(self, stored: dict[str, Any], key: str, phrase: str, default: time) -> time:
        return self._read(stored, key, lambda value: check_clock(value, phrase), default)

    # --- the public settings --------------------------------------------------------------------

    async def part_gap_weeks(self) -> int:
        """Weeks of break between two episodes of a season after which the season is split into parts."""
        return await asyncio.to_thread(self._load_part_gap_weeks)

    def _load_part_gap_weeks(self) -> int:
        with self.ctx.session_factory() as session:
            return self.part_gap_weeks_in(session)

    async def set_part_gap_weeks(self, weeks: int) -> None:
        """Change the break that splits a season into parts (1 to 52 weeks, a ValueError otherwise). Parts are worked
        out from the dates, so the new value applies to cards and events from now on without touching the stored
        episodes."""
        await asyncio.to_thread(self._store, {PART_GAP_SETTING: check_part_gap_weeks(weeks)})

    async def delivery_rules(self) -> delivery.DeliveryRules:
        """The owner's time zone, working days, summary hour and quiet hours; what is not set is the default."""
        return await asyncio.to_thread(self._load_delivery_rules)

    def _load_delivery_rules(self) -> delivery.DeliveryRules:
        with self.ctx.session_factory() as session:
            return self.rules(session)

    async def set_delivery_rules(
        self,
        *,
        tz_name: str | None = None,
        workdays: Sequence[int] | None = None,
        summary_at: time | str | None = None,
        quiet_from: time | str | None = None,
        quiet_until: time | str | None = None,
    ) -> None:
        """Change the given rules (the others stay). Nothing is stored when any value is wrong (a ValueError).

        `workdays` are weekday numbers, Monday is 0; none at all is allowed (every day is a day off). Equal
        `quiet_from` and `quiet_until` mean no quiet hours. A summary hour inside the quiet hours is refused (the rules are
        checked whole, with what is stored): the bot would stay silent on working days. The new rules apply to what is
        already queued."""
        new: dict[str, Any] = {}  # the settings to store, as stored
        if tz_name is not None:
            new[TIMEZONE_SETTING] = check_zone(tz_name)
        if workdays is not None:
            new[WORKDAYS_SETTING] = check_workdays(workdays)
        for key, value, phrase in (
            (SUMMARY_AT_SETTING, summary_at, SUMMARY_AT_PHRASE),
            (QUIET_FROM_SETTING, quiet_from, QUIET_PHRASE),
            (QUIET_UNTIL_SETTING, quiet_until, QUIET_PHRASE),
        ):
            if value is not None:
                new[key] = delivery.format_time(check_clock(value, phrase))
        await asyncio.to_thread(self._check_and_store, new)

    # --- the settings page ----------------------------------------------------------------------

    async def settings(self) -> SettingsView:
        """Every setting in one read, with the choices and the words about this minute (by the stored rules)."""
        return await asyncio.to_thread(self._load_settings)

    def _load_settings(self) -> SettingsView:
        now = self.ctx.clock()
        with self.ctx.session_factory() as session:
            rules = self.rules(session)
            tz_name = self.stored_zone(session)
            weeks = self.part_gap_weeks_in(session)
            platforms = self.my_platforms_in(session)
            country = self.store_country_in(session)
        default_name = getattr(self.ctx.default_tz, "key", None) or zones.UTC
        summary_at, quiet_from, quiet_until = (
            delivery.format_time(at) for at in (rules.summary_at, rules.quiet_from, rules.quiet_until)
        )
        return SettingsView(
            tz_name=tz_name,
            default_tz_name=default_name,
            zones=zones.options(now, tz_name),
            default_label=f"Как в файле настроек запуска: {zones.label(default_name, now)}",
            workdays=rules.workdays,
            summary_at=summary_at,
            quiet_from=quiet_from,
            quiet_until=quiet_until,
            part_gap_weeks=weeks,
            saved=SettingsChange(
                tz_name=tz_name or "", workdays=sorted(rules.workdays), summary_at=summary_at, quiet_from=quiet_from,
                quiet_until=quiet_until, part_gap_weeks=str(weeks), my_platforms=[p.value for p in platforms],
                store_country=country,
            ),
            platforms=tuple(Choice(platform.value, str(info.settings_label)) for platform, info in PLATFORMS.items()),
            countries=tuple(sorted((Choice(c, str(i.label)) for c, i in STORE_COUNTRIES.items()), key=lambda c: c.label)),
            platforms_short=tuple(str(PLATFORMS[platform].label) for platform in platforms),
            now=rules.now_words(self.ctx.now()),
        )

    async def save_settings(self, change: SettingsChange) -> None:
        """Store what `change` holds: every field that was sent or, when a value is wrong, none (`SettingsRefused` names
        the first wrong one, in the order of the page). A field that is None stays as it is stored. The new rules apply
        from the next pass of the delivery queue."""
        await asyncio.to_thread(self._save_settings, change)

    def _save_settings(self, change: SettingsChange) -> None:
        """The checks and the write in one write session: the hours are checked over the stored ones that were not sent,
        and two changes cannot both pass the check."""
        with self.ctx.write_session() as session:
            self._put(session, self._checked(session, change))
            self.after_save(session)
            session.commit()

    def _checked(self, session, change: SettingsChange) -> dict[str, Any]:
        """What was sent as it is stored (None: no record, the default works), or the first refusal."""
        new: dict[str, Any] = {}
        if change.tz_name is not None:
            with _refusing(SettingsField.TIMEZONE):  # «»: the zone of the launch file
                new[TIMEZONE_SETTING] = check_zone(change.tz_name) if change.tz_name else None
        if change.workdays is not None:
            with _refusing(SettingsField.WORKDAYS):
                new[WORKDAYS_SETTING] = check_workdays(change.workdays)
        for key, value, field, phrase in (
            (SUMMARY_AT_SETTING, change.summary_at, SettingsField.SUMMARY_AT, SUMMARY_AT_PHRASE),
            (QUIET_FROM_SETTING, change.quiet_from, SettingsField.QUIET, QUIET_PHRASE),
            (QUIET_UNTIL_SETTING, change.quiet_until, SettingsField.QUIET, QUIET_PHRASE),
        ):
            if value is not None:
                with _refusing(field):
                    new[key] = delivery.format_time(check_clock(value, phrase))
        try:
            self._check_hours(session, new)
        except ValueError as exc:
            clash = str(exc)
            raise SettingsRefused(
                SettingsField.SUMMARY_AT,
                f"{clash[:1].upper()}{clash[1:]} — сводка не придёт. Сдвиньте час сводки или тихие часы",
            ) from exc
        if change.part_gap_weeks is not None:
            with _refusing(SettingsField.PART_GAP_WEEKS):
                new[PART_GAP_SETTING] = check_part_gap_weeks(change.part_gap_weeks)
        if change.my_platforms is not None:
            with _refusing(SettingsField.MY_PLATFORMS):
                new[MY_PLATFORMS_SETTING] = check_platforms(change.my_platforms)
        if change.store_country is not None:
            with _refusing(SettingsField.STORE_COUNTRY):
                new[STORE_COUNTRY_SETTING] = check_country(change.store_country)
        return new

    def _check_hours(self, session, new: dict[str, Any]) -> None:
        """The hours of `new` over the stored ones can send a summary (a ValueError otherwise). No hour in `new`: nothing
        to check — rules stored before the check existed may clash, and changing something else must still work."""
        hours = {field: delivery.parse_time(new[key]) for key, field in _TIME_FIELDS.items() if key in new}
        if hours:
            replace(self.rules(session), **hours).check()

    def _check_and_store(self, new: dict[str, Any]) -> None:
        """Store `new` only when the rules it makes (the stored ones with these values over them) can send a summary.
        Read, check and write are in one write session: two changes cannot both pass the check."""
        with self.ctx.write_session() as session:
            self._check_hours(session, new)
            self._put(session, new)
            session.commit()

    def _store(self, values: dict[str, Any]) -> None:
        with self.ctx.write_session() as session:
            self._put(session, values)
            session.commit()

    @staticmethod
    def _put(session, values: dict[str, Any]) -> None:
        for key, value in values.items():
            record = session.get(SettingRecord, key)
            if value is None:  # not set: the record goes and the default works again
                if record is not None:
                    session.delete(record)
            elif record is None:
                session.add(SettingRecord(key=key, value=value))
            else:
                record.value = value
