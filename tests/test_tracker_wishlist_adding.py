"""The games of the Steam wishlist come by themselves (stage 6.6, ticket 02), through the facade: what becomes of each game,
a stop after every step, IGDB silent and without keys, one game that cannot be stored, the owner's hands during a check and
between them (4.5), the spread of the first polls, the messages 5.1–5.3 and their way to the owner."""

import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.providers.igdb import IgdbError
from app.providers.steam import SteamError
from app.tracker import wishlist_events, wishlist_store
from app.tracker.core import SourceNotConfigured
from app.tracker.games import INTERVAL_QUIET, INTERVAL_WAITING
from app.tracker.models import (
    Event, GamePlatformRecord, SettingRecord, SourceSnapshot, Title, TitleKind, TitleStatus,
)
from app.tracker.settings_store import MY_PLATFORMS_SETTING
from app.tracker.wishlist_adding import WishlistAdding
from app.tracker.wishlist_events import added_text, connected_text, missed_text, shown_name
from app.tracker.wishlist_models import WishlistProblem
from app.tracker.wishlist_store import CHECK_EVERY, RETRY_AFTER
from wishlist_fakes import NAIVE, OLD, ONE, TWO, World, game, wishes

WEEK = timedelta(days=7)
DOWN = IgdbError("IGDB /games failed (HTTP 502)", 502)


@pytest.fixture
def world():
    world = World()
    for app_id in (10, 20, 30, 40):
        world.igdb.put(app_id)
    return world


def run(coro):
    return asyncio.run(coro)


def problem(world):
    state = world.state()
    return state.problem, state.next_check_at - world.clock.now.replace(tzinfo=None)


def set_status(world, title_id, status):
    with world.factory() as session:
        session.get(Title, title_id).status = status
        session.commit()


# --- what becomes of a game ---


def test_the_first_read_adds_every_game_and_tells_once(world):
    world.igdb.names["40"] = "Tiny Farm"
    world.igdb.known.pop("40")

    async def scenario():
        await world.tracker.add_title(TitleKind.GAME, "930")
        await world.read(10, 20, 30, 40)
        await world.press()

    run(scenario())
    assert world.outcomes() == {"10": "added", "20": "added", "30": "listed", "40": "missed"}
    assert list(world.titles()) == ["Game 930", "Game 910", "Game 920"]
    assert world.texts() == [
        "🎮 Вишлист Steam подключён: добавил 2 игры в «Хочу поиграть», 1 уже была в трекере, не нашёл 1: «Tiny Farm»"
    ]
    assert world.igdb.asked == [["10", "20", "30", "40"]]  # nothing waits for the second check
    assert problem(world) == (None, CHECK_EVERY) and world.state().connected_at == NAIVE


def test_an_added_game_is_that_of_the_search(world):
    snapshot = game(910, "Hades II", steam_id="10", platforms=(6, 130))
    world.igdb.put(10, snapshot)
    by_hand = World()
    by_hand.igdb.put(10, snapshot)
    for each in (world, by_hand):
        with each.factory() as session:
            session.merge(SettingRecord(key=MY_PLATFORMS_SETTING, value=["pc", "ps5"]))
            session.commit()

    run(world.read(10))
    run(by_hand.tracker.add_title(TitleKind.GAME, "910"))

    def stored(each):
        with each.factory() as session:
            title = session.scalar(select(Title))
            marks = {row.platform: row.playing for row in session.scalars(select(GamePlatformRecord))}
            state = session.scalar(select(SourceSnapshot.state))
            return title.name, title.status, title.tracking_enabled, title.added_at, marks, state

    assert stored(world) == stored(by_hand)
    assert stored(world)[1] is TitleStatus.WANT and stored(world)[4]["pc"] is True and False in stored(world)[4].values()


@pytest.mark.parametrize("status", list(TitleStatus))
def test_a_game_of_the_tracker_in_any_status_is_not_changed(world, status):
    async def scenario():
        added = await world.tracker.add_title(TitleKind.GAME, "910")
        set_status(world, added.title_id, status)
        world.clock.now += timedelta(days=3)
        await world.read(10)

    run(scenario())
    with world.factory() as session:
        (title,) = session.scalars(select(Title))
        assert (title.status, title.added_at, title.status_changed_at) == (status, NAIVE, NAIVE)
    assert world.outcomes() == {"10": "listed"}
    assert world.texts() == ["🎮 Вишлист Steam подключён: 1 уже была в трекере"]


