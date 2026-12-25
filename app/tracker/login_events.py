"""The login report (pure): the types of its two events, their payload, their texts and the sample of «Тестовое событие».

`web_login` is a right password, `web_login_locked` the wrong try that begins a lock (spec 6.1 of stage 7.2). Neither has
a title, so the Feed never shows them. The web gives the facts (the device in words, the public address or None, the
key of the fact) and never writes a text; the payload keeps the facts with the moment, and the text is made from them
when the report is read for a send (`queued_text`), so its day word is the one of the send (KI-82). A report queued
before that kept its text instead and goes out with it.

The words of a device that differ by language (`UNKNOWN_DEVICE`, `YANDEX_BROWSER`) are kept with a sign-in and with a
report as text, in the language of that day; `shown_device` reads them in the language of now.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from app.language import Phrase, both_texts, say
from app.tracker.event_words import sample
from app.tracker.moment_words import moment_in_words
from app.tracker.sources.dates import parse_moment

WEB_LOGIN = "web_login"
WEB_LOGIN_LOCKED = "web_login_locked"
TYPES = (WEB_LOGIN, WEB_LOGIN_LOCKED)

UNKNOWN_DEVICE = Phrase("неизвестное устройство", "unknown device")
YANDEX_BROWSER = Phrase("Яндекс Браузер", "Yandex Browser")
SAMPLE_DEVICE = "Android, Chrome"
SAMPLE_ADDRESS = "203.0.113.5"  # an address of the range kept for examples
SAMPLE_MOMENT = Phrase("сегодня в 14:32", "today at 14:32")


def shown_device(kept: str) -> str:
    """The words of a device kept as text, in the language of now."""
    for word in (YANDEX_BROWSER, UNKNOWN_DEVICE):
        for written in both_texts(word):
            kept = kept.replace(written, str(word))
    return kept


def dedup_key(event_type: str, unique: str) -> str:
    """One report of each fact: a login by its `sid`, a lock by the end of the lock."""
    return f"{event_type}:{unique}"


def payload_of(device: str, address: str | None, moment: datetime) -> dict[str, str | None]:
    """What the event of a report keeps; `moment` is naive UTC."""
    return {"device": device, "address": address, "moment": moment.isoformat(timespec="seconds")}


def moment_of(payload: Mapping[str, Any]) -> datetime | None:
    """The moment of the fact a payload keeps (naive UTC); None for a payload without one. Read strictly: it is ours."""
    return parse_moment(payload.get("moment"))


def _address_words(address: str | None) -> str:
    return say(f", адрес {address}", f", address {address}") if address else ""


def login_text(device: str, moment: str, address: str | None) -> str:
    where = _address_words(address)
    return say(
        f"🔐 Вход в приложение: {device}, {moment}{where}.\n"
        "Если это были не вы — откройте Настройки и нажмите «Выйти на всех устройствах», затем смените WEB_PASSWORD в .env.",
        f"🔐 Sign-in to the app: {device}, {moment}{where}.\n"
        "If this was not you, open Settings and press “Sign out on all devices”, then change WEB_PASSWORD in .env.",
    )


def locked_text(device: str, moment: str, address: str | None) -> str:
    where = _address_words(address)
    return say(
        "⚠️ Вход в приложение закрыт на 15 минут: 5 неверных паролей подряд. "
        f"Последняя попытка: {device}, {moment}{where}.\n"
        "Если это были не вы — смените WEB_PASSWORD в .env.",
        "⚠️ Sign-in to the app is locked for 15 minutes: 5 wrong passwords in a row. "
        f"The last try: {device}, {moment}{where}.\n"
        "If this was not you, change WEB_PASSWORD in .env.",
    )


def text_of(event_type: str, device: str, moment: str, address: str | None) -> str:
    """The text of a report; a type that is no report is a `ValueError`."""
    if event_type == WEB_LOGIN:
        return login_text(device, moment, address)
    if event_type == WEB_LOGIN_LOCKED:
        return locked_text(device, moment, address)
    raise ValueError(event_type)


def queued_text(event_type: str, payload: Mapping[str, Any], moment: datetime | None, now: datetime) -> str:
    """The text of a queued report at its send. `moment` (that of `moment_of`) and `now` are on the owner's wall clock
    (naive). Without a moment the payload is one queued with its text, which is sent as it is; a payload with neither
    the facts nor a text is a `ValueError`."""
    if moment is None:
        if "text" in payload:
            return payload["text"]
    elif "device" in payload:
        return text_of(event_type, shown_device(payload["device"]), moment_in_words(moment, now), payload.get("address"))
    raise ValueError(f"a {event_type} report has neither its facts nor a text")


# (id, menu label, message text) of the sample of «Тестовое событие»
TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [
    (
        "web-login", Phrase("Вход в приложение", "Sign-in to the app"),
        sample(lambda: login_text(SAMPLE_DEVICE, str(SAMPLE_MOMENT), SAMPLE_ADDRESS)),
    ),
]
