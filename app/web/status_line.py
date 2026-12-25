"""The words of the top card of Settings about the app itself, and the sentence of the Telegram warning.

The second line of the card says the moment, how many titles are in the list and when the sources were last checked, the
third whether the bot is connected (spec 9.2c · 8, 2.1); the sentence of the warning stands on every page (`frame`)."""

from datetime import datetime

from app.language import Phrase, counted, say
from app.tracker.cards import titles_word
from app.tracker.moment_words import format_past_moment

NO_DATA = Phrase("нет данных из базы", "no data from the database")
BOT_UP = Phrase("Бот подключён к Telegram", "The bot is connected to Telegram")
BOT_DOWN = Phrase("Бот не подключён к Telegram", "The bot is not connected to Telegram")
TELEGRAM_DOWN = Phrase(
    "Бот не подключён к Telegram — сообщения не приходят. Проверьте интернет и токен в файле .env; подробности — в журнале",
    "The bot is not connected to Telegram — messages do not arrive. Check the internet and the token in the .env file; "
    "details are in the log",
)


def status_text(title_count: int, last_check_at: datetime | None, now: datetime) -> str:
    """«в списке 48 тайтлов · источники проверены в 12:38», after «Сейчас <moment> · ». `last_check_at` is aware and on the
    owner's clock (`Tracker.overview`); `now` is any aware moment."""
    if title_count == 0:
        return say("в списке пока нет тайтлов", "no titles in the list yet")
    count = say(f"в списке {title_count} {titles_word(title_count)}", f"{counted(title_count, 'title', 'titles')} in the list")
    if last_check_at is None:
        return say(f"{count} · источники ещё не проверялись", f"{count} · sources not checked yet")
    checked = format_past_moment(last_check_at, now.astimezone(last_check_at.tzinfo))
    return say(f"{count} · источники проверены {checked}", f"{count} · sources checked {checked}")