def test_a_game_put_there_later_has_a_message_of_its_own_with_its_card(world):
    async def scenario():
        await world.read(10)
        await world.tracker.summary_now()
        await world.read(10, 20)
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert world.sender.sent[-1] == "🎮 Из вишлиста Steam добавил «Game 920» в «Хочу поиграть»"
    added = world.titles()["Game 920"]
    assert world.sender.buttons == [[], [("card", added), ("take_out", added)]]


def test_the_record_already_in_the_list_goes_before_a_better_one(world):
    world.igdb.put(10, game(1, "The popular"), game(2, "The owner's"))

    async def scenario():
        await world.tracker.add_title(TitleKind.GAME, "2")
        await world.read(10)

    run(scenario())
    assert list(world.titles()) == ["The owner's"] and world.outcomes() == {"10": "listed"}
    assert world.game("10").igdb_id == "2"


def test_two_numbers_of_one_game_add_it_once(world):
    both = game(1, "Hades II", steam_id="20")
    world.igdb.put(10, both)
    world.igdb.put(20, both)

    run(world.read(10, 20))

    assert list(world.titles()) == ["Hades II"] and sorted(world.outcomes().values()) == ["added", "listed"]
    assert {world.game("10").igdb_id, world.game("20").igdb_id} == {"1"}


def test_the_oldest_wish_is_added_first(world):
    async def scenario():
        world.steam.answers[ONE] = wishes(10, at=datetime(2026, 3, 1)) + wishes(20, at=OLD) + wishes(30, at=datetime(2026, 2, 1))
        await world.save(ONE)

    run(scenario())
    assert list(world.titles()) == ["Game 920", "Game 930", "Game 910"]


def test_a_game_igdb_does_not_know_is_asked_once_a_week_and_comes_with_the_message_of_a_new_one(world):
    world.igdb.known.pop("10")

    async def scenario():
        await world.read(10)
        world.igdb.put(10)
        world.clock.now += WEEK - timedelta(seconds=1)
        await world.press()
        assert world.outcomes() == {"10": "missed"} and len(world.igdb.asked) == 1
        world.clock.now += timedelta(seconds=1)
        await world.press()

    run(scenario())
    assert world.outcomes() == {"10": "added"} and len(world.igdb.asked) == 2
    assert world.texts()[1:] == ["🎮 Из вишлиста Steam добавил «Game 910» в «Хочу поиграть»"]


def test_games_not_found_later_are_told_in_one_message_the_first_time_only(world):
    world.igdb.names |= {"50": "Tiny Farm", "60": "Pixel"}

    async def scenario():
        await world.read(10)
        await world.read(10, 50, 60)
        for _ in range(2):
            world.clock.now += WEEK
            await world.press()

    run(scenario())
    assert len(world.igdb.asked) == 4
    assert world.texts()[1:] == [missed_text(["«Tiny Farm»", "«Pixel»"])]


def test_a_game_gone_from_the_wishlist_is_neither_looked_up_nor_changed(world):
    world.igdb.known.pop("20")

    async def scenario():
        await world.read(10, 20)
        world.clock.now += WEEK
        await world.read()

    run(scenario())
    assert len(world.igdb.asked) == 1 and list(world.titles()) == ["Game 910"]
    assert world.outcomes() == {"10": "added", "20": "missed"} and len(world.texts()) == 1


# --- a stop, a failure ---


