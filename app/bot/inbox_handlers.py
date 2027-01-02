"""Bot side of «Входящие»: taking in every other message of the owner, the pause after it, «Что это?», the list of
variants and its buttons.

A message that no other handler took (not a command, not a menu button) is written as an inbox item at once
(`Tracker.take_in`), before anything is answered. Two seconds after the last message of an item (a message that joins
it — an album, a forward after its comment — starts the pause again) the core is asked what comes: the offers of its
links of sources, «Что это?», or that a message without text went to «Входящие». The pause lives in memory; the core
marks its answer (`answered_at`), so when polling starts the bot gives the items a restart cut off from it their answer
in the owner's chat (`OWNER_CHAT_ID`), once (KI-57).

The picture of a message (`inbox_message.picture_of`) is loaded by a task of its own after the message is written, and
no answer waits for it; a load that fails is one line in the log, and the item has no picture (spec 9.2c · 6, 8.1).

A kind press runs the analysis of the core with «печатает…» in the chat; its answer is the album of posters and the
list of variants (`inbox_list`, spec 6 of 9.2b), or the sentence that the item went to «Входящие». A variant press adds
its title as the web does and shows its card; the list stays, its buttons change («✅», the last one «Готово»), more
can be added. «Готово» closes the item, «Ничего из этого» moves it to «Входящие»; both take the list's buttons away.
Presses follow rule 8: a dead button, a variant added already or in the list are popups (the item is read first: a
read of SQLite), a live one is answered at once («Ищу…», «Добавляю…»), the rest comes as messages. The buttons of the
cards «Это оно?» of before 9.2b.04 are dead. The handlers live on the owner router of `tracker_handlers`, which shows
the cards of the titles.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Collection, Coroutine
from dataclasses import dataclass
from typing import Any

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.bot.card_message import Chat
from app.bot.inbox_list import END, PREFIX, VARIANT, list_markup, show_list, typing
from app.bot.inbox_message import PictureFile, incoming, picture_of
from app.language import Phrase, say
from app.tracker.cards import plural, titles_word
from app.tracker.core import InboxEnding, InboxOutcome, InboxReply, Tracker, UnknownInboxItem
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind

PAUSE_SECONDS = 2.0  # after the last message of an item, before the bot answers (spec 1.3 of stage 6.4)
PICTURE_SECONDS = 30  # a picture that takes longer to load is given up
# inb:<item>:k:<kind> the kind chosen; inb:<item>:x «Не сохранять»; inb:<item>:v:<n>, inb:<item>:e — `inbox_list`
_KIND, _FORGET = "k", "x"
QUESTION = Phrase("Что это?", "What is it?")
FORGET_BUTTON = Phrase("🗑 Не сохранять", "🗑 Do not save")
NO_TEXT = Phrase("В сообщении нет текста — сохранил во «Входящие».", "The message has no text — I saved it to the “Inbox”.")
PREVIOUS_MOVED = Phrase("Предыдущий пост без ответа ушёл во «Входящие».", "The previous post without an answer went to the “Inbox”.")
SEARCHING = Phrase("Ищу…", "Searching…")
ADDING = Phrase("Добавляю…", "Adding…")
NOT_SAVING = Phrase("Не сохраняю.", "Not saving.")
ALREADY_DONE = Phrase("Эта запись уже разобрана.", "This entry is already sorted out.")
DEAD_BUTTON = Phrase("Эта кнопка больше не работает.", "This button does not work anymore.")
ADDED = Phrase("✅ Добавлено в список", "✅ Added to the list")
IN_LIST = Phrase("Уже в списке", "Already in the list")
ALREADY_ADDED = Phrase("Уже добавлено", "Already added")
GONE_FROM_SOURCE = Phrase("Не нашёл этот тайтл в {source} — выберите другой.", "I did not find this title in {source} — pick another.")
DONE = Phrase("Готово: {added} {count} {titles}.", "Done: {count} {titles} added.")  # the English has no `{added}`
NOT_CHOSEN = Phrase(
    "Сохранил во «Входящие» — там видны те же варианты и «Найти».",
    "I saved it to the “Inbox” — the same variants and “Find” are there.",
)
NOT_FOUND = Phrase(
    "Не нашёл — сохранил во «Входящие». Разберите в веб-приложении.",
    "I found nothing — saved it to the “Inbox”. Sort it out in the web app.",
)
SOURCE_FAILED = Phrase("Не удалось связаться с {source} — сохранил во «Входящие».", "Could not reach {source} — saved it to the “Inbox”.")
NOT_CONNECTED = Phrase(
    "Игры не подключены: нет ключей IGDB в .env — сохранил во «Входящие».",
    "Games are not connected: there are no IGDB keys in .env — saved it to the “Inbox”.",
)
ADD_FAILED = Phrase(
    "Не удалось получить данные из {source}. Нажмите кнопку ещё раз чуть позже.",
    "Could not get the data from {source}. Press the button again a little later.",
)
ADD_NOT_CONNECTED = Phrase("Игры не подключены: нет ключей IGDB в .env.", "Games are not connected: there are no IGDB keys in .env.")
_NOT_TAKEN = Phrase("Не удалось сохранить сообщение — пришлите его ещё раз.", "Could not save the message — send it again.")
_ANSWER_FAILED = Phrase("Не удалось обработать ответ. Попробуйте ещё раз.", "Could not process the answer. Try again.")


@dataclass(frozen=True)
class TitleCards:
    """How the tracker handlers show a title of the list: its card after a heading, and the question about the watched
    seasons of a series or an anime (False: nothing to ask)."""

    show: Callable[[Chat, int, str], Awaitable[None]]
    ask_seasons: Callable[[Chat, int], Awaitable[bool]]


@dataclass(frozen=True)
class OwnerChat:
    """The owner's chat as the place of an answer that answers no message (the start of the bot, KI-57)."""

    bot: Bot
    chat_id: int

    async def answer(self, text: str, **kwargs: Any) -> Any:
        return await self.bot.send_message(self.chat_id, text, **kwargs)

    async def answer_media_group(self, media: list[Any], **kwargs: Any) -> Any:
        return await self.bot.send_media_group(self.chat_id, media, **kwargs)

    async def answer_photo(self, photo: str, **kwargs: Any) -> Any:
        return await self.bot.send_photo(self.chat_id, photo, **kwargs)


