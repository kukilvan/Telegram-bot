"""Bot side of the tracker core: the menu, `/start`, «Сводка сейчас», the buttons under messages and cards, and the Telegram sender.

Two modes by the app address (`APP_URL`, `AppLinks`). Chat mode (no address): the menu is «Мои тайтлы», «Сводка сейчас»,
«Тестовое событие», and «Карточка» sends the card to the chat. Link mode: «Карточка» is a link button to the app, a card in
the chat has the one button «Открыть в приложении», the menu is «Сводка сейчас» alone, an old text «Мои тайтлы» is answered
with a link and an old «Тестовое событие» with a sentence that it is gone. The list and the test event live in `list_handlers` and `test_event_handlers`. The buttons under
messages and cards are «Посмотрел», «Следить», «Карточка», «Удалить», «Убрать» of a game added from the Steam wishlist
(without a question; its row goes) and the link «🛒 Открыть в Steam» (a button with an address opens the page itself, the
bot never hears of it).

Handlers talk to the core only through the `Tracker` facade. They live on one router with the owner filter on it;
a handler never checks the owner itself. A title is added by sending the bot a post or a name: every message no
handler here takes goes to «Входящие» (`inbox_handlers`, registered last). «➕ Добавить» is gone; its text from an old
keyboard on the phone gets a sentence about that and the new keyboard, its old buttons are dead.
"""

import html
import logging
from collections.abc import Sequence

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LinkPreviewOptions,
    Message,
    ReplyKeyboardMarkup,
)

from app.bot.app_links import AppLinks
from app.bot.card_message import send_card_message
from app.bot.inbox_handlers import TitleCards, register_inbox_handlers
from app.bot.list_handlers import (
    CARD_PREFIX,
    MY_TITLES_BUTTON,
    confirm_markup,
    delete_question,
    drop_buttons,
    register_list_handlers,
)
from app.bot.test_event_handlers import (
    RULES_CHECK_BUTTON,
    RULES_CHECK_CALLBACK,
    TEST_EVENT_BUTTON,
    register_test_event_handlers,
)
from app.language import Phrase, both_texts, say
from app.runtime import MALFORMED_TOKEN
from app.tracker.actions import CARD, DELETE, FOLLOW, SEASONS, TAKE_OUT, WATCHED, Action, card_actions
from app.tracker.cards import TitleCard, format_card
from app.tracker.core import (
    CARD_SIZE,
    NotReleased,
    NotWanted,
    TitleNotFound,
    Tracker,
    UnknownEvent,
    UnknownKind,
    UnknownSeason,
    UnknownTitle,
    WatchableSeason,
    poster_url,
)
from app.tracker.kinds import KINDS, not_out_text
from app.tracker.models import TitleKind

__all__ = [
    "ADD_BUTTON", "MALFORMED_TOKEN", "MY_TITLES_BUTTON", "RULES_CHECK_BUTTON", "RULES_CHECK_CALLBACK", "SUMMARY_BUTTON",
    "TEST_EVENT_BUTTON", "TelegramSender", "actions_markup", "bot_commands", "main_keyboard", "register_tracker_handlers",
    "seasons_markup",
]  # the buttons that live in `list_handlers` and `test_event_handlers` are told here too: callers know one module

ADD_BUTTON = Phrase("➕ Добавить", "➕ Add")  # gone from the keyboard; the old keyboard on the phone still sends it
SUMMARY_BUTTON = Phrase("📋 Сводка сейчас", "📋 Summary now")
OPEN_IN_APP_BUTTON = Phrase("📄 Открыть в приложении", "📄 Open in the app")  # the one button of a card in link mode
_OLD_ADD_PREFIXES = ("tadd:", "tpick:")  # the kind menu and the suggestions of «Добавить»: dead buttons now
_ACTION_PREFIX = "tact:"  # tact:<action name>:<number>, see app.tracker.actions
_SEASON_PREFIX = "tsid:"  # tsid:<title id>:<season record id> flips a mark, tsid:<title id>:done closes the choice
# the buttons sent before the seasons were known by their records: tsea:<title id>:<season number> (or :done). The number
# of an anime season may have changed since, so such a button only says it is out of date
_OLD_SEASON_PREFIX = "tsea:"
_STALE_SEASON_BUTTON = Phrase("Эта кнопка устарела — откройте карточку заново", "This button is out of date — open the card again")
_DONE = "done"
_DELETE_PREFIX = "tdel:"  # tdel:y:<title id> deletes after the question, tdel:n:<title id> drops it
_YES, _NO = "y", "n"