@pytest.mark.parametrize("numbers", [1, 100, 101, 250])
def test_the_games_are_asked_in_packs_of_a_hundred(world, numbers):
    run(world.read(*range(1000, 1000 + numbers)))

    assert [len(pack) for pack in world.igdb.asked] == [100] * (numbers // 100) + ([numbers % 100] if numbers % 100 else [])


@pytest.mark.parametrize("connected", [False, True])
@pytest.mark.parametrize("step", ["_waiting", "_settle:0", "_settle:1", "_settle:2", "_end"])
def test_a_stop_after_any_step_loses_and_repeats_nothing(tmp_path, monkeypatch, step, connected):
    """The process dies right before a step; another one goes on from the database at its first beat."""
    url = f"sqlite:///{(tmp_path / 'tracker.db').as_posix()}"
    name, _, place = step.partition(":")
    whole, calls = getattr(WishlistAdding, name), []

    def dies(self, *args):
        calls.append(args)
        if len(calls) - 1 == int(place or 0):
            raise asyncio.CancelledError
        return whole(self, *args)

    def begin():
        world = World(url)
        for app_id in (10, 20, 30, 40):
            world.igdb.put(app_id)
        return world

    before = begin()
    if connected:
        run(before.read(40))

    async def cut():
        with pytest.raises(asyncio.CancelledError):
            await before.read(10, 20, 30, 40)

    with monkeypatch.context() as patched:
        patched.setattr(WishlistAdding, name, dies)
        run(cut())
    after = begin()
    after.steam.answers[ONE] = wishes(10, 20, 30, 40)
    run(after.beat())  # due at once, not in six hours
    run(after.press())

    assert sorted(after.titles()) == ["Game 910", "Game 920", "Game 930", "Game 940"]
    assert set(after.outcomes().values()) == {"added"} and problem(after) == (None, CHECK_EVERY)
    whole_text = "🎮 Вишлист Steam подключён: добавил {} в «Хочу поиграть»".format
    assert sorted(after.texts()) == sorted(
        [whole_text("1 игру"), *(added_text(f"Game 9{n}") for n in (10, 20, 30))] if connected else [whole_text("4 игры")]
    )


def test_igdb_silent_halfway_leaves_what_was_added_and_one_message_comes_at_the_end(world):
    numbers = range(1000, 1150)
    for number in numbers:
        world.igdb.put(number)
    world.igdb.fails[1] = DOWN

    async def scenario():
        await world.read(*numbers)
        assert len(world.titles()) == 100 and world.texts() == []
        assert problem(world) == (WishlistProblem.IGDB, RETRY_AFTER) and world.state().connected_at is None
        block = await world.tracker.steam_wishlist()
        assert block.line == "IGDB не ответил: осталось добавить 50 игр, попробую ещё раз через полчаса"
        world.clock.now += RETRY_AFTER
        await world.beat()

    run(scenario())
    assert [len(pack) for pack in world.igdb.asked] == [100, 50, 50] and problem(world) == (None, CHECK_EVERY)
    assert world.texts() == ["🎮 Вишлист Steam подключён: добавил 150 игр в «Хочу поиграть»"]


def test_after_the_connection_a_check_cut_by_igdb_tells_what_it_did_add(world):
    world.igdb.fails[2] = DOWN
    numbers = range(1000, 1101)
    world.igdb.put(1000)

    async def scenario():
        await world.read(10)
        await world.read(10, *numbers)

    run(scenario())
    assert world.texts()[1] == added_text("Game 91000") and len(world.texts()) == 3  # and the 99 not found
    assert problem(world) == (WishlistProblem.IGDB, RETRY_AFTER) and world.outcomes()["1100"] is None


def test_a_bug_in_the_look_up_is_tried_again_like_a_failure(world, caplog):
    world.igdb.fails[0] = RuntimeError("a bug")

    async def scenario():
        await world.read(10)
        assert problem(world) == (WishlistProblem.IGDB, RETRY_AFTER) and "a bug" in caplog.text
        await world.press()

    run(scenario())
    assert world.outcomes() == {"10": "added"}


@pytest.mark.parametrize("without", ["keys", "source"])
def test_without_the_keys_of_igdb_the_wishlist_is_read_and_nothing_added(without):
    world = World(games=without == "keys")
    world.igdb.fails[0] = SourceNotConfigured("IGDB_CLIENT_ID is empty")

    run(world.read(10, 20))

    assert problem(world) == (WishlistProblem.NO_KEYS, CHECK_EVERY) and world.state().count == 2
    assert world.titles() == {} and world.texts() == [] and set(world.outcomes().values()) == {None}
    assert run(world.tracker.steam_wishlist()).line.endswith("не могу: игры не подключены (нет ключей IGDB)")


def test_a_failure_of_steam_adds_nothing_and_asks_igdb_nothing(world):
    async def scenario():
        await world.read(10)
        world.steam.answers[ONE] = SteamError("down")
        await world.press()

    run(scenario())
    assert len(world.igdb.asked) == 1 and problem(world) == (WishlistProblem.STEAM, RETRY_AFTER)


def test_one_game_that_cannot_be_stored_stops_nothing_and_is_tried_again_in_a_week(world, caplog, monkeypatch):
    titles = world.tracker._titles
    whole = titles.store

    def store(session, kind, snapshot, earlier):
        result = whole(session, kind, snapshot, earlier)
        if snapshot.external_id == "920":
            raise RuntimeError("cannot be stored")
        return result

    async def scenario():
        with monkeypatch.context() as patched:
            patched.setattr(titles, "store", store)
            await world.read(10, 20, 30)
        assert list(world.titles()) == ["Game 910", "Game 930"]  # nothing of it is left
        assert world.outcomes() == {"10": "added", "20": "missed", "30": "added"}
        assert "the game 20 is not stored" in caplog.text and "Traceback" in caplog.text
        world.clock.now += WEEK
        await world.press()

    run(scenario())
    assert world.outcomes()["20"] == "added"
    assert world.texts() == [
        "🎮 Вишлист Steam подключён: добавил 2 игры в «Хочу поиграть», не нашёл 1: игра № 20", added_text("Game 920")
    ]


@pytest.mark.parametrize("then", [TWO, ""])
def test_a_profile_changed_while_igdb_is_asked_gets_nothing_of_the_old_one(world, then):
    async def scenario():
        world.igdb.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        while not world.igdb.asked:
            await asyncio.sleep(0.005)
        await world.tracker.save_steam_profile(then)
        world.igdb.gate.set()
        await world.settle()

    run(scenario())
    assert list(world.titles()) == (["Game 930"] if then else [])
    assert world.outcomes() == ({"30": "added"} if then else {}) and len(world.texts()) == bool(then)


def test_the_same_profile_cleared_and_saved_again_during_a_check_is_connected_once_by_its_own_check(world):
    async def scenario():
        world.igdb.gate = asyncio.Event()
        await world.tracker.save_steam_profile(ONE)
        while not world.igdb.asked:
            await asyncio.sleep(0.005)
        await world.tracker.save_steam_profile("")
        await world.tracker.save_steam_profile(ONE)
        world.igdb.gate.set()
        await world.settle()

    run(scenario())
    assert set(world.outcomes().values()) == {"added"} and len(world.steam.asked) == 2
    assert world.texts() == [f"🎮 Вишлист Steam подключён: добавил {len(world.titles())} игры в «Хочу поиграть»"]


# --- the first polls ---


def test_the_first_polls_are_spread_a_minute_apart_and_never_before_half_of_the_interval(world):
    numbers = range(1000, 1220)
    for number in numbers:
        world.igdb.put(number)

    run(world.read(*numbers))

    with world.factory() as session:
        times = list(session.scalars(select(SourceSnapshot.next_check_at).order_by(SourceSnapshot.title_id)))
    assert times[0] == NAIVE + INTERVAL_QUIET - timedelta(minutes=1)
    assert [a - b for a, b in zip(times, times[1:])] == [timedelta(minutes=1)] * 219  # across the packs too


def test_half_of_the_interval_is_the_limit_and_an_add_by_hand_is_not_moved(world):
    async def scenario():
        await world.tracker.add_title(TitleKind.GAME, "910")
        with world.factory() as session:
            world.tracker._titles.store(session, TitleKind.GAME, game(1), timedelta(days=30))
            session.commit()

    run(scenario())
    with world.factory() as session:
        by_hand, moved = session.scalars(select(SourceSnapshot.next_check_at).order_by(SourceSnapshot.title_id))
    assert by_hand == NAIVE + INTERVAL_QUIET and moved == NAIVE + INTERVAL_QUIET / 2
    assert INTERVAL_WAITING < INTERVAL_QUIET


# --- deleted and added by hand (4.5) ---


@pytest.mark.parametrize("gone", [False, True])
def test_a_deleted_game_never_comes_back_whether_it_left_the_wishlist_or_not(world, gone):
    async def scenario():
        await world.read(10, 20)
        if gone:
            await world.read(20)
        await world.tracker.delete_title(world.titles()["Game 910"])
        assert world.outcomes()["10"] == "declined"
        await world.read(20)
        await world.read(10, 20)
        world.clock.now += WEEK
        await world.press()

    run(scenario())
    assert list(world.titles()) == ["Game 920"] and len(world.texts()) == 1 and len(world.igdb.asked) == 1


def test_every_number_of_a_deleted_game_is_declined_by_its_igdb_or_its_steam_number(world):
    both = game(1, steam_id="20")
    world.igdb.put(10, both)

    async def scenario():
        await world.read(10)
        world.igdb.fails[1] = DOWN  # 20 is seen and not looked up: only its Steam number is known
        await world.read(10, 20, 30)
        await world.tracker.delete_title(world.titles()["Game 1"])

    run(scenario())
    assert world.outcomes() == {"10": "declined", "20": "declined", "30": None}


@pytest.mark.parametrize("state", [{}, {"steam_id": 7}, [], {"releases": "garbage"}])
def test_a_spoiled_state_does_not_keep_a_game_from_being_deleted(world, state):
    async def scenario():
        await world.read(10)
        with world.factory() as session:
            session.scalar(select(SourceSnapshot)).state = state
            session.commit()
        await world.tracker.delete_title(world.titles()["Game 910"])

    run(scenario())
    assert world.titles() == {} and world.outcomes() == {"10": "declined"}


@pytest.mark.parametrize("by_hand", ["add_title", "follow"])
def test_a_deleted_game_added_by_hand_is_followed_again(world, by_hand, monkeypatch):
    monkeypatch.setattr(world.tracker._titles.pollers, "follows", lambda kind: True)

    async def scenario():
        await world.read(10)
        await world.tracker.delete_title(world.titles()["Game 910"])
        await getattr(world.tracker, by_hand)(TitleKind.GAME, "910")
        assert world.outcomes() == {"10": "listed"}
        await world.press()

    run(scenario())
    assert list(world.titles()) == ["Game 910"] and len(world.texts()) == 1


def test_a_refused_deletion_or_a_failed_add_leaves_the_rows_as_they_were(world, monkeypatch):
    async def scenario():
        await world.read(10)
        title_id = world.titles()["Game 910"]
        with monkeypatch.context() as patched:
            patched.setattr("app.tracker.titles.delete", lambda table: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                await world.tracker.delete_title(title_id)
        assert world.outcomes() == {"10": "added"}
        await world.tracker.delete_title(title_id)
        with monkeypatch.context() as patched:
            patched.setattr("app.tracker.titles.storage.refresh_status", lambda *args: 1 / 0)
            with pytest.raises(ZeroDivisionError):
                await world.tracker.add_title(TitleKind.GAME, "910")

    run(scenario())
    assert world.outcomes() == {"10": "declined"} and world.titles() == {}


def test_a_game_added_by_hand_during_the_check_is_listed_and_one_deleted_during_it_stays_deleted(world):
    async def scenario():
        world.igdb.gate = asyncio.Event()
        deleted = await world.tracker.add_title(TitleKind.GAME, "920")
        world.steam.answers[ONE] = wishes(10, 20, 30)
        await world.tracker.save_steam_profile(ONE)
        while not world.igdb.asked:
            await asyncio.sleep(0.005)
        await world.tracker.add_title(TitleKind.GAME, "910")
        await world.tracker.delete_title(deleted.title_id)
        world.igdb.gate.set()
        await world.settle()

    run(scenario())
    assert list(world.titles()) == ["Game 910", "Game 930"]
    assert world.outcomes() == {"10": "listed", "20": "declined", "30": "added"}
    assert world.texts() == [
        "🎮 Вишлист Steam подключён: добавил 1 игру в «Хочу поиграть», 1 уже была в трекере, 1 не вернул: вы её удаляли"
    ]


def test_a_game_deleted_before_its_message_takes_it_out_of_the_queue(world):
    async def scenario():
        await world.read(10)
        await world.tracker.summary_now()
        await world.read(10, 20)
        await world.tracker.delete_title(world.titles()["Game 920"])
        await world.tracker.deliver_pending(force=True)

    run(scenario())
    assert len(world.sender.sent) == 1 and world.outcomes()["20"] == "declined"


def test_a_profile_set_again_is_a_new_connection_that_brings_back_no_deleted_game(world):
    async def scenario():
        await world.read(10, 20)
        await world.tracker.delete_title(world.titles()["Game 910"])
        await world.save("")
        await world.save(ONE)

    run(scenario())
    assert list(world.titles()) == ["Game 920"]
    assert world.texts()[1] == "🎮 Вишлист Steam подключён: 1 уже была в трекере, 1 не вернул: вы её удаляли"


def test_a_deleted_game_of_an_old_profile_that_is_not_in_the_new_wishlist_is_not_counted(world):
    async def scenario():
        await world.read(10, 20)
        await world.tracker.delete_title(world.titles()["Game 910"])
        await world.save(TWO)

    run(scenario())
    assert world.texts()[1] == "🎮 Вишлист Steam подключён: добавил 1 игру в «Хочу поиграть»"


def test_a_title_of_another_kind_marks_nothing(world):
    with world.factory() as session:
        session.add(Title(
            id=1, kind=TitleKind.MOVIE, name="Film", original_name="Film", genres=[], status=TitleStatus.WANT, tracking_enabled=True,
            added_at=NAIVE, status_changed_at=NAIVE,
        ))
        session.commit()

    async def scenario():
        await world.read(10)
        await world.tracker.delete_title(1)

    run(scenario())
    assert world.outcomes() == {"10": "added"}


# --- the messages ---


@pytest.mark.parametrize("count, added, listed, declined", [
    (1, "добавил 1 игру", "1 уже была в трекере", "1 не вернул: вы её удаляли"),
    (2, "добавил 2 игры", "2 уже были в трекере", "2 не вернул: вы их удаляли"),
    (5, "добавил 5 игр", "5 уже были в трекере", "5 не вернул: вы их удаляли"),
    (11, "добавил 11 игр", "11 уже были в трекере", "11 не вернул: вы их удаляли"),
    (21, "добавил 21 игру", "21 уже была в трекере", "21 не вернул: вы их удаляли"),
])
def test_the_parts_of_the_connection(count, added, listed, declined):
    head = "🎮 Вишлист Steam подключён: "
    assert connected_text(count, 0, 0, []) == f"{head}{added} в «Хочу поиграть»"
    assert connected_text(0, count, 0, []) == head + listed
    assert connected_text(0, 0, count, []) == head + declined
    assert connected_text(count, count, count, ["«A»"]) == (
        f"{head}{added} в «Хочу поиграть», {listed}, {declined}, не нашёл 1: «A»"
    )


def test_the_names_of_the_games_not_found():
    names = [f"«{n}»" for n in range(1, 22)]
    ten = ", ".join(names[:10])
    tail = "Буду искать раз в неделю и добавлю, когда найду"

    assert missed_text(["«Tiny Farm»"]) == f"🎮 В вишлисте Steam появилась «Tiny Farm», но в IGDB её пока нет. {tail}"
    for count, shown in ((2, "«1», «2»"), (5, ", ".join(names[:5])), (10, ten), (11, f"{ten} и ещё 1"), (21, f"{ten} и ещё 11")):
        assert missed_text(names[:count]) == f"🎮 В вишлисте Steam появились игры, которых пока нет в IGDB: {shown}. {tail}"
        assert connected_text(0, 0, 0, names[:count]).endswith(f"не нашёл {count}: {shown}")


def test_a_game_without_a_name_and_one_with_a_very_long_one():
    assert shown_name(None, "730") == "игра № 730"
    assert len(shown_name("я" * 500, "1")) == 102 and shown_name("я" * 500, "1").endswith("…»")
    assert len(missed_text([shown_name("я" * 500, "1")] * 30)) < 4096


def test_an_empty_wishlist_is_connected_at_once_and_its_first_game_is_new(world):
    async def scenario():
        await world.read()
        await world.read(10)

    run(scenario())
    assert world.texts() == [
        "🎮 Вишлист Steam подключён, пока он пуст. Игры, которые вы в него положите, добавлю сам", added_text("Game 910")
    ]


def test_a_hidden_wishlist_says_nothing(world):
    world.steam.answers[ONE] = None

    run(world.save(ONE))

    assert world.texts() == [] and world.state().connected_at is None


def test_the_messages_keep_the_delivery_rules_and_are_lines_of_a_summary(world):
    """A work day, 14:05: they wait for 15:00."""
    async def scenario():
        await world.tracker.set_delivery_rules(workdays=[6, 0, 1, 2, 3], summary_at="15:00")
        await world.read(10)
        await world.tracker.deliver_pending()
        assert world.sender.sent == []
        world.clock.now += timedelta(hours=1)
        await world.tracker.deliver_pending()

    run(scenario())
    (summary,) = world.sender.sent
    assert summary.startswith("📋 Сводка") and "Вишлист Steam подключён: добавил 1 игру" in summary


def test_the_feed_does_not_show_them(world):
    async def scenario():
        await world.read(10)
        await world.read(10, 20)
        return await world.tracker.feed()

    feed = run(scenario())
    with world.factory() as session:
        assert session.scalar(select(func.count()).where(Event.type == wishlist_events.ADDED)) == 1
    assert not feed.recent


def test_the_events_do_not_name_the_profile(world):
    run(world.read(10))

    with world.factory() as session:
        event = session.scalar(select(Event))
    assert ONE not in event.dedup_key and ONE not in str(event.payload)


def test_a_mark_without_numbers_touches_nothing(world):
    run(world.read(10))

    with world.factory() as session:
        wishlist_store.mark(session, "declined", None, None)
        session.commit()
    assert world.outcomes() == {"10": "added"}