@dataclass(frozen=True)
class Press:
    """A button of an inbox item as the bot reads it."""

    item_id: int
    action: str  # `_KIND`, `_FORGET`, `inbox_list.VARIANT`, `inbox_list.END`
    kind: TitleKind | None = None
    number: int | None = None  # of the variant


def question_markup(item_id: int) -> InlineKeyboardMarkup:
    """The kinds two in a row («Фильм» «Сериал» / «Аниме» «Игра»), then «🗑 Не сохранять»."""
    buttons = [
        InlineKeyboardButton(text=str(KINDS[kind].label), callback_data=f"{PREFIX}{item_id}:{_KIND}:{kind.value}")
        for kind in TitleKind
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text=str(FORGET_BUTTON), callback_data=f"{PREFIX}{item_id}:{_FORGET}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _number(raw: str) -> int | None:
    return int(raw) if raw.isascii() and raw.isdigit() else None


def read_press(data: str) -> Press | None:
    """The button pressed; None for data the bot cannot read (the «Да» / «Нет» of the old cards among it)."""
    raw_id, _, rest = data.removeprefix(PREFIX).partition(":")
    item_id = _number(raw_id)
    if item_id is None:
        return None
    if rest in (_FORGET, END):
        return Press(item_id, rest)
    action, _, value = rest.partition(":")
    if action == _KIND:
        try:
            return Press(item_id, _KIND, kind=TitleKind(value))
        except ValueError:
            return None
    number = _number(value)
    if action == VARIANT and number is not None:
        return Press(item_id, VARIANT, number=number)
    return None


@dataclass
class _Pause:
    task: asyncio.Task
    moved: bool  # waiting items went to «Входящие» when the item came: its first message says so
    answering: bool = False  # the pause is over and the bot is answering: a joined message no longer cancels it


def register_inbox_handlers(
    router: Router, tracker: Tracker, not_taken_in: Collection[str], titles: TitleCards, poster_site: str | None = None,
    owner_chat: int | None = None,
) -> None:
    """Put the taking-in handler and the `inb:` presses on the owner router, and the answers of the start (to
    `owner_chat`; None — none). Call it after every other message handler: the taking in takes whatever is left, except
    commands and the texts of `not_taken_in` (menu buttons)."""
    pauses: dict[int, _Pause] = {}  # item id -> its latest pause, until it has answered
    running: set[asyncio.Task] = set()  # every task of a pause or a picture until it ends: none is collected half-way
    started: set[int] = set()  # the items the starts of this process took: polling that starts again asks none twice

    def is_taken_in(message: Message) -> bool:
        text = message.text
        return text is None or not (text.startswith("/") or text in not_taken_in)

    def in_background(work: Coroutine[Any, Any, None]) -> asyncio.Task:
        task = asyncio.create_task(work)
        running.add(task)
        task.add_done_callback(running.discard)
        return task

    async def take_in(message: Message, bot: Bot) -> None:
        try:
            result = await tracker.take_in(incoming(message))
        except Exception as exc:  # the database: tell the owner, keep the bot alive
            logging.warning("taking in a message failed: %r", exc)
            await message.answer(str(_NOT_TAKEN))
            return
        if (file := picture_of(message)) is not None:
            in_background(keep_picture(bot, result.item_id, file))
        if result.joined:
            previous = pauses.get(result.item_id)
            if previous is None or previous.answering:
                # its write ended after the pause of the item was over (review 6.4, F8): the text is in the item, and
                # the item has its one answer already
                return
            moved = previous.moved
            previous.task.cancel()
        else:
            moved = result.moved > 0
            for pause in pauses.values():  # those items went to «Входящие» without their question
                if not pause.answering:
                    pause.task.cancel()
            pauses.clear()
        pauses[result.item_id] = _Pause(in_background(after_pause(result.item_id, message, moved)), moved)

    async def keep_picture(bot: Bot, item_id: int, file: PictureFile) -> None:
        try:
            async with asyncio.timeout(PICTURE_SECONDS):
                loaded = await bot.download(file.file_id)
            await tracker.keep_inbox_picture(item_id, file.picture, loaded.read())
        except Exception as exc:  # a task of its own; the address in the error holds the token: the formatter masks it
            logging.warning("no picture for inbox item %s: %r", item_id, exc)

    async def after_pause(item_id: int, message: Message, moved: bool) -> None:
        await asyncio.sleep(PAUSE_SECONDS)
        mine = pauses.get(item_id)
        if mine is not None and mine.task is not asyncio.current_task():
            mine = None
        if mine is not None:
            mine.answering = True
        try:
            reply = await tracker.inbox_pause_over(item_id)
            await send_reply(message, item_id, reply, f"{PREVIOUS_MOVED}\n\n" if moved else "")
        except Exception as exc:  # a task of its own: nobody above it would see the error
            logging.warning("answering an inbox item failed: %r", exc)
        finally:
            if mine is not None and pauses.get(item_id) is mine:
                del pauses[item_id]

    async def ask_unanswered(bot: Bot) -> None:
        """Polling starts: the items a restart cut off from the answer to their pause get it now, in the owner's chat,
        without the line «Предыдущий…» (spec 9 of 9.1d). The answers go in a task: polling does not wait for them."""
        if owner_chat is None:
            return
        try:
            items = [item_id for item_id in await tracker.inbox_unanswered() if item_id not in started]
        except Exception as exc:  # the database: the items go to «Входящие» after their 12 hours anyway
            logging.warning("reading the unanswered inbox items failed: %r", exc)
            return
        if not items:
            return
        started.update(items)
        in_background(answer_after_start(OwnerChat(bot, owner_chat), items))

    async def answer_after_start(chat: Chat, items: list[int]) -> None:
        for item_id in items:
            try:
                await send_reply(chat, item_id, await tracker.inbox_pause_over(item_id))
            except Exception as exc:  # a task of its own: nobody above it would see the error
                logging.warning("answering an inbox item after the start failed: %r", exc)

    async def send_reply(message: Chat, item_id: int, reply: InboxReply, first: str = "") -> None:
        """What the core answered about the pause or a kind, as messages to `message` (the message answered, or the
        owner's chat); `first` starts the first of them (the line «Предыдущий…»; the list's text, not the album)."""
        outcome = reply.outcome
        source = KINDS[reply.kind].source_name if reply.kind is not None else ""
        if outcome == InboxOutcome.NOTHING:
            return
        if outcome == InboxOutcome.ASK:
            await message.answer(first + str(QUESTION), reply_markup=question_markup(item_id))
        elif outcome == InboxOutcome.VARIANTS:
            await show_list(message, reply.variants, poster_site, first)
        else:
            texts = {
                InboxOutcome.NO_TEXT: str(NO_TEXT),
                InboxOutcome.NOT_FOUND: str(NOT_FOUND),
                InboxOutcome.SOURCE_FAILED: SOURCE_FAILED.format(source=source),
                InboxOutcome.NOT_CONNECTED: str(NOT_CONNECTED),
            }
            await message.answer(first + texts[outcome])

    async def edit_buttons(callback: CallbackQuery, markup: InlineKeyboardMarkup | None) -> None:
        if callback.message is None:
            return
        try:
            await callback.message.edit_reply_markup(reply_markup=markup)
        except Exception as exc:  # an old or missing message: the answer to the press matters more
            logging.debug("could not change the buttons of an inbox item: %r", exc)

    async def tell(callback: CallbackQuery, text: str) -> None:
        """After the early answer the press has no popup left: the rest goes to the chat as a message."""
        if callback.message is None:
            logging.warning("no message to tell the owner that the press %s failed", callback.data)
            return
        await callback.message.answer(text)

    async def press(callback: CallbackQuery, bot: Bot) -> None:
        pressed = read_press(callback.data)
        if pressed is None:
            await callback.answer(str(DEAD_BUTTON))
            return
        if pressed.action == _FORGET:
            forgotten = await tracker.forget_inbox_item(pressed.item_id, InboxEnding.NOT_SAVED)
            await edit_buttons(callback, None)
            await callback.answer(str(NOT_SAVING if forgotten else ALREADY_DONE))
            return
        if pressed.action == END:
            await end(callback, pressed.item_id)
            return
        item = await tracker.inbox_item(pressed.item_id)  # a read of SQLite before the answer (rule 8)
        if item is None:
            await callback.answer(str(ALREADY_DONE))
            return
        if pressed.action == _KIND:
            await analyse(callback, bot, pressed.item_id, pressed.kind)
            return
        if pressed.number >= len(item.variants):
            await callback.answer(str(DEAD_BUTTON))
            return
        variant = item.variants[pressed.number]
        if variant.added or variant.in_list:
            await callback.answer(str(ALREADY_ADDED if variant.added else IN_LIST))
            return
        await add(callback, pressed.item_id, pressed.number)

    async def analyse(callback: CallbackQuery, bot: Bot, item_id: int, kind: TitleKind) -> None:
        """The kind goes to the sources: answer before them (rule 8), «печатает…» until the core answers."""
        await callback.answer(str(SEARCHING))
        await edit_buttons(callback, None)
        chat_id = callback.message.chat.id if callback.message is not None else None
        try:
            async with typing(bot, chat_id):
                reply = await tracker.answer_kind(item_id, kind)
        except UnknownInboxItem:  # removed on the web meanwhile
            await tell(callback, str(ALREADY_DONE))
            return
        except Exception as exc:
            logging.warning("answering an inbox item failed: %r", exc)
            await tell(callback, str(_ANSWER_FAILED))
            return
        if callback.message is None:
            logging.warning("no message to answer an inbox item in: %s", reply.outcome)
            return
        await send_reply(callback.message, item_id, reply)

    async def add(callback: CallbackQuery, item_id: int, number: int) -> None:
        """A variant: «Добавляю…» at once, then the card of the title and the list's buttons changed; a failure keeps
        them."""
        await callback.answer(str(ADDING))
        try:
            reply = await tracker.add_offer(item_id, number)
        except UnknownInboxItem:  # removed on the web meanwhile
            await tell(callback, str(ALREADY_DONE))
            return
        except Exception as exc:
            logging.warning("adding a variant of an inbox item failed: %r", exc)
            await tell(callback, str(_ANSWER_FAILED))
            return
        outcome = reply.outcome
        if outcome in (InboxOutcome.ADDED, InboxOutcome.IN_LIST):
            if reply.variants is not None:  # the item is still there: its list shows the add
                await edit_buttons(callback, list_markup(reply.variants))
            if callback.message is None:
                logging.warning("no message to show an added title in: %s", reply.title_id)
                return
            await titles.show(callback.message, reply.title_id, str(ADDED if outcome == InboxOutcome.ADDED else IN_LIST))
            if outcome == InboxOutcome.ADDED:
                await titles.ask_seasons(callback.message, reply.title_id)
            return
        source = KINDS[reply.kind].source_name if reply.kind is not None else ""
        texts = {
            InboxOutcome.GONE_FROM_SOURCE: GONE_FROM_SOURCE.format(source=source),
            InboxOutcome.ADD_FAILED: ADD_FAILED.format(source=source),
            InboxOutcome.ADD_NOT_CONNECTED: str(ADD_NOT_CONNECTED),
        }
        await tell(callback, texts.get(outcome, str(DEAD_BUTTON)))

    async def end(callback: CallbackQuery, item_id: int) -> None:
        """«Готово» or «Ничего из этого»: no source asked, so the popup comes after the core (empty)."""
        try:
            reply = await tracker.end_inbox_item(item_id)
        except UnknownInboxItem:
            await callback.answer(str(ALREADY_DONE))
            return
        except Exception as exc:  # the database: answer the press, keep the buttons
            logging.warning("ending an inbox item failed: %r", exc)
            await callback.answer()
            await tell(callback, str(_ANSWER_FAILED))
            return
        await callback.answer()
        await edit_buttons(callback, None)
        if reply.outcome == InboxOutcome.DONE:
            count = reply.count
            added = say(plural(count, "добавлен", "добавлено", "добавлено"), "added")
            await tell(callback, DONE.format(added=added, count=count, titles=titles_word(count)))
        else:
            await tell(callback, str(NOT_CHOSEN))

    router.startup.register(ask_unanswered)
    router.message.register(take_in, is_taken_in)
    router.callback_query.register(press, F.data.startswith(PREFIX))
