"""What the owner reads about the Google Drive copy (pure): its line in Settings, the buttons under it and the notices of the sign-in and the sign-out.

Texts only, no files and no network: the core (`google_drive`) hands over whether the copy is set up, connected, the
state of its sending and whether the page is opened on this PC. Rules: sections 4.2 and 4.7 of the spec of stage 7.1;
the reasons of a copy that did not go are `backup_events`'s.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from app.language import Phrase, say
from app.tracker.backup_events import SIGN_IN, drive_reason
from app.tracker.cards import plural
from app.tracker.drive_state import KEPT_IN_DRIVE, DriveState


class DriveSetup(Enum):
    """What `.env` gives the Google Drive copy; decided in one place, `google_drive.DriveSettings.setup`."""

    OFF = "off"  # no client id or no secret
    NO_PASSWORD = "no_password"  # the client is there, BACKUP_PASSWORD is missing or too short
    ON = "on"  # all three: the copy is on and needs only the connection


class DriveButton(Enum):
    CONNECT = "connect"  # «Подключить Google Drive»
    DISCONNECT = "disconnect"  # «Отключить Google Drive»


@dataclass(frozen=True)
class DrivePart:
    """The Google Drive part of the block «Копии и выгрузка», as the page prints it."""

    line: str
    hint: str = ""  # the small text under the line; "" — none
    buttons: tuple[DriveButton, ...] = ()
    elsewhere: str = ""  # instead of «Подключить Google Drive» when the page is not opened on this PC
    trouble: str = ""  # what is wrong in a few words, for the folded section; "" — nothing


NOT_SENT_SHORT = Phrase("Копия в Google Drive не ушла", "Google Drive backup failed")
NO_PASSWORD_SHORT = Phrase("Копия в Google Drive не включится", "Google Drive backup will not turn on")

OFF_LINE = Phrase(
    "Копия в Google Drive выключена. Как включить — docs/backups.md в папке трекера.",
    "The Google Drive backup is off. How to turn it on: docs/backups.md in the tracker folder.",
)
NO_PASSWORD_LINE = Phrase(
    "Копия в Google Drive не включится: в .env нет пароля BACKUP_PASSWORD или он короче 12 знаков.",
    "The Google Drive backup will not turn on: there is no BACKUP_PASSWORD in .env or it is shorter than 12 characters.",
)
NOT_CONNECTED_LINE = Phrase("Google Drive не подключён.", "Google Drive is not connected.")
CONNECTED_LINE = Phrase(
    "Google Drive подключён; первая копия уйдёт в течение часа.",
    "Google Drive is connected; the first backup will go within an hour.",
)
PASSWORD_HINT = Phrase(
    "Копии зашифрованы паролем BACKUP_PASSWORD из .env. Храните его и вне этого ПК: без него копии из Google Drive не "
    "открыть. Новый пароль действует только для новых копий.",
    "The backups are encrypted with BACKUP_PASSWORD from .env. Keep it outside this PC too: without it the backups from "
    "Google Drive cannot be opened. A new password works for new backups only.",
)

CONNECTED = Phrase(
    "Google Drive подключён. Первая копия отправляется — итог появится здесь через минуту.",
    "Google Drive is connected. The first backup is being sent — the result will appear here in a minute.",
)
ACCESS_DENIED = Phrase(
    "Вы не дали доступ к Google Drive — копия туда не включена.",
    "You did not give access to Google Drive — the backup there is not turned on.",
)
NOT_FINISHED = Phrase(
    "Вход в Google не завершён — нажмите «Подключить Google Drive» ещё раз.",
    "The Google sign-in was not finished — press “Connect Google Drive” again.",
)
NOT_CONFIRMED = Phrase(
    "Google не подтвердил вход. Попробуйте ещё раз; если повторится — подробности в журнале.",
    "Google did not confirm the sign-in. Try again; if it happens again, the details are in the log.",
)
DISCONNECTED = Phrase(
    "Google Drive отключён. Копии, которые уже там, остались в папке «Трекер — копии».",
    "Google Drive is disconnected. The backups already there stay in the folder “Трекер — копии”.",
)


def only_here(port: int) -> str:
    """The sentence for a page opened not on this PC (the phone in the home network): the sign-in returns to this PC."""
    return say(
        f"Подключить Google Drive можно только на этом ПК: откройте http://localhost:{port}/settings.",
        f"Google Drive can be connected only on this PC: open http://localhost:{port}/settings.",
    )


def google_refused(error: str) -> str:
    """Google sent the owner back with an error other than «access denied»; `error` is its code, already cleaned."""
    return say(f"Google не подтвердил вход ({error}). Попробуйте ещё раз.", f"Google did not confirm the sign-in ({error}). Try again.")


def copies_word(count: int) -> str:
    """«копия» in the form that follows the number: 1 копия, 2 копии, 5 копий."""
    return say(plural(count, "копия", "копии", "копий"), "backup" if count == 1 else "backups")


def sent_line(state: DriveState, words: Callable[[datetime], str]) -> str | None:
    """The line of a connection that has tried to send («Works» or «Failed last time»); None — nothing tried yet.
    `words` gives a stored moment (naive UTC) in words on the owner's clock."""
    if state.failed and state.last_attempt_at is not None:
        if state.last_success_at:
            when = words(state.last_success_at)
            last = say(f"Последняя удачная — {when}.", f"The last good one: {when}.")
        else:
            last = say("Удачных ещё не было.", "There has been no good one yet.")
        failed = f"{words(state.last_attempt_at)} — {drive_reason(state.error)}"
        return say(f"Копия в Google Drive не ушла: {failed}. {last}", f"Google Drive backup failed: {failed}. {last}")
    if state.last_success_at is not None:
        kept, when = state.kept, words(state.last_success_at)
        return say(
            f"Копия в Google Drive: {when}, там {kept} {copies_word(kept)} из {KEPT_IN_DRIVE} хранимых.",
            f"Google Drive backup: {when}, {kept} {copies_word(kept)} there, up to {KEPT_IN_DRIVE} are kept.",
        )
    return None


