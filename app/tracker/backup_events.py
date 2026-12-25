"""The event «copy not made» (pure): the reasons, the messages of both places (on this PC, to Google Drive), the once-a-day key and the samples of «Тестовое событие».

It sits next to `failures.py` (the same sort of message: a failure the owner can do something about) but in a module of
its own (rule 7): `failures.py` is about titles that could not be checked, this one is about copies. The event has no
title, so the Feed does not show it; it is delivered by the delivery rules. The Google Drive reasons (spec 4.6 of stage
7.1) are keys stored in `google_drive_state.json`; their texts and the rule «at once or at the 2nd failure in a row»
live here, the notice after «Сделать копию сейчас» and the line of Settings take the same texts.
"""

import errno
import sqlite3
from collections.abc import Callable
from datetime import date

from app.language import Phrase, say
from app.tracker.event_words import DetectedEvent, both, sample

BACKUP_FAILED = "backup_failed"  # event type

LOCAL = "local"  # the place of the copy: on this PC
DRIVE = "drive"  # the place of the copy: in Google Drive

# the reasons of a copy that did not go to Google Drive (spec 4.6), as stored in the state file
CONNECTION = "connection"  # no answer, DNS, timeout
SIGN_IN = "sign_in"  # invalid_grant on refresh, 401 after a refresh, the token file gone
FULL = "full"  # 403 storageQuotaExceeded
DOWN = "down"  # 5xx, 429, 403 rateLimitExceeded / userRateLimitExceeded
NO_COPY = "no_copy"  # no copy on the PC to send
UNKNOWN = "unknown"  # anything else, the archive too
DRIVE_REASONS: dict[str, Phrase] = {
    CONNECTION: Phrase("нет связи с Google Drive", "no connection to Google Drive"),
    SIGN_IN: Phrase(
        "Google Drive не принял вход — подключите его заново в Настройках",
        "Google Drive did not accept the sign-in — connect it again in Settings",
    ),
    FULL: Phrase("в Google Drive нет места", "there is no space in Google Drive"),
    DOWN: Phrase("Google Drive сейчас недоступен", "Google Drive is not available now"),
    NO_COPY: Phrase("на этом ПК нет копии базы", "there is no backup on this PC"),
    UNKNOWN: Phrase("неизвестная ошибка, подробности в журнале", "unknown error, details in the log"),
}
REPORTED_AT_ONCE = frozenset({SIGN_IN, FULL, NO_COPY})  # the others wait for the 2nd failure in a row
RETRY = Phrase("Попробую снова через час.", "I will try again in an hour.")

NO_SPACE = Phrase("на диске нет места", "no space on the disk")
OTHER_ERROR = Phrase("ошибка, подробности в журнале", "an error, details in the log")
SAMPLE_LAST = Phrase("вчера в 18:32", "yesterday at 18:32")


def reason_of(exc: BaseException) -> str:
    """The reason of a failed copy for the owner, in the language of now: no room on the disk (the file system says so,
    or SQLite does while it writes the copy), else «ошибка, подробности в журнале»; the text of the exception stays in the
    log."""
    if isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
        return str(NO_SPACE)
    if isinstance(exc, sqlite3.OperationalError) and getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
        return str(NO_SPACE)
    return str(OTHER_ERROR)


def dedup_key(place: str, day: date) -> str:
    """One report of each place a day; `day` is the owner's date."""
    return f"{BACKUP_FAILED}:{place}:{day.isoformat()}"


def local_text(reason: str, last: str | None, *, folder_read: bool = True) -> str:
    """«⚠️ Копия базы не сделана: на диске нет места. Последняя — вчера в 18:32. Попробую снова через час.»; `last` is
    the newest copy in words, None when the PC has none. When the folder of the copies could not be read, nothing is
    said of the last copy."""
    if not folder_read:
        return say(f"⚠️ Копия базы не сделана: {reason}. {RETRY}", f"⚠️ The backup was not made: {reason}. {RETRY}")
    if last:
        after = say(f"Последняя — {last}.", f"The latest one: {last}.")
    else:
        after = say("Копий базы на этом ПК пока нет.", "There are no backups on this PC yet.")
    return say(f"⚠️ Копия базы не сделана: {reason}. {after} {RETRY}", f"⚠️ The backup was not made: {reason}. {after} {RETRY}")


def drive_reason(key: str | None) -> str:
    """The text of a reason key; a key this version does not know (a state file of another version) — «unknown»."""
    return str(DRIVE_REASONS[key if key in DRIVE_REASONS else UNKNOWN])


def drive_reported(reason: str, failures_in_row: int) -> bool:
    """Whether this failure is reported: at once for a reason the owner has to act on, otherwise from the 2nd failure in
    a row (a lone hiccup of the connection is not worth a message). The once-a-day key cuts the repeats."""
    return reason in REPORTED_AT_ONCE or failures_in_row >= 2


def retry_words(reason: str) -> str:
    """« Попробую снова через час.» after a Google Drive failure; nothing after `sign_in`: nothing is retried until the
    owner connects again (spec 4.6)."""
    return "" if reason == SIGN_IN else f" {RETRY}"


def drive_text(reason: str, last: str | None) -> str:
    """«⚠️ Копия в Google Drive не ушла: нет связи с Google Drive. Последняя удачная — вчера в 18:32. Попробую снова
    через час.»; `last` is the last success in words, None when none went yet. For `sign_in` nothing is retried, so the
    last sentence is left out."""
    if last:
        after = say(f"Последняя удачная — {last}.", f"The last one that went: {last}.")
    else:
        after = say("Удачных копий там ещё не было.", "No backup has gone there yet.")
    why, retry = drive_reason(reason), retry_words(reason)
    return say(
        f"⚠️ Копия в Google Drive не ушла: {why}. {after}{retry}",
        f"⚠️ The backup did not go to Google Drive: {why}. {after}{retry}",
    )


def report(key: str, text: Callable[[], str]) -> DetectedEvent:
    """The event of a report, in both languages; `text` words it in the language of now."""
    [event] = both(lambda: [DetectedEvent(BACKUP_FAILED, key, text(), {})])
    return event


# (id, menu label, message text) of the samples of «Тестовое событие»
TEST_SAMPLES: list[tuple[str, Phrase, Phrase]] = [
    (
        "backup-failed-local", Phrase("Копия базы не сделана", "Backup not made"),
        sample(lambda: local_text(str(NO_SPACE), str(SAMPLE_LAST))),
    ),
    (
        "backup-failed-drive", Phrase("Копия в Google Drive не ушла", "Backup not sent to Google Drive"),
        sample(lambda: drive_text(CONNECTION, str(SAMPLE_LAST))),
    ),
]
