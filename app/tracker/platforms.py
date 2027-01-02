"""The platforms of the tracker and the countries of the stores: where a game comes out, whose region its dates are, and the words of the other regions.

Pure: no database, no network. Everything that depends on a platform or a country lives in the two tables here and is
read from them (rule 6 of `docs/coding-standards.md`); the order of the rows is the order everywhere: the settings, the
card and the list of a message. A word of a table is a phrase in both languages: take it through `str()`.
"""

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import quote

from app.language import Phrase, both_texts


class Platform(StrEnum):
    """The values live in the database and in the addresses; they never change."""

    PC = "pc"
    PS5 = "ps5"
    XBOX_SERIES = "xbox_series"
    SWITCH_2 = "switch_2"
    SWITCH = "switch"
    META_QUEST = "meta_quest"


@dataclass(frozen=True)
class OlderPlatform:
    """The console whose games a newer one runs (backward compatibility): where the date of the older version is read."""

    label: str
    igdb_id: int


@dataclass(frozen=True)
class PlatformInfo:
    """A platform of the tracker: its own IGDB numbers (one or more, ADR 0018: the earliest date among them is the
    platform's own date, with no text) and at most one older platform."""

    settings_label: Phrase | str  # in the settings
    label: Phrase | str  # in the card and in the messages; a name that is the same in both languages is plain
    igdb_ids: tuple[int, ...]
    older: OlderPlatform | None = None


# ПК: Windows (6) as IGDB names it — Mac and Linux are not platforms of the tracker — and SteamVR (163), where IGDB puts
# the PC version of a VR game. Meta Quest: Quest 3 (471, Quest 3S included), Quest 2 (386) and the first Quest (384) —
# one app in the Meta store. Not taken: 162 «Oculus VR», 385 Rift, 161 Windows Mixed Reality, 387 Go, the PlayStation VR
# headsets (spec 1.2 of stage 6.5)
PLATFORMS: dict[Platform, PlatformInfo] = {
    Platform.PC: PlatformInfo(Phrase("ПК", "PC"), Phrase("ПК", "PC"), (6, 163)),
    Platform.PS5: PlatformInfo("PlayStation 5", "PS5", (167,), OlderPlatform("PS4", 48)),
    Platform.XBOX_SERIES: PlatformInfo("Xbox Series X|S", "Xbox Series X|S", (169,), OlderPlatform("Xbox One", 49)),
    Platform.SWITCH_2: PlatformInfo("Nintendo Switch 2", "Switch 2", (508,), OlderPlatform("Switch", 130)),
    Platform.SWITCH: PlatformInfo("Nintendo Switch", "Switch", (130,)),
    Platform.META_QUEST: PlatformInfo("Meta Quest", "Meta Quest", (471, 386, 384)),
}
DEFAULT_PLATFORMS = (Platform.PC, Platform.PS5)


def _igdb_labels() -> dict[int, Phrase | str]:
    labels: dict[int, Phrase | str] = {}
    for info in PLATFORMS.values():
        for number in info.igdb_ids:
            labels.setdefault(number, info.label)
        if info.older:
            labels.setdefault(info.older.igdb_id, info.older.label)
    return labels


# Every IGDB number the tracker knows, its own and the older ones, in the order of the table with each older one right
# after its newer (the line of platforms of a suggestion: «ПК, PS5, PS4, …, Meta Quest», each label once)
IGDB_LABELS: dict[int, Phrase | str] = _igdb_labels()


def shown_line(line: str | None) -> str | None:
    """A line of platform labels that was kept as text («ПК, PS5»: an offer of «Входящие»), in the language of now."""
    if not line:
        return line
    words = {
        written: str(label) for label in IGDB_LABELS.values() if isinstance(label, Phrase) for written in both_texts(label)
    }
    return ", ".join(words.get(part, part) for part in line.split(", "))

# The regions of IGDB, as its `release_region` numbers them
WORLD, EUROPE, NORTH_AMERICA = 8, 1, 2
AUSTRALIA, NEW_ZEALAND, JAPAN, CHINA, ASIA, KOREA, BRAZIL = 3, 4, 5, 6, 7, 9, 10
NO_REGION = 0  # a record without a region (or one IGDB has not had before)

