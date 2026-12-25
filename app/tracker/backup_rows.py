"""What the owner reads about the copies (pure): the lines of the Settings block and the notice after «Сделать копию сейчас».

Texts only, no files and no database: the core hands over the times of the copies and the owner's clock. The Google
Drive part of the block is `drive_rows`'s; the notice after the press covers the copy sent there too (spec 2.2).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from app.language import Phrase, say
from app.tracker.backup_events import drive_reason, retry_words
from app.tracker.drive_rows import DrivePart
from app.tracker.moment_words import moment_in_words

COPIES_HINT = Phrase(
    "Копия делается сама раз в сутки и перед каждым обновлением базы. Как вернуть базу к копии — docs/backups.md.",
    "A backup is made by itself once a day and before every database update. "
    "How to restore the database from a backup: docs/backups.md.",
)
NO_COPIES = Phrase(
    "Копий базы пока нет: первая сделается в течение часа.",
    "There are no database backups yet: the first one will be made within an hour.",
)
UNREADABLE = Phrase(
    "Копии базы не прочитать — подробности в журнале.", "The database backups cannot be read — details are in the log."
)
NO_COPIES_SHORT = Phrase("Копий пока нет", "No backups yet")
UNREADABLE_SHORT = Phrase("Копии базы не прочитать", "Database backups cannot be read")


@dataclass(frozen=True)
class BackupBlock:
    """The block «Копии и выгрузка» of Settings, as the page prints it."""

    copies_line: str  # the copies of the database
    copies_hint: str
    short: str = ""  # the line under the name of the folded section
    trouble: bool = False  # `short` tells of trouble: the page draws it red
    drive: DrivePart | None = None  # the Google Drive copy (`drive_rows`); None — its part could not be built


class PressOutcome(Enum):
    """How «Сделать копию сейчас» ended."""

    MADE = "made"  # the copy is made; Google Drive is off or not connected
    SENT = "sent"  # the copy is made and sent to Google Drive
    NOT_SENT = "not_sent"  # the copy is made, sending it failed (`reason` — the reason key of `backup_events`)
    SENDING = "sending"  # the copy is made, sending it takes over a minute and goes on in the background
    FAILED = "failed"  # the copy is not made
    BUSY = "busy"  # another copy is being made, or one was made in this very second


def copies_block(moments: Sequence[datetime], now: datetime) -> BackupBlock:
    """The block for the copies found, newest first (`moments`, naive, on the owner's wall clock: the zone of Settings)
    and the owner's wall clock `now`."""
    if not moments:
        return BackupBlock(str(NO_COPIES), str(COPIES_HINT), str(NO_COPIES_SHORT))
    last = moment_in_words(moments[0], now)
    line = say(f"Копии базы: {len(moments)}, последняя — {last}.", f"Database backups: {len(moments)}, the latest: {last}.")
    return BackupBlock(line, str(COPIES_HINT), say(f"Последняя — {last}", f"Latest: {last}"))


def unreadable_block() -> BackupBlock:
    """The folder of the copies cannot be read, or the block could not be built."""
    return BackupBlock(str(UNREADABLE), str(COPIES_HINT), str(UNREADABLE_SHORT), trouble=True)


def with_drive(block: BackupBlock, drive: DrivePart) -> BackupBlock:
    """The block with its Google Drive part. A trouble of the copy there takes the line under the name, unless the copies
    of the database themselves cannot be read."""
    if drive.trouble and not block.trouble:
        return replace(block, drive=drive, short=drive.trouble, trouble=True)
    return replace(block, drive=drive)


def press_notice(outcome: PressOutcome, *, when: str = "", reason: str = "") -> str:
    """The notice on the page after the press: `when` (the copy in words) for a copy made, `reason` for a copy not made
    (its text) or not sent (its key). This is the one place that decides it."""
    if outcome is PressOutcome.MADE:
        return say(f"Копия сделана: {when}.", f"Backup made: {when}.")
    if outcome is PressOutcome.SENT:
        return say("Копия сделана и отправлена в Google Drive.", "Backup made and sent to Google Drive.")
    if outcome is PressOutcome.NOT_SENT:
        why = f"{drive_reason(reason)}.{retry_words(reason)}"
        return say(f"Копия сделана, но в Google Drive не ушла: {why}", f"Backup made, but it did not reach Google Drive: {why}")
    if outcome is PressOutcome.SENDING:
        return say(
            "Копия сделана; в Google Drive она ещё отправляется — итог появится здесь.",
            "Backup made; it is still being sent to Google Drive — the result will appear here.",
        )
    if outcome is PressOutcome.FAILED:
        return say(f"Копия не сделана: {reason}.", f"Backup not made: {reason}.")
    return say("Копия уже делается — подождите несколько секунд.", "A backup is already being made — wait a few seconds.")
