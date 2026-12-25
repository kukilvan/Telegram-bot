"""The events of Russian in games (pure): the texts, the keys, the payloads, the samples of «Тестовое событие» and `TYPES`.

Spec 5.8 of stage 9.1b. Pure: no database, no network, no clock. What appeared is decided by `russian.appeared`, the
reference point by `russian.is_reference`; here the parts become a message. Each event is its own message (no folding),
a line each in a summary and in «Недавно». The official event: «🎮 В «Stray» появился русский текст», «… появилась
русская озвучка», «… появились русский текст и озвучка», with « (ПК)» at the end by the rule of the line (official
data from Steam, the owner plays on another platform too); in English “🎮 Stray: Russian text added (PC)”. Its key is `moved_key("game:<id>:russian:official:<parts>",
previous_look)`: found again after a failed store — dropped; a real later appearance — told. The fan event: «🎮 Для
«Baldur’s Gate 3» вышла народная русская озвучка», «… вышел народный русский перевод текста», «… вышли народный русский
перевод текста и озвучка», « (ПК)» when the owner plays on another platform too (ZoG's data is about the PC version);
its key is `moved_key("game:<id>:russian:fan:<page>:<parts>", previous_look)`. `TYPES` is the one list of the types
(the buttons read it: «📄 Карточка», then «🛒 Открыть в Steam» when the payload has `steam_id`, «🌐 Страница перевода»
when it has `zog_page`).
"""

from datetime import datetime
from typing import Any

from app.language import Phrase, say
from app.tracker.dedup import moved_key
from app.tracker.event_words import DetectedEvent, both
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind
from app.tracker.russian import PC_MARK, Support, parts_key

_ICON = KINDS[TitleKind.GAME].icon

OFFICIAL = "game_russian_official"
FAN = "game_russian_fan"
TYPES = (OFFICIAL, FAN)  # the one list of the types of the events of Russian


def official_text(name: str, parts: Support, pc: bool) -> str:
    """«🎮 В «Stray» появился русский текст»; voice — «появилась русская озвучка»; both — «появились русский текст и
    озвучка»; « (ПК)» at the end when `pc`."""
    if parts.text and parts.voice:
        what = say("появились русский текст и озвучка", "Russian text and voice added")
    elif parts.text:
        what = say("появился русский текст", "Russian text added")
    else:
        what = say("появилась русская озвучка", "Russian voice added")
    text = say(f"{_ICON} В «{name}» {what}", f"{_ICON} {name}: {what}")
    return f"{text} {PC_MARK}" if pc else text


def official_payload(name: str, parts: Support, source: str, steam_id: str | None, pc: bool) -> dict[str, Any]:
    """`{"text", "name", "parts", "source", "steam_id", "pc"}` of an official event."""
    return {
        "text": official_text(name, parts, pc), "name": name, "parts": parts_key(parts), "source": source,
        "steam_id": steam_id, "pc": pc,
    }


def official_event(
    title_id: int, name: str, parts: Support, source: str, steam_id: str | None, pc: bool, previous_look: datetime
) -> DetectedEvent:
    """The event of the official parts that appeared; `previous_look` — the moment of the stored look it compares with."""
    key = moved_key(f"game:{title_id}:russian:official:{parts_key(parts)}", previous_look)
    [event] = both(lambda: [DetectedEvent.of_payload(OFFICIAL, key, official_payload(name, parts, source, steam_id, pc))])
    return event


def fan_text(name: str, parts: Support, pc: bool) -> str:
    """«🎮 Для «Lorelei and the Laser Eyes» вышел народный русский перевод текста»; voice — «вышла народная русская
    озвучка»; both — «вышли народный русский перевод текста и озвучка»; « (ПК)» at the end when `pc`."""
    if parts.text and parts.voice:
        what = say("вышли народный русский перевод текста и озвучка", "text and voice")
    elif parts.text:
        what = say("вышел народный русский перевод текста", "text")
    else:
        what = say("вышла народная русская озвучка", "voice")
    text = say(f"{_ICON} Для «{name}» {what}", f"{_ICON} {name}: fan translation into Russian: {what}")
    return f"{text} {PC_MARK}" if pc else text


def fan_payload(name: str, parts: Support, zog_page: str, pc: bool) -> dict[str, Any]:
    """`{"text", "name", "parts", "zog_page", "pc"}` of a fan event."""
    return {"text": fan_text(name, parts, pc), "name": name, "parts": parts_key(parts), "zog_page": zog_page, "pc": pc}


def fan_event(
    title_id: int, name: str, parts: Support, zog_page: str, pc: bool, previous_look: datetime
) -> DetectedEvent:
    """The event of the fan parts that appeared on the ZoG page `zog_page`; `previous_look` — the moment of the stored
    ZoG state it compares with."""
    key = moved_key(f"game:{title_id}:russian:fan:{zog_page}:{parts_key(parts)}", previous_look)
    [event] = both(lambda: [DetectedEvent.of_payload(FAN, key, fan_payload(name, parts, zog_page, pc))])
    return event


# --- «Тестовое событие» ---------------------------------------------------------------------------------------------

_SAMPLE_GAME = ("Hollow Knight: Silksong", "1030300")  # the button of the sample opens the page of a real game


def _sample_official() -> tuple[str, dict[str, Any]]:
    name, steam_id = _SAMPLE_GAME
    return OFFICIAL, official_payload(name, Support(False, True), "steam", steam_id, False)


def _sample_fan() -> tuple[str, dict[str, Any]]:
    return FAN, fan_payload("Baldur’s Gate 3", Support(False, True), "baldurs_gate_3", False)


# (id, menu label, the events of the sample: type and payload each) — events of the real type, so the button works
TEST_SAMPLES: list[tuple[str, Phrase, Any]] = [
    ("game-russian", Phrase("Игра: появился русский язык", "Game: Russian added"), lambda: [_sample_official()]),
    ("game-russian-fan", Phrase("Игра: народный перевод", "Game: fan translation"), lambda: [_sample_fan()]),
]
