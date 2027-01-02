"""The message of the games added from the Steam wishlist and «Убрать» under it (stage 6.6, ticket 03; spec 5.2, 5.4,
5.5): several games in one, by ten, a row of buttons a game, apart from the summary on a work day, in the quiet hours and
by «Сводка сейчас», «Убрать» in the core and in the bot, the sample."""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import CallbackQuery, Chat, InlineKeyboardMarkup, Message, Update, User
from sqlalchemy import select

from app.bot.access import AccessMiddleware
from app.bot.app_links import AppLinks
from app.bot.tracker_handlers import actions_markup, register_tracker_handlers
from app.tracker import delivery, wishlist_events
from app.tracker.actions import wishlist_actions
from app.tracker.core import NotWanted, UnknownTitle
from app.tracker.models import Title, TitleKind, TitleStatus
from wishlist_fakes import World, game

OWNER = 42
NAMES_HEAD = "🎮 Из вишлиста Steam добавил в «Хочу поиграть»:"


@pytest.fixture
def world():
    world = World()
    for app_id in range(10, 31):
        world.igdb.put(app_id)
    return world


def run(coro):
    return asyncio.run(coro)


def names(*numbers):
    return "\n".join([NAMES_HEAD, *(f"• Game 9{n}" for n in numbers)])


def one(number):
    return wishlist_events.added_text(f"Game 9{number}")


def labels(actions):
    """The buttons of a message as rows of labels, as `actions_markup` puts them."""
    markup = actions_markup(actions)
    return [] if markup is None else [[b.text for b in row] for row in markup.inline_keyboard]


async def real_hours(world):
    """The rules of the owner: `conftest` opens every window of the defaults."""
    await world.tracker.set_delivery_rules(
        workdays=[6, 0, 1, 2, 3], summary_at="15:00", quiet_from="21:00", quiet_until="07:30"
    )


async def connected(world):
    """The wishlist is followed, empty, and its message has gone."""
    await world.read()
    await world.tracker.summary_now()
    forget(world)


def forget(world):
    world.sender.sent.clear()
    world.sender.buttons.clear()
    world.sender.actions.clear()


async def added(world, *numbers):
    await connected(world)
    await world.read(*numbers)


# --- the message ---


def test_one_game_is_told_with_its_card_and_take_out_in_one_row(world):
    async def scenario():
        await added(world, 10)
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert world.sender.sent == [one(10)]
    assert labels(world.sender.actions[0]) == [["📄 Карточка", "🗑 Убрать"]]
    assert world.sender.buttons == [[("card", 1), ("take_out", 1)]]


def test_several_games_waiting_together_make_one_message_with_a_row_a_game(world):
    async def scenario():
        await added(world, 10, 11, 12)
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert world.sender.sent == [names(10, 11, 12)]
    assert labels(world.sender.actions[0]) == [
        [f"📄 Game 9{n}", "🗑 Убрать"] for n in (10, 11, 12)
    ]
    assert world.sender.buttons[0] == [
        ("card", 1), ("take_out", 1), ("card", 2), ("take_out", 2), ("card", 3), ("take_out", 3)
    ]


def test_eleven_games_are_two_messages_of_ten_and_one(world):
    async def scenario():
        await added(world, *range(10, 21))
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert world.sender.sent == [names(*range(10, 20)), one(20)]
    assert len(labels(world.sender.actions[0])) == 10
    assert labels(world.sender.actions[1]) == [["📄 Карточка", "🗑 Убрать"]]


def test_twenty_games_are_two_messages_of_ten(world):
    async def scenario():
        await added(world, *range(10, 30))
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert world.sender.sent == [names(*range(10, 20)), names(*range(20, 30))]
    assert [len(labels(a)) for a in world.sender.actions] == [10, 10]


def test_a_long_name_is_cut_on_its_button_and_not_in_the_line(world):
    long = "A game with a very long name that does not fit a button"
    world.igdb.put(10, game(910, long, steam_id="10"))

    async def scenario():
        await added(world, 10, 11)
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert f"• {long}\n" in world.sender.sent[0]
    assert labels(world.sender.actions[0])[0][0] == f"📄 {long[:29]}…"


def test_in_link_mode_the_card_is_a_link_and_take_out_calls_the_bot():
    actions = wishlist_actions([(1, "A"), (2, "B")])

    markup = actions_markup(actions, AppLinks("http://192.168.1.2:8080"))

    assert [[(b.text, b.url, b.callback_data) for b in row] for row in markup.inline_keyboard] == [
        [("📄 A", "http://192.168.1.2:8080/titles/1", None), ("🗑 Убрать", None, "tact:take_out:1")],
        [("📄 B", "http://192.168.1.2:8080/titles/2", None), ("🗑 Убрать", None, "tact:take_out:2")],
    ]


