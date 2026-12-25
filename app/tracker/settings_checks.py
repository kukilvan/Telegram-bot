"""The settings of the owner as stored: the names and defaults of the rows, one check per field with the phrase for the owner (pure).

The checks are shared by the page, by the older methods and by the reading of what is stored (`settings_store`): a value
that fails one is a `BadSetting`, whose `text` is the phrase for the owner in the language of now.
"""

import re
from datetime import time, timedelta

from app.language import SETTING, Language, Phrase, say
from app.tracker import delivery, zones
from app.tracker import seasons as season_logic
from app.tracker.platforms import PLATFORMS, STORE_COUNTRIES

PART_GAP_SETTING = "part_gap_weeks"
DEFAULT_PART_GAP_WEEKS = season_logic.DEFAULT_PART_GAP // timedelta(weeks=1)  # the default lives in `seasons`
MAX_PART_GAP_WEEKS = 52

# settings of the delivery rules (absent: the default of `delivery`; the time zone falls back to the one the core was given)
TIMEZONE_SETTING = "timezone"
WORKDAYS_SETTING = "workdays"  # weekday numbers, Monday is 0
SUMMARY_AT_SETTING = "summary_at"  # "15:00"
QUIET_FROM_SETTING = "quiet_from"
QUIET_UNTIL_SETTING = "quiet_until"
MY_PLATFORMS_SETTING = "my_platforms"  # the values of `Platform`
STORE_COUNTRY_SETTING = "store_country"  # the code of the country
LANGUAGE_SETTING = SETTING  # "ru" or "en", read at the start by `app.language`
_WEEKS = re.compile(r"[0-9]{1,3}")

SUMMARY_AT_PHRASE = Phrase("Час сводки: время пишется так — 15:00", "Summary hour: write the time like 15:00")
QUIET_PHRASE = Phrase("Тихие часы: время пишется так — 21:00", "Quiet hours: write the time like 21:00")


class BadSetting(ValueError):
    """A value a field does not take. `text` is the phrase for the owner."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.text = text


def check_zone(name: object) -> str:
    """A name of `zones.known_names()`; the synonyms are in it, `posixrules` and the like are not."""
    if not isinstance(name, str) or name not in zones.known_names():
        raise BadSetting(say("Такого часового пояса нет — выберите его из списка", "No such time zone — choose it from the list"))
    return name


def check_workdays(days: object) -> list[int]:
    """Weekday numbers from 0 (Monday) to 6, each once, in order; none at all is allowed."""
    try:
        ordered = sorted(set(days))  # type: ignore[arg-type]
    except TypeError:  # not a collection, or numbers mixed with texts
        ordered = [None]
    if any(not isinstance(d, int) or isinstance(d, bool) or not 0 <= d <= 6 for d in ordered):
        raise BadSetting(say("Рабочие дни: выберите дни недели из списка", "Work days: choose days of the week from the list"))
    return ordered


def check_clock(value: object, phrase: str) -> time:
    """A time of day written «7:30» or «07:30» (or a `time`); `phrase` is what the owner reads when it is not."""
    try:
        return delivery.parse_time(value)  # type: ignore[arg-type]
    except ValueError:
        raise BadSetting(phrase) from None


def check_part_gap_weeks(value: object) -> int:
    """Whole weeks from one to `MAX_PART_GAP_WEEKS`: a number, or the text of the form."""
    if isinstance(value, str):
        value = int(value.strip()) if _WEEKS.fullmatch(value.strip()) else None
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= MAX_PART_GAP_WEEKS:
        raise BadSetting(say(
            f"Части сезона: число недель — целое, от 1 до {MAX_PART_GAP_WEEKS}",
            f"Season parts: the number of weeks is a whole number from 1 to {MAX_PART_GAP_WEEKS}",
        ))
    return value


def check_platforms(values: object) -> list[str]:
    """At least one platform, all of the table: their values, in the order of the table."""
    try:
        chosen = set(values) if isinstance(values, (list, tuple, set, frozenset)) else {None}
    except TypeError:  # a list inside
        chosen = {None}
    if not chosen:
        raise BadSetting(say("Мои платформы: отметьте хотя бы одну платформу", "My platforms: mark at least one platform"))
    if not chosen <= {platform.value for platform in PLATFORMS}:
        raise BadSetting(say("Мои платформы: выберите платформы из списка", "My platforms: choose platforms from the list"))
    return [platform.value for platform in PLATFORMS if platform.value in chosen]


def check_language(value: object) -> str:
    """A code of `Language`: «ru» or «en»."""
    if not isinstance(value, str) or value not in {language.value for language in Language}:
        raise BadSetting(say("Язык: выберите язык из списка", "Language: choose a language from the list"))
    return value


def check_country(code: object) -> str:
    """A code of `STORE_COUNTRIES`."""
    if not isinstance(code, str) or code not in STORE_COUNTRIES:
        raise BadSetting(say("Страна магазинов: выберите страну из списка", "Store country: choose a country from the list"))
    return code
