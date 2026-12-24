"""What the owner reads of the Steam wishlist in Settings (pure): the lines of the block and the words under the name of the section «Игры».

The table of spec 6.2 of stage 6.6 in one place; no database, no network. The core hands over what is stored, whether a
check runs and the owner's clock."""

from dataclasses import dataclass
from datetime import datetime

from app.tracker.cards import plural
from app.tracker.moment_words import moment_in_words
from app.tracker.wishlist_models import WishlistProblem

NO_PROFILE = (
    "Вставьте ссылку на свой профиль, и трекер будет проверять ваш вишлист Steam. Вишлист должен быть открыт: "
    "Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»"
)
EVERY = "Проверяю каждые 6 часов"
READING = "Читаю вишлист Steam…"
CHECKING = "Проверяю вишлист Steam…"
HIDDEN = (
    "Steam не показывает вишлист. Откройте его: Steam → «Настройки приватности» → «Сведения об играх» → «Открытые»"
)
HIDDEN_SHORT = "Steam не показывает вишлист"
FAILED = "Steam не ответил, попробую ещё раз через полчаса"
EMPTY_SHORT = "вишлист пуст"


@dataclass(frozen=True)
class WishlistBlock:
    """The profile and its wishlist as Settings print them."""

    link: str = ""  # the address of the profile, for the field; empty: no profile
    line: str = ""  # empty without a profile
    hint: str = NO_PROFILE
    running: bool = False  # a check runs or is about to: the button waits, the page asks again
    trouble: bool = False  # `line` and `short` are red, and `short` stands alone under the name of the section
    short: str = ""  # under the name of the section, after what is chosen there; empty: nothing

    @property
    def followed(self) -> bool:
        return bool(self.link)


def profile_link(profile: str) -> str:
    return f"https://steamcommunity.com/profiles/{profile}/"


def wishlist_block(
    profile: str, count: int | None, read_at: datetime | None, problem: WishlistProblem | None, *, running: bool, now: datetime,
) -> WishlistBlock:
    """The block of a profile that is followed: `count` and `read_at` are the last reading that worked, `read_at` and
    `now` on the owner's wall clock. A profile never read and without a problem has its first check about to begin (the
    job starts it within a minute after a restart): it reads as running."""
    link, short = profile_link(profile), _short(count)
    if running or (read_at is None and problem is None):
        return WishlistBlock(link, READING if read_at is None else CHECKING, EVERY, running=True, short=short)
    if problem is WishlistProblem.HIDDEN:
        return WishlistBlock(link, HIDDEN, EVERY, trouble=True, short=HIDDEN_SHORT)
    if problem is WishlistProblem.STEAM or read_at is None:
        return WishlistBlock(link, FAILED, EVERY, short=short)
    when = moment_in_words(read_at, now)
    if not count:
        return WishlistBlock(link, f"Вишлист Steam пуст, проверен {when}", EVERY, short=short)
    games = f"{count} {plural(count, 'игра', 'игры', 'игр')}"
    return WishlistBlock(link, f"Вишлист Steam: {games}, проверен {when}", EVERY, short=short)


def _short(count: int | None) -> str:
    if count is None:
        return ""
    return f"вишлист: {count}" if count else EMPTY_SHORT