# --- the hours and the summary ---


def test_on_a_work_day_it_comes_at_the_summary_hour_beside_the_summary(world):
    """A work day, 14:05: the game IGDB does not know is a line of the summary, the two added ones are not."""
    world.igdb.names["50"] = "Tiny Farm"

    async def scenario():
        await real_hours(world)
        await connected(world)
        await world.read(10, 11, 50)
        await world.tracker.deliver_pending()
        assert world.sender.sent == []
        world.clock.now += timedelta(hours=1)  # 15:05
        await world.tracker.deliver_pending()

    run(scenario())
    message, summary = world.sender.sent
    assert message == names(10, 11)
    assert summary.startswith("📋 Сводка") and "Tiny Farm" in summary and "Из вишлиста" not in summary
    assert labels(world.sender.actions[1]) == []  # it takes no button of the summary


def test_in_the_quiet_hours_it_waits_for_the_morning_and_stays_a_message_of_its_own(world):
    world.clock.now = datetime(2026, 12, 24, 19, 0, tzinfo=timezone.utc)  # Thursday, 22:00 in Moscow

    async def scenario():
        await real_hours(world)
        await added(world, 10, 11)
        await world.tracker.deliver_pending()
        assert world.sender.sent == []
        world.clock.now = datetime(2026, 12, 25, 4, 30, tzinfo=timezone.utc)  # Friday, a day off, 07:30
        await world.tracker.deliver_pending()

    run(scenario())
    assert world.sender.sent == [names(10, 11)]


def test_summary_now_sends_it_apart_from_the_summary(world):
    world.igdb.names["50"] = "Tiny Farm"

    async def scenario():
        await connected(world)
        await world.read(10, 11, 50)
        return await world.tracker.summary_now()

    result = run(scenario())
    assert result.delivered and result.events == 3
    message, summary = world.sender.sent
    assert message == names(10, 11) and summary.startswith("📋 Сводка") and "Из вишлиста" not in summary


def test_summary_now_with_nothing_else_sends_the_message_alone(world):
    async def scenario():
        await added(world, 10)
        return await world.tracker.summary_now()

    result = run(scenario())
    assert result.delivered and world.sender.sent == [one(10)]


def test_a_failed_send_that_outlived_the_quiet_hours_is_still_a_message_of_its_own():
    rules = delivery.DeliveryRules()
    queued = datetime(2026, 12, 25, 12, 0)  # a day off; the next pass is the working Sunday after the summary hour
    pending = delivery.Pending(1, 1, wishlist_events.ADDED, 1, "text", {"name": "A"}, queued)

    single, summary = rules.due([pending], datetime(2026, 12, 27, 16, 0))

    assert single == [pending] and summary == []


# --- «Убрать» ---


def test_take_out_deletes_the_game_and_it_is_not_added_again(world):
    async def scenario():
        await added(world, 10, 11)
        result = await world.tracker.take_out_title(1)
        await world.press()
        await world.read(11)
        await world.read(10, 11)
        return result

    assert run(scenario()).name == "Game 910"
    assert list(world.titles()) == ["Game 911"]
    assert world.outcomes() == {"10": "declined", "11": "added"}
    assert [e for e in world.texts() if "Game 910" in e] == []  # its message, not sent yet, went with it


@pytest.mark.parametrize("status", [s for s in TitleStatus if s != TitleStatus.WANT])
def test_take_out_works_only_in_want(world, status):
    async def scenario():
        await added(world, 10)
        with world.factory() as session:
            session.get(Title, 1).status = status
            session.commit()
        with pytest.raises(NotWanted):
            await world.tracker.take_out_title(1)

    run(scenario())
    assert list(world.titles()) == ["Game 910"] and world.outcomes() == {"10": "added"}


def test_take_out_of_a_game_that_is_gone(world):
    async def scenario():
        await added(world, 10)
        await world.tracker.delete_title(1)
        with pytest.raises(UnknownTitle):
            await world.tracker.take_out_title(1)

    run(scenario())


# --- «Убрать» in the bot ---