def drive_part(
    setup: DriveSetup, connected: bool, here: bool, port: int,
    state: DriveState | None = None, words: Callable[[datetime], str] = str,
) -> DrivePart:
    """The part for the copy set up so (`setup`), `connected` (a token file that reads), the page opened on this PC
    (`here`) or not, the port of the web on the PC (`port`, for the sentence of another host), and the `state` of the
    sending (None — no attempts yet) with `words` for its moments."""
    if setup is DriveSetup.OFF:
        return DrivePart(str(OFF_LINE))
    if setup is DriveSetup.NO_PASSWORD:
        return DrivePart(str(NO_PASSWORD_LINE), trouble=str(NO_PASSWORD_SHORT))
    if not connected:
        if here:
            return DrivePart(str(NOT_CONNECTED_LINE), buttons=(DriveButton.CONNECT,))
        return DrivePart(str(NOT_CONNECTED_LINE), elsewhere=only_here(port))
    line = sent_line(state, words) if state is not None else None
    if line is None:
        return DrivePart(str(CONNECTED_LINE), str(PASSWORD_HINT), (DriveButton.DISCONNECT,))
    trouble = str(NOT_SENT_SHORT) if state is not None and state.failed else ""
    if state is not None and state.error == SIGN_IN:  # Google refused the sign-in: connecting again is the way out
        if here:
            return DrivePart(line, str(PASSWORD_HINT), (DriveButton.CONNECT, DriveButton.DISCONNECT), trouble=trouble)
        return DrivePart(line, str(PASSWORD_HINT), (DriveButton.DISCONNECT,), only_here(port), trouble)
    return DrivePart(line, str(PASSWORD_HINT), (DriveButton.DISCONNECT,), trouble=trouble)