# «в Японии»: where a date outside the regions of the country is, as the card says it (spec 1.1 of stage 9.1b). Every
# country has the world, which never needs a word
REGION_WORDS: dict[int, Phrase] = {
    EUROPE: Phrase("в Европе", "in Europe"), NORTH_AMERICA: Phrase("в Северной Америке", "in North America"),
    AUSTRALIA: Phrase("в Австралии", "in Australia"), NEW_ZEALAND: Phrase("в Новой Зеландии", "in New Zealand"),
    JAPAN: Phrase("в Японии", "in Japan"), CHINA: Phrase("в Китае", "in China"), ASIA: Phrase("в Азии", "in Asia"),
    KOREA: Phrase("в Корее", "in Korea"), BRAZIL: Phrase("в Бразилии", "in Brazil"),
    NO_REGION: Phrase("в другой стране", "in another country"),
}


@dataclass(frozen=True)
class StoreCountry:
    label: Phrase
    playstation_locale: str | None  # «en-il»: the store of the country in the address of PlayStation Store; None: no store
    regions: tuple[int, ...]  # whose date of a game is the date of the country, the first that has one


_EUROPEAN = (WORLD, EUROPE, NORTH_AMERICA)
_AMERICAN = (WORLD, NORTH_AMERICA, EUROPE)
_ASIAN = (WORLD, ASIA, EUROPE)  # India, Singapore and the Gulf
# The countries Steam has prices for (`.scratch/8-3-template/checks.md`), by the Russian label; Settings put them in the
# order of the language of now. The stores of PlayStation were opened one by one on 2027-01-02 (ticket 8.3.01): None is a
# country whose address leads to another store; the language is the one of the country where the store has it
STORE_COUNTRIES: dict[str, StoreCountry] = {
    "au": StoreCountry(Phrase("Австралия", "Australia"), "en-au", (WORLD, AUSTRALIA, EUROPE)),
    "at": StoreCountry(Phrase("Австрия", "Austria"), "de-at", _EUROPEAN),
    "az": StoreCountry(Phrase("Азербайджан", "Azerbaijan"), None, _EUROPEAN),
    "ar": StoreCountry(Phrase("Аргентина", "Argentina"), "es-ar", _AMERICAN),
    "am": StoreCountry(Phrase("Армения", "Armenia"), None, _EUROPEAN),
    "by": StoreCountry(Phrase("Беларусь", "Belarus"), None, _EUROPEAN),
    "be": StoreCountry(Phrase("Бельгия", "Belgium"), "nl-be", _EUROPEAN),
    "bg": StoreCountry(Phrase("Болгария", "Bulgaria"), "en-bg", _EUROPEAN),
    "br": StoreCountry(Phrase("Бразилия", "Brazil"), "pt-br", (WORLD, BRAZIL, NORTH_AMERICA)),
    "gb": StoreCountry(Phrase("Великобритания", "United Kingdom"), "en-gb", _EUROPEAN),
    "hu": StoreCountry(Phrase("Венгрия", "Hungary"), "en-hu", _EUROPEAN),
    "de": StoreCountry(Phrase("Германия", "Germany"), "de-de", _EUROPEAN),
    "gr": StoreCountry(Phrase("Греция", "Greece"), "en-gr", _EUROPEAN),
    "ge": StoreCountry(Phrase("Грузия", "Georgia"), None, _EUROPEAN),
    "dk": StoreCountry(Phrase("Дания", "Denmark"), "da-dk", _EUROPEAN),
    "il": StoreCountry(Phrase("Израиль", "Israel"), "en-il", _EUROPEAN),
    "in": StoreCountry(Phrase("Индия", "India"), "en-in", _ASIAN),
    "ie": StoreCountry(Phrase("Ирландия", "Ireland"), "en-ie", _EUROPEAN),
    "es": StoreCountry(Phrase("Испания", "Spain"), "es-es", _EUROPEAN),
    "it": StoreCountry(Phrase("Италия", "Italy"), "it-it", _EUROPEAN),
    "kz": StoreCountry(Phrase("Казахстан", "Kazakhstan"), None, _EUROPEAN),
    "ca": StoreCountry(Phrase("Канада", "Canada"), "en-ca", _AMERICAN),
    "mx": StoreCountry(Phrase("Мексика", "Mexico"), "es-mx", _AMERICAN),
    "nl": StoreCountry(Phrase("Нидерланды", "Netherlands"), "nl-nl", _EUROPEAN),
    "nz": StoreCountry(Phrase("Новая Зеландия", "New Zealand"), "en-nz", (WORLD, NEW_ZEALAND, AUSTRALIA, EUROPE)),
    "no": StoreCountry(Phrase("Норвегия", "Norway"), "no-no", _EUROPEAN),
    "ae": StoreCountry(Phrase("ОАЭ", "United Arab Emirates"), "en-ae", _ASIAN),
    "pl": StoreCountry(Phrase("Польша", "Poland"), "pl-pl", _EUROPEAN),
    "pt": StoreCountry(Phrase("Португалия", "Portugal"), "pt-pt", _EUROPEAN),
    "ru": StoreCountry(Phrase("Россия", "Russia"), None, _EUROPEAN),
    "ro": StoreCountry(Phrase("Румыния", "Romania"), "en-ro", _EUROPEAN),
    "us": StoreCountry(Phrase("США", "United States"), "en-us", _AMERICAN),
    "sa": StoreCountry(Phrase("Саудовская Аравия", "Saudi Arabia"), "en-sa", _ASIAN),
    "sg": StoreCountry(Phrase("Сингапур", "Singapore"), "en-sg", _ASIAN),
    "tr": StoreCountry(Phrase("Турция", "Turkey"), "en-tr", _EUROPEAN),
    "uz": StoreCountry(Phrase("Узбекистан", "Uzbekistan"), None, _EUROPEAN),
    "ua": StoreCountry(Phrase("Украина", "Ukraine"), "ru-ua", _EUROPEAN),
    "fi": StoreCountry(Phrase("Финляндия", "Finland"), "fi-fi", _EUROPEAN),
    "fr": StoreCountry(Phrase("Франция", "France"), "fr-fr", _EUROPEAN),
    "cz": StoreCountry(Phrase("Чехия", "Czechia"), "en-cz", _EUROPEAN),
    "ch": StoreCountry(Phrase("Швейцария", "Switzerland"), "de-ch", _EUROPEAN),
    "se": StoreCountry(Phrase("Швеция", "Sweden"), "sv-se", _EUROPEAN),
    "za": StoreCountry(Phrase("ЮАР", "South Africa"), "en-za", _EUROPEAN),
    "kr": StoreCountry(Phrase("Южная Корея", "South Korea"), "ko-kr", (WORLD, KOREA, ASIA)),
    "jp": StoreCountry(Phrase("Япония", "Japan"), "ja-jp", (WORLD, JAPAN, ASIA)),
}
DEFAULT_COUNTRY = "us"  # when the zone of the launch file says no country of the table (`home_country`)


def steam_url(steam_id: str) -> str:
    """The page of a game in the Steam store (the same in every country): the link of the card and the button under
    the messages of Steam."""
    return f"https://store.steampowered.com/app/{steam_id}/"


def steam_program_url(steam_id: str) -> str:
    """The page of a game in the Steam program on the PC (spec 2 of stage 6.7); "" when the number is not digits, so the
    web link alone is given."""
    return f"steam://store/{steam_id}" if steam_id.isascii() and steam_id.isdigit() else ""


def meta_store_url(meta_store_id: str | None, original_name: str) -> str:
    """The page of a game in the Meta store by its number; no number — the store's search by the original name (the
    store is in English). The same in every country, and never asked by the tracker (spec 6.2 of stage 6.5)."""
    if meta_store_id:
        return f"https://www.meta.com/experiences/{meta_store_id}/"
    return f"https://www.meta.com/experiences/search/?q={quote(original_name, safe='')}"