@pytest.fixture
def said(monkeypatch):
    """What the bot answers: ("message" | "popup", text) and ("markup", rows of labels | None)."""
    log = []

    async def message_answer(self, text=None, **kwargs):
        log.append(("message", text))

    async def callback_answer(self, text=None, **kwargs):
        log.append(("popup", text))

    async def edit_markup(self, reply_markup=None, **kwargs):
        rows = None if reply_markup is None else [[b.text for b in r] for r in reply_markup.inline_keyboard]
        log.append(("markup", rows))

    monkeypatch.setattr(Message, "answer", message_answer)
    monkeypatch.setattr(CallbackQuery, "answer", callback_answer)
    monkeypatch.setattr(Message, "edit_reply_markup", edit_markup)
    return log


async def press(world, data, markup: InlineKeyboardMarkup):
    dispatcher = Dispatcher()
    dispatcher.update.outer_middleware(AccessMiddleware([OWNER]))
    register_tracker_handlers(dispatcher, world.tracker, [OWNER])
    user = User(id=OWNER, is_bot=False, first_name="x")
    message = Message(
        message_id=1, date=1, chat=Chat(id=OWNER, type="private"), from_user=user, text="menu", reply_markup=markup
    )
    query = CallbackQuery(id="1", from_user=user, chat_instance="c", data=data, message=message)
    await dispatcher.feed_update(Bot(token="123456:TEST"), Update(update_id=1, callback_query=query))


def two_games_markup():
    return actions_markup(wishlist_actions([(1, "Game 910"), (2, "Game 911")]))


SECOND_ROW = [["📄 Game 911", "🗑 Убрать"]]


def test_the_press_takes_the_row_off_and_says_so(world, said):
    async def scenario():
        await added(world, 10, 11)
        await press(world, "tact:take_out:1", two_games_markup())

    run(scenario())
    assert said == [
        ("markup", SECOND_ROW),
        ("popup", None),
        ("message", "Убрал «Game 910», из вишлиста больше не добавлю"),
    ]
    assert list(world.titles()) == ["Game 911"]


def test_the_press_on_the_last_row_takes_the_buttons_off(world, said):
    async def scenario():
        await added(world, 10)
        await press(world, "tact:take_out:1", actions_markup(wishlist_actions([(1, "")])))

    run(scenario())
    assert said[0] == ("markup", None)


def test_the_press_of_a_game_in_progress_changes_nothing(world, said):
    async def scenario():
        await added(world, 10, 11)
        await world.tracker.mark_started(1)
        await press(world, "tact:take_out:1", two_games_markup())

    run(scenario())
    assert said == [("popup", "Игра уже не в «Хочу поиграть». Удалить её можно в карточке")]
    assert list(world.titles()) == ["Game 910", "Game 911"]


def test_the_press_of_a_game_that_is_gone_takes_its_row_off(world, said):
    async def scenario():
        await added(world, 10, 11)
        await world.tracker.delete_title(1)
        await press(world, "tact:take_out:1", two_games_markup())

    run(scenario())
    assert said == [("markup", SECOND_ROW), ("popup", "Этого тайтла больше нет в списке.")]


def test_a_failed_press_keeps_the_buttons(world, said, monkeypatch):
    async def fails(title_id):
        raise RuntimeError("no database")

    async def scenario():
        await added(world, 10)
        monkeypatch.setattr(world.tracker, "take_out_title", fails)
        await press(world, "tact:take_out:1", actions_markup(wishlist_actions([(1, "")])))

    run(scenario())
    assert said == [("popup", "Не удалось убрать. Попробуйте ещё раз.")]


# --- the sample ---


def test_the_sample_is_sent_without_buttons(world):
    (sample,) = [s for s in world.tracker.test_samples() if s.label == "Игра из вишлиста Steam"]

    run(world.tracker.send_test_event(sample.id))

    assert world.sender.sent == [f"🧪 Тестовое событие «{sample.label}»: {wishlist_events.added_text('Hades II')}"]
    assert world.sender.actions == [[]]
    with world.factory() as session:
        assert session.scalars(select(Title).where(Title.kind == TitleKind.GAME)).all() == []


# --- KI-113: two quick presses on one message (pinned, open) ----------------------------------------------------------


def test_a_second_press_with_the_old_keyboard_brings_the_first_removed_row_back(world, said):
    """KI-113, as it is now: the new keyboard is made from the one that came with the press, and the second press made
    before the first edit arrived still carries both rows."""

    async def scenario():
        await added(world, 10, 11)
        old = two_games_markup()
        await press(world, "tact:take_out:1", old)
        await press(world, "tact:take_out:2", old)

    run(scenario())

    assert [rows for kind, rows in said if kind == "markup"] == [SECOND_ROW, [["📄 Game 910", "🗑 Убрать"]]]
