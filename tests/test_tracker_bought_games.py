"""What a purchase found in the Steam library ends (ticket 6.7.03, spec 4.3 and 5 of stage 6.7): a queued discount,
bundle and page go, a queued release stays, a price check waiting for Steam queues nothing; a refund makes the game an
ordinary one with a silent first check."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.tracker import price_events
from app.tracker.models import DeliveryItem, Event, PriceRecord, SourceSnapshot, TitleKind
from test_tracker_steam_events import Looks, discounted
from wishlist_fakes import ONE, FakeLibrary, World, game

PC = 6  # the IGDB number of ПК
APP = "10"


def run(coroutine):
    return asyncio.run(coroutine)


class HeldLooks(Looks):
    """`gate` holds an answer back; `during` is what happens while Steam is answering."""

    def __init__(self):
        super().__init__()
        self.during = None

    async def price_looks(self, appids, country):
        if self.during is not None:
            await self.during()
        return await super().price_looks(appids, country)


@pytest.fixture
def steam():
    return HeldLooks()


@pytest.fixture
def world(steam):
    w = World(library=FakeLibrary(), prices=steam)
    w.igdb.put(APP, game("801", "Hades", steam_id=APP, platforms=(PC,)))
    w.library.answers[ONE] = frozenset()
    return w


@pytest.fixture
def title_id(world):
    number = run(world.tracker.add_title(TitleKind.GAME, "801")).title_id
    run(world.save(ONE))
    run(world.tracker.poll_due())  # the reference point
    return number


def buy(w, *numbers):
    w.library.answers[ONE] = frozenset(numbers)
    run(w.press())


def check(w):
    w.clock.now += timedelta(hours=7)
    run(w.tracker.poll_due())


def snapshot(w, title_id):
    with w.factory() as session:
        query = select(SourceSnapshot).where(SourceSnapshot.title_id == title_id, SourceSnapshot.source == "steam")
        return session.scalar(query)


def queued(w, title_id) -> list[str]:
    """The types of the undelivered events of the title."""
    with w.factory() as session:
        query = select(Event.type).join(DeliveryItem, DeliveryItem.event_id == Event.id)
        return sorted(session.scalars(query.where(Event.title_id == title_id)))


def history(w) -> int:
    with w.factory() as session:
        return len(session.scalars(select(PriceRecord)).all())


def test_a_purchase_found_takes_the_steam_messages_out_and_leaves_the_release(world, title_id):
    for number, kind in enumerate((price_events.DISCOUNT, price_events.BUNDLE, price_events.STEAM_PAGE, "game_release")):
        run(world.tracker.record_event(kind, {"text": kind}, f"game:1:{number}", title_id=title_id))
    records = history(world)

    buy(world, APP)

    assert snapshot(world, title_id) is None
    assert queued(world, title_id) == ["game_release"]
    assert history(world) == records > 0


def test_an_unchanged_library_ends_nothing(world, title_id):
    buy(world, "999")
    run(world.tracker.record_event(price_events.DISCOUNT, {"text": "−30 %"}, "game:1:d", title_id=title_id))

    buy(world, "999")

    assert queued(world, title_id) == [price_events.DISCOUNT] and snapshot(world, title_id) is not None


def test_a_price_check_waiting_for_steam_queues_nothing(world, title_id, steam):
    steam.looks[APP] = discounted(ends_at=None)

    async def bought_meanwhile():
        steam.during = None
        world.library.answers[ONE] = frozenset({APP})
        await world.press()

    steam.during = bought_meanwhile
    check(world)

    assert steam.during is None and world.bought() == {APP}
    assert queued(world, title_id) == [] and snapshot(world, title_id) is None


def test_a_refund_makes_an_ordinary_game_with_a_silent_first_check(world, title_id, steam):
    buy(world, APP)
    check(world)
    assert snapshot(world, title_id) is None
    steam.looks[APP] = discounted(ends_at=None)

    buy(world)
    check(world)

    assert snapshot(world, title_id) is not None and queued(world, title_id) == []


def test_no_message_of_the_page_in_steam_for_a_bought_game(world, steam):
    world.igdb.put("20", game("802", "Silksong", platforms=(PC,)))
    number = run(world.tracker.add_title(TitleKind.GAME, "802")).title_id
    run(world.save(ONE))
    buy(world, "20")
    assert world.bought() == {"20"}
    world.igdb.put("20", game("802", "Silksong", steam_id="20", platforms=(PC,)))
    world.clock.now += timedelta(days=60)

    run(world.tracker.poll_due())

    assert price_events.STEAM_PAGE not in queued(world, number) and snapshot(world, number) is None
