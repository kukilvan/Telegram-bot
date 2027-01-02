"""The country of the stores and the work days of an instance whose owner has chosen none, by the time zone of the launch file.

Pure but for one file of the package `tzdata`, `zone.tab` («zone → country»), read once per process. The zone is the one
of the launch file (`BOT_TIMEZONE`), never the one of Settings: a zone changed there on a journey moves neither the
prices nor the work days (spec 3.1 of stage 8.3). `settings_store` asks `home_of`; a country the stores do not know gives
the default country with the work days of its own; no zone, `UTC` or an unknown name gives both defaults.
"""

import functools
import logging
from dataclasses import dataclass
from importlib import resources

from app.tracker.delivery import DEFAULT_WORKDAYS
from app.tracker.platforms import DEFAULT_COUNTRY, STORE_COUNTRIES

logger = logging.getLogger(__name__)

SUNDAY_TO_THURSDAY = frozenset({6, 0, 1, 2, 3})  # Monday is 0, as in `date.weekday()`
# Where the week is so: Bahrain, Bangladesh, Algeria, Egypt, Israel, Iraq, Jordan, Kuwait, Libya, Maldives, Oman,
# Palestine, Qatar, Saudi Arabia, Sudan, Syria, Yemen. The Emirates moved to Monday–Friday in 2022
SUNDAY_COUNTRIES = frozenset({
    "bh", "bd", "dz", "eg", "il", "iq", "jo", "kw", "ly", "mv", "om", "ps", "qa", "sa", "sd", "sy", "ye",
})

# The old names of zones, which `zone.tab` does not have: those of the countries of the stores and of the Sunday week
OLD_ZONES: dict[str, tuple[str, ...]] = {
    "ar": (
        "America/Argentina/ComodRivadavia", "America/Buenos_Aires", "America/Catamarca", "America/Cordoba", "America/Jujuy",
        "America/Mendoza", "America/Rosario",
    ),
    "au": (
        "Australia/ACT", "Australia/Canberra", "Australia/Currie", "Australia/LHI", "Australia/NSW", "Australia/North",
        "Australia/Queensland", "Australia/South", "Australia/Tasmania", "Australia/Victoria", "Australia/West",
        "Australia/Yancowinna",
    ),
    "bd": ("Asia/Dacca",),
    "br": ("America/Porto_Acre", "Brazil/Acre", "Brazil/DeNoronha", "Brazil/East", "Brazil/West"),
    "ca": (
        "America/Montreal", "America/Nipigon", "America/Pangnirtung", "America/Rainy_River", "America/Thunder_Bay",
        "America/Yellowknife", "Canada/Atlantic", "Canada/Central", "Canada/Eastern", "Canada/Mountain",
        "Canada/Newfoundland", "Canada/Pacific", "Canada/Saskatchewan", "Canada/Yukon",
    ),
    "eg": ("Egypt",),
    "gb": ("Europe/Belfast", "GB", "GB-Eire"),
    "ie": ("Eire",),
    "il": ("Asia/Tel_Aviv", "Israel"),
    "in": ("Asia/Calcutta",),
    "jp": ("Japan",),
    "kr": ("ROK",),
    "ly": ("Libya",),
    "mx": ("America/Ensenada", "America/Santa_Isabel", "Mexico/BajaNorte", "Mexico/BajaSur", "Mexico/General"),
    "nz": ("Antarctica/South_Pole", "NZ", "NZ-CHAT"),
    "pl": ("Poland",),
    "pt": ("Portugal",),
    "ru": ("W-SU",),
    "sg": ("Singapore",),
    "tr": ("Asia/Istanbul", "Turkey"),
    "ua": ("Europe/Kiev", "Europe/Uzhgorod", "Europe/Zaporozhye"),
    "us": (
        "America/Atka", "America/Fort_Wayne", "America/Indianapolis", "America/Knox_IN", "America/Louisville",
        "America/Shiprock", "Navajo", "US/Alaska", "US/Aleutian", "US/Arizona", "US/Central", "US/East-Indiana",
        "US/Eastern", "US/Hawaii", "US/Indiana-Starke", "US/Michigan", "US/Mountain", "US/Pacific",
    ),
}


@dataclass(frozen=True)
class Home:
    """What works until the owner chooses in Settings."""

    country: str  # a code of `STORE_COUNTRIES`
    workdays: frozenset[int]


def read_zone_table() -> str:
    """The text of `zone.tab` of `tzdata`."""
    return resources.files("tzdata").joinpath("zoneinfo", "zone.tab").read_text(encoding="utf-8")


@functools.cache
def _countries_of_zones() -> dict[str, str]:
    """Zone → country code in small letters. Empty, with a line in the log, when the table cannot be read."""
    try:
        rows = [line.split("\t") for line in read_zone_table().splitlines() if line and not line.startswith("#")]
        countries = {row[2]: row[0].lower() for row in rows}
    except (OSError, ImportError, ValueError, IndexError) as error:
        logger.warning("the table of time zones and countries cannot be read: %r; the default country and work days", error)
        return {}
    countries.update({name: country for country, names in OLD_ZONES.items() for name in names})
    return countries


def home_of(zone: str | None) -> Home:
    """The country of the stores and the work days for the zone of the launch file, by its name (None: it has none)."""
    country = _countries_of_zones().get(zone or "")
    if country is None:
        return Home(DEFAULT_COUNTRY, DEFAULT_WORKDAYS)
    return Home(
        country if country in STORE_COUNTRIES else DEFAULT_COUNTRY,
        SUNDAY_TO_THURSDAY if country in SUNDAY_COUNTRIES else DEFAULT_WORKDAYS,
    )
