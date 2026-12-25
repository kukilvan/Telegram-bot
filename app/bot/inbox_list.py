"""The bot's list of variants of an inbox item: the album of posters, the text and its buttons.

The core hands over the list (`VariantList`: the heading and the two lines of each variant, spec 6.2 of 9.2b); the bot
numbers them, names the buttons and sends two messages: the album of the posters of the variants (6.3), each photo
captioned with its number, then the list with a button per variant and the last one «Ничего из этого» (nothing added
yet) or «Готово». The second line of a variant ends with the link «трейлер», so the list goes as HTML, every name in it
escaped, and without a preview: Telegram would hang a large picture of the first video under it (7.2 of part 2 of 9.2e).
Two posters or more are one album (`answer_media_group`), one is a photo, none — no album. A poster Telegram cannot
fetch fails the whole album: a warning in the log, and the list comes alone; nothing is tried again.
While the core searches, the chat shows «печатает…» (`typing`), sent again every 4 seconds until the answer.
"""

import asyncio
import html
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, LinkPreviewOptions

from app.bot.card_message import Chat
from app.language import Phrase
from app.tracker.core import CARD_SIZE, VariantList, VariantRow, poster_url

PREFIX = "inb:"  # inb:<item>:v:<n> a variant; inb:<item>:e the last button
VARIANT, END = "v", "e"
NOTHING_FITS = Phrase("Ничего из этого", "None of these")
DONE = Phrase("Готово", "Done")
IN_LIST_MARK = Phrase(" · в списке", " · in the list")
ADDED_MARK = "✅ "
TRAILER_LINK = Phrase("трейлер", "trailer")
ALBUM_MOST = 10  # photos Telegram takes in one album
TYPING_EVERY = 4.0  # seconds: Telegram shows a chat action for about five


def _escaped(text: str) -> str:
    return html.escape(text, quote=False)


def _variant_text(row: VariantRow) -> str:
    text = _escaped(f"{row.number + 1}. {row.text}")
    return f'{text} · <a href="{html.escape(row.trailer)}">{TRAILER_LINK}</a>' if row.trailer else text


def list_text(variants: VariantList, first: str = "") -> str:
    """HTML: the heading, then each variant: `<n>. `, its two lines and the link «трейлер», a blank line between them;
    `first` before it all (the line «Предыдущий…», plain text)."""
    return _escaped(first) + "\n\n".join([_escaped(variants.heading), *map(_variant_text, variants.rows)])


def button_label(row: VariantRow) -> str:
    """`<n>. <name>`; ` · в списке` after a title in the list; `✅ ` before one added from this item."""
    label = f"{row.number + 1}. {row.button}"
    if row.added:
        return ADDED_MARK + label
    return label + IN_LIST_MARK if row.in_list else label


def list_markup(variants: VariantList) -> InlineKeyboardMarkup:
    """A button per variant, one a row; the last row «Ничего из этого» while nothing is added, «Готово» after."""
    item = variants.item_id
    rows = [
        [InlineKeyboardButton(text=button_label(row), callback_data=f"{PREFIX}{item}:{VARIANT}:{row.number}")]
        for row in variants.rows
    ]
    last = str(DONE if variants.any_added else NOTHING_FITS)
    rows.append([InlineKeyboardButton(text=last, callback_data=f"{PREFIX}{item}:{END}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def send_album(chat: Chat, variants: VariantList, poster_site: str | None = None) -> None:
    """The posters of the variants in the list's order, each captioned with its number. A refusal is only logged."""
    posters = [(row.number, poster_url(row.poster, CARD_SIZE, poster_site)) for row in variants.rows]
    posters = [(number, address) for number, address in posters if address][:ALBUM_MOST]
    try:
        if len(posters) >= 2:
            await chat.answer_media_group(
                media=[InputMediaPhoto(media=address, caption=str(number + 1)) for number, address in posters]
            )
        elif posters:
            number, address = posters[0]
            await chat.answer_photo(photo=address, caption=str(number + 1))
    except Exception as exc:  # a poster Telegram cannot fetch: the list comes alone
        logging.warning("Telegram refused the posters of inbox item %s: %r", variants.item_id, exc)


async def show_list(chat: Chat, variants: VariantList, poster_site: str | None = None, first: str = "") -> None:
    """The album, then the list with its buttons."""
    await send_album(chat, variants, poster_site)
    await chat.answer(
        list_text(variants, first), parse_mode="HTML", reply_markup=list_markup(variants),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


async def _keep_typing(bot: Bot, chat_id: int) -> None:
    while True:
        try:
            await bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        except Exception as exc:  # only a sign of work: the answer matters more
            logging.debug("could not show typing: %r", exc)
        await asyncio.sleep(TYPING_EVERY)


@asynccontextmanager
async def typing(bot: Bot, chat_id: int | None) -> AsyncIterator[None]:
    """«печатает…» in the chat while the block runs (None: no chat to show it in)."""
    if chat_id is None:
        yield
        return
    task = asyncio.create_task(_keep_typing(bot, chat_id))
    try:
        yield
    finally:
        task.cancel()
