"""What the bot does after a change of the language (spec 5 of stage 8.1): the «/» menu anew and one silent message.

Telegram changes the keyboard under the chat only with a message, so the owner gets one, at once and without a sound,
whatever the hour: it answers a press. It runs beside the answer of the page. Telegram silent: a line in the log, nothing
is queued — the old keyboard still works (both texts of its buttons are known), the next `/start` brings the new one and
the «/» menu is set at every start. A change by `.env` or by a restored base does not come here.

Several changes in a row are told one at a time, and one that a newer change has overtaken is not told: requests sent side
by side reach Telegram in any order, and the menu could stay in the language that was left.
"""

import asyncio
import logging

from aiogram import Bot

from app.bot.app_links import AppLinks
from app.bot.tracker_handlers import bot_commands, main_keyboard
from app.language import Language, current, say


class LanguageNotice:
    """`bot` None (a malformed token) or no `chat_id`: nothing is told, the log says so."""

    def __init__(self, bot: Bot | None, chat_id: int | None, links: AppLinks | None = None) -> None:
        self._bot = bot
        self._chat_id = chat_id
        self._links = links
        self._one_at_a_time = asyncio.Lock()
        self._telling: set[asyncio.Task[None]] = set()  # a task nobody holds can be collected before it ends

    def changed(self) -> None:
        """The language has just become another: tell it in the background. Called inside the event loop."""
        if self._bot is None or self._chat_id is None:
            logging.warning("language: no bot or no chat of the owner, the new menu is not sent")
            return
        task = asyncio.create_task(self._tell(self._bot, self._chat_id, current()))
        self._telling.add(task)
        task.add_done_callback(self._telling.discard)

    async def _tell(self, bot: Bot, chat_id: int, chosen: Language) -> None:
        async with self._one_at_a_time:
            if current() is chosen:  # else a newer change waits its turn and tells of itself
                await self._send(bot, chat_id)

    async def _send(self, bot: Bot, chat_id: int) -> None:
        try:
            await bot.set_my_commands(bot_commands())
        except Exception as exc:
            logging.warning("language: Telegram did not take the «/» menu: %r", exc)
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=say(
                    "Теперь я пишу по-русски. Меню под чатом тоже сменилось.",
                    "I write in English now. The menu under the chat has changed too.",
                ),
                reply_markup=main_keyboard(self._links),
                disable_notification=True,
            )
        except Exception as exc:
            logging.warning("language: the message about the new language was not sent: %r", exc)
