"""Bot side of «Тестовое событие»: the list of samples, the delivery-rules check and their buttons.

`register_test_event_handlers` puts them on the owner router of `tracker_handlers`. The menu text «🧪 Тестовое событие»
is taken only in chat mode (in link mode there is no test event any more and `tracker_handlers` answers the text with a
sentence about it, spec 9.2c · 8, section 6); the buttons (`tev:`, `tchk:`, `twin:`) work in both modes, so a message sent before keeps its buttons
alive. The last item of the list is «🕒 Проверить правила доставки», which asks for a moment of the week and shows what
the delivery rules do with an event at that moment (the logic is `Tracker.delivery_check`; the bot words the answer).
"""

import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.language import Phrase, both_texts, say
from app.tracker import series_messages
from app.tracker.core import CheckOutcome, Tracker, UnknownCheck, UnknownSample
from app.tracker.test_samples import DELIVERY_CHECKS

TEST_EVENT_BUTTON = Phrase("🧪 Тестовое событие", "🧪 Test event")
RULES_CHECK_BUTTON = Phrase("🕒 Проверить правила доставки", "🕒 Check the delivery rules")  # the last item of the list
RULES_CHECK_CALLBACK = "tchk:open"
_SAMPLE_PREFIX = "tev:"
_CHECK_PREFIX = "twin:"  # twin:<delivery check id>: a test event as if it were queued at that moment of the week (sent buttons keep it)


def register_test_event_handlers(router: Router, tracker: Tracker, *, chat_mode: bool) -> None:
    """«Тестовое событие» (only in chat mode) and the buttons of the samples and of the check (always) on `router`."""

    async def show_menu(message: Message) -> None:
        rows = [
            [InlineKeyboardButton(text=str(sample.label), callback_data=f"{_SAMPLE_PREFIX}{sample.id}")]
            for sample in tracker.test_samples()
        ]
        rows.append([InlineKeyboardButton(text=str(RULES_CHECK_BUTTON), callback_data=RULES_CHECK_CALLBACK)])
        await message.answer(
            say("Какое тестовое событие отправить?", "Which test event should I send?"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )

    async def send_test_event(callback: CallbackQuery) -> None:
        sample_id = callback.data.removeprefix(_SAMPLE_PREFIX)
        try:
            # a button of an old message may name a sample the menu does not offer now (Russian in games, in English)
            if all(offered.id != sample_id for offered in tracker.test_samples()):
                raise UnknownSample(sample_id)
            result = await tracker.send_test_event(sample_id)
        except UnknownSample:
            await callback.answer(say("Такого события больше нет, откройте меню заново.", "There is no such event anymore, open the menu again."))
            return
        except Exception as exc:  # not the send (a failed send is `delivered` False): whether it was queued is unknown
            logging.warning("sending the test event %s failed: %r", sample_id, exc)
            await callback.answer(say("Не удалось отправить тестовое событие. Попробуйте ещё раз.", "Could not send the test event. Try again."))
            return
        if result.delivered:
            await callback.answer(say("Отправлено", "Sent"))
        else:
            await callback.answer(say(
                "Не удалось отправить, событие осталось в очереди и придёт позже.",
                "Could not send it, the event stays in the queue and will come later.",
            ))

    async def show_rules_check(callback: CallbackQuery) -> None:
        rows = [
            [InlineKeyboardButton(text=str(c.label), callback_data=f"{_CHECK_PREFIX}{c.id}")]
            for c in DELIVERY_CHECKS
        ]
        await callback.answer()
        if callback.message is None:
            return
        sample = str(series_messages.SAMPLE_EPISODES_LABEL)  # named as its button names it
        await callback.message.answer(
            say(
                f"Какой момент недели подставить? Я отправлю тестовое событие «{sample}» "
                "так, как будто оно появилось именно тогда, и покажу, что с ним сделают правила доставки.",
                f"Which moment of the week should I take? I will send the test event “{sample}” "
                "as if it happened then, and show what the delivery rules do with it.",
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
        )

    async def run_rules_check(callback: CallbackQuery) -> None:
        try:
            result = await tracker.delivery_check(callback.data.removeprefix(_CHECK_PREFIX))
        except UnknownCheck:
            await callback.answer(say("Такого момента больше нет, откройте меню заново.", "There is no such moment anymore, open the menu again."))
            return
        except Exception as exc:
            logging.warning("delivery rules check failed: %s", repr(exc))
            await callback.answer(say("Не удалось выполнить проверку. Попробуйте ещё раз.", "Could not do the check. Try again."))
            return
        await callback.answer()

        if result.outcome is CheckOutcome.AT_ONCE:
            text = say(
                f"Как будто сейчас {result.moment}: сообщения пришли сразу, правила их не задерживают.",
                f"As if it is {result.moment} now: the messages came at once, the rules do not hold them.",
            )
        elif result.outcome is CheckOutcome.HELD:
            text = say(
                f"Как будто сейчас {result.moment}: в этот момент ничего не пришло, события копились. "
                f"Выше — сводка, которая уйдёт {result.release}.",
                f"As if it is {result.moment} now: nothing came at that moment, the events were collected. "
                f"Above is the summary that goes out on {result.release}.",
            )
        else:
            text = say(
                "Не удалось отправить, события остались в очереди и придут позже.",
                "Could not send them, the events stay in the queue and will come later.",
            )
        if callback.message is not None:
            await callback.message.answer(text)

    if chat_mode:
        router.message.register(show_menu, F.text.in_(both_texts(TEST_EVENT_BUTTON)))
    router.callback_query.register(send_test_event, F.data.startswith(_SAMPLE_PREFIX))
    router.callback_query.register(show_rules_check, F.data == RULES_CHECK_CALLBACK)
    router.callback_query.register(run_rules_check, F.data.startswith(_CHECK_PREFIX))