SUMMARY_COMMAND = "summary"
START_TEXT = Phrase(
    "👋 Бот работает. Чтобы добавить фильм, сериал, аниме или игру, перешлите мне пост о нём или напишите название: "
    "я найду и предложу добавить, а что не найду — сохраню во «Входящие» веб-приложения.\n\n"
    "Кнопки меню внизу: «Мои тайтлы» — ваш список, «Сводка сейчас» присылает накопленные события, «Тестовое событие» "
    "показывает, как выглядят сообщения, и проверяет правила доставки.",
    "👋 The bot is running. To add a film, a series, an anime or a game, forward me a post about it or write its name: "
    "I will find it and offer to add it, and what I do not find I will keep in the “Inbox” of the web app.\n\n"
    "The menu buttons below: “My titles” is your list, “Summary now” sends the waiting events, “Test event” shows what "
    "the messages look like and checks the delivery rules.",
)
START_TEXT_LINK = Phrase(  # link mode: the text link «🌐 Открыть приложение» follows it
    "👋 Бот работает. Чтобы добавить фильм, сериал, аниме или игру, перешлите мне пост о нём или напишите название: "
    "я найду и предложу добавить, а что не найду — сохраню во «Входящие» приложения.\n\n"
    "Кнопка «Сводка сейчас» присылает накопленные события. Список, карточки и настройки — в приложении: ",
    "👋 The bot is running. To add a film, a series, an anime or a game, forward me a post about it or write its name: "
    "I will find it and offer to add it, and what I do not find I will keep in the “Inbox” of the app.\n\n"
    "The “Summary now” button sends the waiting events. The list, the cards and the settings are in the app: ",
)
OPEN_APP_LINK = Phrase("🌐 Открыть приложение", "🌐 Open the app")
LIST_MOVED_TEXT = Phrase("Список теперь в приложении: ", "The list is in the app now: ")
OPEN_LIST_LINK = Phrase("📚 Открыть список", "📚 Open the list")
TEST_EVENT_MOVED_TEXT = Phrase(  # link mode: nothing of the app sends a sample (spec 9.2c · 8, section 6)
    "Тестового события больше нет. Проверить, что бот отвечает, можно кнопкой «Сводка сейчас».",
    "There is no test event anymore. You can check that the bot answers with the “Summary now” button.",
)
NO_ADD_BUTTON = Phrase(
    "Кнопки «Добавить» больше нет: просто перешлите мне пост или напишите название.",
    "There is no “Add” button anymore: just forward me a post or write a name.",
)
_NOT_IN_LIST = Phrase("Этого тайтла больше нет в списке.", "This title is not in the list anymore.")
_DEAD_BUTTON = Phrase("Эта кнопка больше не работает.", "This button does not work anymore.")
_NOT_WANTED = Phrase(
    "Игра уже не в «Хочу поиграть». Удалить её можно в карточке",
    "The game is not in “Want to play” anymore. You can delete it in its card",
)
_ADDING = Phrase("Добавляю…", "Adding…")
_ASK_SEASONS = Phrase(
    "Какие сезоны вы уже посмотрели? Нажмите на сезон, чтобы отметить его; "
    "повторное нажатие снимает отметку. Когда закончите, нажмите «Готово».",
    "Which seasons have you watched? Press a season to mark it; press again to take the mark off. "
    "When you are done, press “Done”.",
)


