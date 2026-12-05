"""The status text of Settings and the sentence of the Telegram warning.

The status text says how many titles are in the list and when the sources were last checked («Сейчас», spec 5 of
9.2c · 1); the sentence says that the bot is not connected to Telegram (the warning on every page: `frame`)."""

from datetime import datetime

from app.tracker.cards import titles_word
from app.tracker.moment_words import format_past_moment

NO_DATA = "нет данных из базы"
TELEGRAM_DOWN = "Бот не подключён к Telegram — сообщения не приходят. Проверьте интернет и токен в файле .env; подробности — в журнале"


def status_text(title_count: int, last_check_at: datetime | None, now: datetime) -> str:
    """«В списке 12 тайтлов · последняя проверка источников в 14:05». `last_check_at` is aware and on the owner's
    clock (`Tracker.overview`); `now` is any aware moment."""
    if title_count == 0:
        return "В списке пока нет тайтлов"
    count = f"В списке {title_count} {titles_word(title_count)}"
    if last_check_at is None:
        return f"{count} · источники ещё не проверялись"
    when = format_past_moment(last_check_at, now.astimezone(last_check_at.tzinfo))
    return f"{count} · последняя проверка источников {when}"
