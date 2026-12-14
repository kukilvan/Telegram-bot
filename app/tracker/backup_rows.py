"""What the owner reads about the copies (pure): the lines of the Settings block and the notice after «Сделать копию сейчас».

Texts only, no files and no database: the core hands over the times of the copies and the owner's clock. The Google
Drive part of the block is `drive_rows`'s; the notice after the press covers the copy sent there too (spec 2.2).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from app.tracker.backup_events import drive_reason, retry_words
from app.tracker.drive_rows import DrivePart
from app.tracker.moment_words import moment_in_words

COPIES_HINT = (
    "Копия делается сама раз в сутки и перед каждым обновлением базы. Как вернуть базу к копии — docs/backups.md."
)
NO_COPIES = "Копий базы пока нет: первая сделается в течение часа."
UNREADABLE = "Копии базы не прочитать — подробности в журнале."
NO_COPIES_SHORT = "Копий пока нет"
UNREADABLE_SHORT = "Копии базы не прочитать"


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
        return BackupBlock(NO_COPIES, COPIES_HINT, NO_COPIES_SHORT)
    last = moment_in_words(moments[0], now)
    return BackupBlock(f"Копии базы: {len(moments)}, последняя — {last}.", COPIES_HINT, f"Последняя — {last}")


def unreadable_block() -> BackupBlock:
    """The folder of the copies cannot be read, or the block could not be built."""
    return BackupBlock(UNREADABLE, COPIES_HINT, UNREADABLE_SHORT, trouble=True)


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
        return f"Копия сделана: {when}."
    if outcome is PressOutcome.SENT:
        return "Копия сделана и отправлена в Google Drive."
    if outcome is PressOutcome.NOT_SENT:
        return f"Копия сделана, но в Google Drive не ушла: {drive_reason(reason)}.{retry_words(reason)}"
    if outcome is PressOutcome.SENDING:
        return "Копия сделана; в Google Drive она ещё отправляется — итог появится здесь."
    if outcome is PressOutcome.FAILED:
        return f"Копия не сделана: {reason}."
    return "Копия уже делается — подождите несколько секунд."