def bot_commands() -> list[BotCommand]:
    """What Telegram's «/» menu shows, in the language of now: it is set at every start."""
    return [BotCommand(command=SUMMARY_COMMAND, description=say("Сводка сейчас", "Summary now"))]


def _action_button(action: Action, links: AppLinks | None = None) -> InlineKeyboardButton:
    """A button with an address opens it (the game in Steam); in link mode «Карточка» opens the card in the app; the
    others call the bot."""
    if action.url is not None:
        return InlineKeyboardButton(text=action.label, url=action.url)
    if links is not None and action.name == CARD and isinstance(action.arg, int):
        return InlineKeyboardButton(text=action.label, url=links.card(action.arg))
    return InlineKeyboardButton(text=action.label, callback_data=f"{_ACTION_PREFIX}{action.name}:{action.arg}")


def actions_markup(actions: Sequence[Action], links: AppLinks | None = None) -> InlineKeyboardMarkup | None:
    """The buttons under a message, one per row but for those that stand beside the one before; None when there is
    nothing to press."""
    if not actions:
        return None
    rows: list[list[InlineKeyboardButton]] = []
    for action in actions:
        button = _action_button(action, links)
        if action.beside and rows:
            rows[-1].append(button)
        else:
            rows.append([button])
    return InlineKeyboardMarkup(inline_keyboard=rows)


class TelegramSender:
    """Delivers tracker messages to the owner's chat. Without a bot (a malformed token) every send fails, and the
    queue keeps the event, as with no network. With `links` (link mode) the «Карточка» buttons open the app."""

    def __init__(self, bot: Bot | None, chat_id: int, links: AppLinks | None = None) -> None:
        self._bot = bot
        self._chat_id = chat_id
        self._links = links

    async def send(self, message: str, actions: Sequence[Action] = ()) -> None:
        if self._bot is None:
            raise RuntimeError(MALFORMED_TOKEN)
        await self._bot.send_message(
            chat_id=self._chat_id, text=message, reply_markup=actions_markup(actions, self._links)
        )


def main_keyboard(links: AppLinks | None = None) -> ReplyKeyboardMarkup:
    """The menu at the bottom of the chat: one button in link mode, three in chat mode."""
    rows = [[KeyboardButton(text=str(SUMMARY_BUTTON))]]
    if links is None:
        rows = [[KeyboardButton(text=str(MY_TITLES_BUTTON))], *rows, [KeyboardButton(text=str(TEST_EVENT_BUTTON))]]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def _with_link(text: str, label: str, url: str) -> str:
    """HTML of a message that ends with a text link (a message with the menu cannot carry a button under it)."""
    return f"{html.escape(text, quote=False)}<a href=\"{html.escape(url)}\">{html.escape(label, quote=False)}</a>"


