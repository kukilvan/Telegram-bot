"""The words of the top card of Settings about the app itself, and the sentence of the Telegram warning.

The second line of the card says the moment, how many titles are in the list and when the sources were last checked, the
third whether the bot is connected (spec 9.2c · 8, 2.1); the sentence of the warning stands on every page (`frame`)."""

from datetime import datetime

from app.tracker.cards import titles_word
from app.tracker.moment_words import format_past_moment

NO_DATA = "нет данных из базы"
BOT_UP, BOT_DOWN = "Бот подключён к Telegram", "Бот не подключён к Telegram"
TELEGRAM_DOWN = f"{BOT_DOWN} — сообщения не приходят. Проверьте интернет и токен в файле .env; подробности — в журнале"


def status_text(title_count: int, last_check_at: datetime | None, now: datetime) -> str:
    """«в списке 48 тайтлов · источники проверены в 12:38», after «Сейчас <moment> · ». `last_check_at` is aware and on the
    owner's clock (`Tracker.overview`); `now` is any aware moment."""
    if title_count == 0:
        return "в списке пока нет тайтлов"
    count = f"в списке {title_count} {titles_word(title_count)}"
    if last_check_at is None:
        return f"{count} · источники ещё не проверялись"
    return f"{count} · источники проверены {format_past_moment(last_check_at, now.astimezone(last_check_at.tzinfo))}"