def seasons_markup(title_id: int, seasons: Sequence[WatchableSeason]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if s.watched else ''}" + say(f"Сезон {s.number}", f"Season {s.number}"),
                callback_data=f"{_SEASON_PREFIX}{title_id}:{s.id}",
            )
        ]
        for s in seasons
    ]
    rows.append([InlineKeyboardButton(text=say("Готово", "Done"), callback_data=f"{_SEASON_PREFIX}{title_id}:{_DONE}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _kind_of(raw: str) -> TitleKind | None:
    """The kind a button names; None for text that is no kind (a button of an older version of the bot)."""
    try:
        return TitleKind(raw)
    except ValueError:
        return None


def register_tracker_handlers(
    dp: Dispatcher, tracker: Tracker, allowed_user_ids: list[int], links: AppLinks | None = None,
    poster_site: str | None = None, owner_chat: int | None = None,
) -> Router:
    """Put every tracker handler on one router behind the owner filter and include it in `dp`.

    The filter is the second line of defence behind `AccessMiddleware`: an update from anyone else, or from nobody
    (no sender), matches no handler. A new handler goes on this router and never checks the owner itself. `links`
    set is link mode, `None` is chat mode (module description). `poster_site` is the site of Shikimori now (a card
    shows its posters from it, `shikimori_site`). `owner_chat` gets the answers of the inbox items asked at the start.
    """
    router = Router(name="tracker")
    owner = F.from_user.id.in_(frozenset(allowed_user_ids))
    router.message.filter(owner)
    router.callback_query.filter(owner)

    async def answer_with_link(message: Message, text: str, label: str, url: str) -> None:
        """The new menu comes with the answer (it replaces the old one on the phone), so the link is in the text."""
        await message.answer(
            _with_link(text, label, url), parse_mode="HTML", reply_markup=main_keyboard(links),
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )

    async def start(message: Message) -> None:
        if links is None:
            await message.answer(str(START_TEXT), reply_markup=main_keyboard())
        else:
            await answer_with_link(message, str(START_TEXT_LINK), str(OPEN_APP_LINK), links.home())

    async def list_moved(message: Message) -> None:
        await answer_with_link(message, str(LIST_MOVED_TEXT), str(OPEN_LIST_LINK), links.list())

    async def test_event_moved(message: Message) -> None:
        await message.answer(str(TEST_EVENT_MOVED_TEXT), reply_markup=main_keyboard(links))

    # --- «Сводка сейчас» ------------------------------------------------------------------------

    async def send_summary_now(message: Message) -> None:
        try:
            result = await tracker.summary_now()
        except Exception as exc:  # the queue is read from the database: tell the owner, keep the bot alive
            logging.warning("summary now failed: %s", repr(exc))
            await message.answer(say("Не удалось собрать сводку. Попробуйте ещё раз.", "Could not put the summary together. Try again."))
            return
        if result.events == 0:
            await message.answer(say("Накопленных событий нет — присылать нечего.", "There are no waiting events — nothing to send."))
        elif not result.delivered:
            await message.answer(say(
                "Не удалось отправить сводку. События остались в очереди и придут позже.",
                "Could not send the summary. The events stay in the queue and will come later.",
            ))

    # --- «Добавить» is gone ----------------------------------------------------------------------

    async def no_add_button(message: Message) -> None:
        await message.answer(str(NO_ADD_BUTTON), reply_markup=main_keyboard(links))

    async def refuse_old_add_button(callback: CallbackQuery) -> None:
        await callback.answer(str(_DEAD_BUTTON))

    async def tell_failure(callback: CallbackQuery, text: str) -> None:
        """After the early answer the press has no popup left: a failure goes to the chat as a message."""
        if callback.message is None:
            logging.warning("no message to tell the owner that the press %s failed", callback.data)
            return
        await callback.message.answer(text)

    async def ask_seasons_in(message: Message, title_id: int) -> bool:
        """Offer the seasons with released episodes for marking. False: a movie or nothing is out yet."""
        seasons = await tracker.watchable_seasons(title_id)
        if not seasons:
            return False
        await message.answer(str(_ASK_SEASONS), reply_markup=seasons_markup(title_id, seasons))
        return True

    async def ask_watched_seasons(callback: CallbackQuery, title_id: int) -> bool:
        return callback.message is not None and await ask_seasons_in(callback.message, title_id)

    def card_markup(card: TitleCard) -> InlineKeyboardMarkup | None:
        """Under a card in the chat: its buttons, or in link mode the one that opens the card in the app (what the
        other buttons do is done in the app)."""
        if links is None:
            return actions_markup(card_actions(card))
        return InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=str(OPEN_IN_APP_BUTTON), url=links.card(card.id))]]
        )

    async def send_card_in(message: Message, card: TitleCard, heading: str | None = None) -> None:
        text = format_card(card) if heading is None else f"{heading}\n\n{format_card(card)}"
        await send_card_message(message, text, poster_url(card.poster_path, CARD_SIZE, poster_site), card_markup(card))

    async def send_card(callback: CallbackQuery, card: TitleCard | None, heading: str | None = None) -> None:
        if card is None or callback.message is None:
            return
        await send_card_in(callback.message, card, heading)

    async def show_title(message: Message, title_id: int, heading: str) -> None:
        """The card of a title of the list after a heading; a title deleted on the web meanwhile shows nothing."""
        card = await tracker.title_card(title_id)
        if card is not None:
            await send_card_in(message, card, heading)

    async def show_card_of(callback: CallbackQuery, title_id: int) -> None:
        card = await tracker.title_card(title_id)
        if card is None:
            await callback.answer(str(_NOT_IN_LIST))
            return
        await callback.answer()
        await send_card(callback, card)

    async def show_card(callback: CallbackQuery) -> None:
        try:
            title_id = int(callback.data.removeprefix(CARD_PREFIX))
        except ValueError:
            title_id = -1
        await show_card_of(callback, title_id)

    # --- buttons under messages and cards -------------------------------------------------------

    async def drop_pressed_button(callback: CallbackQuery, whole_row: bool = False) -> None:
        """Only the pressed button is spent, or with `whole_row` its row (the two buttons of a game of the wishlist): the
        others under the message (a summary's other titles) stay."""
        markup = getattr(callback.message, "reply_markup", None)  # an old message comes without its keyboard
        if markup is None:
            return
        rows = []
        for row in markup.inline_keyboard:
            kept = [b for b in row if b.callback_data != callback.data]
            if kept and (len(kept) == len(row) or not whole_row):
                rows.append(kept)
        try:
            await callback.message.edit_reply_markup(
                reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None
            )
        except Exception as exc:  # an old or missing message: the answer to the press matters more
            logging.debug("could not remove the pressed button: %s", repr(exc))

    async def mark_watched(callback: CallbackQuery, title_id: int) -> None:
        try:
            result = await tracker.mark_watched(title_id)
        except UnknownTitle:
            await callback.answer(str(_NOT_IN_LIST))
            return
        except NotReleased as refused:  # an old message: its buttons stay, the press works after the release
            await callback.answer(not_out_text(refused.kind))
            return
        except Exception as exc:
            logging.warning("marking a title watched failed: %s", repr(exc))
            await callback.answer(say("Не удалось сохранить. Попробуйте ещё раз.", "Could not save. Try again."))
            return
        await drop_pressed_button(callback)
        if not result.changed:
            await callback.answer(say("Уже отмечено как просмотренное.", "Already marked as watched."))
            return
        await callback.answer(say("Отмечено как просмотренное", "Marked as watched"))
        card = await tracker.title_card(title_id)
        if callback.message is not None and card is not None:
            await callback.message.answer(say(
                f"✅ Просмотрено: {card.name}\nФильм в архиве. Раз в неделю я проверю, не анонсировано ли продолжение.",
                f"✅ Watched: {card.name}\nThe film is in the archive. Once a week I will check whether a sequel is announced.",
            ))

    async def take_out(callback: CallbackQuery, title_id: int) -> None:
        try:
            result = await tracker.take_out_title(title_id)
        except UnknownTitle:
            await drop_pressed_button(callback, whole_row=True)
            await callback.answer(str(_NOT_IN_LIST))
            return
        except NotWanted:
            await callback.answer(str(_NOT_WANTED))
            return
        except Exception as exc:  # the buttons stay, so the press can be repeated
            logging.warning("taking a game out failed: %s", repr(exc))
            await callback.answer(say("Не удалось убрать. Попробуйте ещё раз.", "Could not remove it. Try again."))
            return
        await drop_pressed_button(callback, whole_row=True)
        await callback.answer()
        if callback.message is not None:
            await callback.message.answer(say(
                f"Убрал «{result.name}», из вишлиста больше не добавлю",
                f"Removed “{result.name}”, I will not add it from the wishlist again",
            ))

    async def follow_title(callback: CallbackQuery, raw: str) -> None:
        """`raw` is "<kind>:<id>" on a button of the current kind (a film's sequel, an expansion or a game of the series),
        or the number of the announcement on an old one, which is a film's."""
        kind, _, external_id = raw.partition(":")
        old_event = raw.isascii() and raw.isdigit()
        if not old_event and not (_kind_of(kind) and external_id):
            await callback.answer(str(_DEAD_BUTTON))
            return
        source = KINDS[_kind_of(kind) or TitleKind.MOVIE].source_name  # an old button has no kind: its sequel is a film's
        await callback.answer(str(_ADDING))  # the source may take longer than Telegram waits for the answer
        try:
            if old_event:
                result = await tracker.follow_sequel(int(raw))
            else:
                result = await tracker.follow(kind, external_id)
        except UnknownEvent:
            await tell_failure(callback, say("Это объявление больше недоступно.", "This announcement is not available anymore."))
            return
        except UnknownKind:
            await tell_failure(callback, str(_DEAD_BUTTON))
            return
        except TitleNotFound:
            await tell_failure(callback, say(f"Не нашёл это в {source}. Попробуйте чуть позже.", f"I did not find it in {source}. Try a little later."))
            return
        except Exception as exc:
            logging.warning("following a title failed: %r, cause: %r", exc, exc.__cause__)
            await tell_failure(callback, say(
                f"Не удалось получить данные из {source}. Попробуйте чуть позже.",
                f"Could not get the data from {source}. Try a little later.",
            ))
            return
        await drop_pressed_button(callback)
        heading = say("✅ Добавлено в список", "✅ Added to the list") if result.created else say("Уже в списке", "Already in the list")
        await send_card(callback, await tracker.title_card(result.title_id), heading)

    async def open_seasons_choice(callback: CallbackQuery, title_id: int) -> None:
        if await tracker.title_card(title_id) is None:
            await callback.answer(str(_NOT_IN_LIST))
            return
        if not await ask_watched_seasons(callback, title_id):
            await callback.answer(say("Пока нет вышедших сезонов, отмечать нечего.", "No season is out yet, there is nothing to mark."))
            return
        await callback.answer()

    async def refuse_old_season_button(callback: CallbackQuery) -> None:
        await callback.answer(str(_STALE_SEASON_BUTTON))

    async def flip_season(callback: CallbackQuery) -> None:
        raw_id, _, raw_season = callback.data.removeprefix(_SEASON_PREFIX).partition(":")
        if not (raw_id.isascii() and raw_id.isdigit()):
            await callback.answer(str(_DEAD_BUTTON))
            return
        title_id = int(raw_id)
        if raw_season == _DONE:
            card = await tracker.title_card(title_id)
            if card is None:
                await callback.answer(str(_NOT_IN_LIST))
                return
            await drop_buttons(callback)
            await callback.answer(say("Готово", "Done"))
            await send_card(callback, card)
            return
        if not (raw_season.isascii() and raw_season.isdigit()):
            await callback.answer(str(_DEAD_BUTTON))
            return
        try:
            seasons = await tracker.toggle_season(title_id, int(raw_season))
        except UnknownTitle:
            await callback.answer(str(_NOT_IN_LIST))
            return
        except UnknownSeason:
            await callback.answer(say("Такого сезона нет или он ещё не вышел.", "There is no such season, or it is not out yet."))
            return
        except Exception as exc:
            logging.warning("marking a season failed: %s", repr(exc))
            await callback.answer(say("Не удалось сохранить. Попробуйте ещё раз.", "Could not save. Try again."))
            return
        await callback.answer()
        try:
            await callback.message.edit_reply_markup(reply_markup=seasons_markup(title_id, seasons))
        except Exception as exc:  # the marks are saved; a stale message only keeps its old look
            logging.debug("could not refresh the season buttons: %s", repr(exc))

    # --- «Удалить» ------------------------------------------------------------------------------

    async def ask_delete(callback: CallbackQuery, title_id: int) -> None:
        card = await tracker.title_card(title_id)
        if card is None:
            await callback.answer(str(_NOT_IN_LIST))
            return
        await callback.answer()
        if callback.message is not None:
            await callback.message.answer(
                delete_question([card.name]),
                reply_markup=confirm_markup(f"{_DELETE_PREFIX}{_YES}:{title_id}", f"{_DELETE_PREFIX}{_NO}:{title_id}"),
            )

    async def answer_delete(callback: CallbackQuery) -> None:
        answer, _, raw_id = callback.data.removeprefix(_DELETE_PREFIX).partition(":")
        if answer not in (_YES, _NO) or not (raw_id.isascii() and raw_id.isdigit()):
            await callback.answer(str(_DEAD_BUTTON))
            return
        if answer == _NO:
            await drop_buttons(callback)
            await callback.answer(say("Отменено, тайтл остался в списке.", "Canceled, the title stays in the list."))
            return
        try:
            result = await tracker.delete_title(int(raw_id))
        except UnknownTitle:
            await drop_buttons(callback)
            await callback.answer(str(_NOT_IN_LIST))
            return
        except Exception as exc:  # the question stays, so the press can be repeated
            logging.warning("deleting a title failed: %s", repr(exc))
            await callback.answer(say("Не удалось удалить. Попробуйте ещё раз.", "Could not delete. Try again."))
            return
        await drop_buttons(callback)
        await callback.answer()
        if callback.message is not None:
            await callback.message.answer(say(f"🗑 Удалено: {result.name}", f"🗑 Deleted: {result.name}"))

    async def press_action(callback: CallbackQuery) -> None:
        name, _, raw = callback.data.removeprefix(_ACTION_PREFIX).partition(":")
        number = int(raw) if raw.isascii() and raw.isdigit() else None
        if name == FOLLOW:
            await follow_title(callback, raw)
        elif number is not None and name == WATCHED:
            await mark_watched(callback, number)
        elif number is not None and name == SEASONS:
            await open_seasons_choice(callback, number)
        elif number is not None and name == CARD:
            await show_card_of(callback, number)
        elif number is not None and name == DELETE:
            await ask_delete(callback, number)
        elif number is not None and name == TAKE_OUT:
            await take_out(callback, number)
        else:
            await callback.answer(str(_DEAD_BUTTON))

    router.message.register(start, CommandStart())
    router.message.register(send_summary_now, Command(SUMMARY_COMMAND))
    router.message.register(send_summary_now, F.text.in_(both_texts(SUMMARY_BUTTON)))  # both: a keyboard of the other
    router.message.register(no_add_button, F.text.in_(both_texts(ADD_BUTTON)))  # language stays on the phone
    if links is not None:  # the old texts of the menu: an old keyboard on the phone still sends them
        router.message.register(list_moved, F.text.in_(both_texts(MY_TITLES_BUTTON)))
        router.message.register(test_event_moved, F.text.in_(both_texts(TEST_EVENT_BUTTON)))
    register_list_handlers(router, tracker, chat_mode=links is None)
    register_test_event_handlers(router, tracker, chat_mode=links is None)

    router.callback_query.register(refuse_old_add_button, F.data.startswith(_OLD_ADD_PREFIXES))
    router.callback_query.register(show_card, F.data.startswith(CARD_PREFIX))
    router.callback_query.register(press_action, F.data.startswith(_ACTION_PREFIX))
    router.callback_query.register(answer_delete, F.data.startswith(_DELETE_PREFIX))
    router.callback_query.register(flip_season, F.data.startswith(_SEASON_PREFIX))
    router.callback_query.register(refuse_old_season_button, F.data.startswith(_OLD_SEASON_PREFIX))

    # last: every message the handlers above did not take is an inbox item
    menu = {text for button in (TEST_EVENT_BUTTON, MY_TITLES_BUTTON, SUMMARY_BUTTON, ADD_BUTTON) for text in both_texts(button)}
    register_inbox_handlers(router, tracker, menu, TitleCards(show_title, ask_seasons_in), poster_site, owner_chat)
    dp.include_router(router)
    return router
