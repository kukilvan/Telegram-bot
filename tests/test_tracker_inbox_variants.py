"""The variants of an inbox item in the core (spec 5 of 9.2b) on the saved answers: the stored variant and an old stored
offer, the heading and the two lines of a variant, `add_offer` (added, in the list, the failures, a record the source
lost, a dead number, an item removed meanwhile), `end_inbox_item` both ways, the 12 hours and a new post with an added
variant, KI-87, «in the list» read each time the list is read."""

import asyncio
from datetime import date, timedelta

import pytest

from app.tracker.core import INBOX_REASONS, IncomingMessage, InboxOutcome, InboxReason, InboxState, UnknownInboxItem
from app.tracker.models import GamePlatformRecord, InboxRecord, TitleKind
from app.tracker.offer_cards import CORRECTED, IN_POST, OF_NAME, Offer, list_heading, variant_text
from app.tracker.offers import OfferSearch
from app.tracker.release_dates import NOT_ANNOUNCED, ReleaseDate
from inbox_fakes import NOW, Clients, samples, tracker_on

GAME, ANIME = TitleKind.GAME, TitleKind.ANIME
TODAY = date(2026, 11, 5)
STEAM_ELDEN_RING = "https://store.steampowered.com/app/1245620/"
# sample 5: Phantom Blade Zero, Black Myth: Wukong, Elden Ring
PHANTOM, WUKONG, ELDEN = "250618", "136879", "119133"


def run(coro):
    return asyncio.run(coro)


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clients():
    return Clients()


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def tracker(clients, clock):
    return tracker_on(clients, clock=clock)


def take(tracker, text, links=()):
    return run(tracker.take_in(IncomingMessage(text=text, forwarded=True, links=links))).item_id


def listed(tracker, text=None):
    """An item of sample 5 with its three variants waiting."""
    item = take(tracker, text or samples()[5])
    reply = run(tracker.answer_kind(item, GAME))
    assert [row.number for row in reply.variants.rows] == [0, 1, 2]
    return item


def stored(tracker, item_id):
    with tracker.session_factory() as session:
        item = session.get(InboxRecord, item_id)
        return None if item is None else [Offer.read(raw) for raw in item.offers]


def entry(tracker, item_id):
    return run(tracker.inbox_item(item_id))


# --- the stored variant ----------------------------------------------------------------------------------


def offer(**fields):
    base = dict(kind=GAME, external_id="1", name="The Wolf Among Us Remastered", original_name="The Wolf Among Us Remastered",
                released=ReleaseDate.of_day(date(2026, 10, 29)), details="ПК, PS5, Xbox Series X|S", poster=None)
    return Offer(**{**base, **fields})


def test_a_variant_is_stored_and_read_back_the_same_without_heading_and_shown():
    kept = offer(poster="https://images.igdb.com/x.jpg", corrected=True, expansion=True, weak=True, added=True)

    assert Offer.read(kept.stored()) == kept
    assert {"heading", "shown"}.isdisjoint(kept.stored())
    assert kept.stored()["added"] and kept.stored()["corrected"]


def test_an_old_stored_offer_reads_its_heading_as_corrected_and_the_rest_as_absent():
    old = {"kind": "game", "external_id": "1", "name": "Игра", "original_name": "", "released": "2026",
           "details": None, "poster": None, "heading": "Это оно?", "shown": True}

    read = Offer.read(old)
    assert (read.corrected, read.added, read.expansion, read.weak) == (False, False, False, False)
    assert Offer.read({**old, "heading": CORRECTED}).corrected


# --- the heading and the lines (6.2) ---------------------------------------------------------------------


def test_the_heading_of_a_post_a_name_message_and_a_corrected_typo():
    assert list_heading([offer(), offer(corrected=True)], name_message=False) == IN_POST == "Нашёл в посте:"
    assert list_heading([offer()], name_message=True) == OF_NAME == "Нашёл:"
    assert list_heading([offer(corrected=True)], name_message=True) == CORRECTED


def test_the_two_lines_of_a_variant_in_each_state():
    assert variant_text(offer(), TODAY, in_list=False) == "🎮 The Wolf Among Us Remastered\n2026 · ПК, PS5, Xbox Series X|S"
    assert variant_text(offer(), TODAY, in_list=True).endswith("Xbox Series X|S · уже в списке")
    assert variant_text(offer(added=True), TODAY, in_list=True).endswith("Xbox Series X|S · ✅ добавлено")
    assert variant_text(offer(expansion=True, released=NOT_ANNOUNCED, details=None), TODAY, in_list=False) == (
        "🎮 The Wolf Among Us Remastered\nдополнение · дата не объявлена"
    )


def test_the_original_name_follows_in_brackets_only_when_its_key_differs():
    anime = offer(kind=ANIME, name="Клэйфейс", original_name="Clayface", released=ReleaseDate(2026), details=None)

    assert variant_text(anime, TODAY, in_list=False) == "🎌 Клэйфейс (Clayface)\nвыйдет в 2026"
    assert variant_text(offer(name="Control Resonant", original_name="Control: Resonant"), TODAY, False).startswith(
        "🎮 Control Resonant\n"
    )


# --- an add ------------------------------------------------------------------------------------------------


def test_an_add_gives_the_title_and_the_list_and_the_item_stays_waiting(tracker):
    item = listed(tracker)

    reply = run(tracker.add_offer(item, 0))

    assert reply.outcome == InboxOutcome.ADDED and reply.variants.any_added
    first = reply.variants.rows[0]
    assert (first.added, first.in_list, first.title_id) == (True, True, reply.title_id)
    assert first.text.endswith(" · ✅ добавлено")
    assert [o.added for o in stored(tracker, item)] == [True, False, False]
    assert entry(tracker, item).state == InboxState.WAITING
    with tracker.session_factory() as session:  # added as on the web: «играю здесь» on «Мои платформы»
        marks = {r.platform: r.playing for r in session.query(GamePlatformRecord).filter_by(title_id=reply.title_id)}
    assert marks == {"pc": True, "ps5": True}


def test_several_variants_can_be_added_from_one_item(tracker):
    item = listed(tracker)

    run(tracker.add_offer(item, 0))
    reply = run(tracker.add_offer(item, 2))

    assert [row.added for row in reply.variants.rows] == [True, False, True]


def test_a_title_added_meanwhile_is_in_list_and_the_variant_is_marked_added(tracker):
    item = listed(tracker)
    added = run(tracker.add_title(GAME, WUKONG))

    reply = run(tracker.add_offer(item, 1))

    assert (reply.outcome, reply.title_id) == (InboxOutcome.IN_LIST, added.title_id)
    assert reply.variants.rows[1].added and stored(tracker, item)[1].added


def test_an_add_is_idempotent(tracker):
    item = listed(tracker)
    first = run(tracker.add_offer(item, 0))

    again = run(tracker.add_offer(item, 0))

    assert (again.outcome, again.title_id) == (InboxOutcome.IN_LIST, first.title_id)
    assert [o.added for o in stored(tracker, item)] == [True, False, False]


def test_a_failing_source_keeps_the_item_and_adds_nothing(tracker, clients):
    item = listed(tracker)
    clients.igdb.fail_from = 1

    reply = run(tracker.add_offer(item, 0))

    assert (reply.outcome, reply.kind, reply.variants) == (InboxOutcome.ADD_FAILED, GAME, None)
    assert not any(o.added for o in stored(tracker, item))


def test_a_record_the_source_lost_says_so(tracker, clients):
    item = listed(tracker)
    for key in [k for k in clients.igdb.answers if k.startswith("game:")]:  # the record is gone: adding finds nothing
        clients.igdb.answers[key] = [r for r in clients.igdb.answers[key] if str(r.get("id")) != PHANTOM]

    reply = run(tracker.add_offer(item, 0))

    assert (reply.outcome, reply.kind) == (InboxOutcome.GONE_FROM_SOURCE, GAME)
    assert entry(tracker, item).state == InboxState.WAITING


def test_a_number_the_item_does_not_have_is_dead_and_a_gone_item_unknown(tracker):
    item = listed(tracker)

    assert run(tracker.add_offer(item, 3)).outcome == InboxOutcome.DEAD
    run(tracker.forget_inbox_item(item))
    with pytest.raises(UnknownInboxItem):
        run(tracker.add_offer(item, 0))


def test_an_item_removed_during_the_add_still_gets_the_title_without_a_list(tracker, monkeypatch):
    item = listed(tracker)
    real = tracker._titles.add_title

    async def removed_meanwhile(kind, external_id):
        await tracker.forget_inbox_item(item)  # «Убрать» on the web while the source answers
        return await real(kind, external_id)

    monkeypatch.setattr(tracker._titles, "add_title", removed_meanwhile)

    reply = run(tracker.add_offer(item, 0))

    assert (reply.outcome, reply.variants) == (InboxOutcome.ADDED, None) and reply.title_id is not None


# --- the end -----------------------------------------------------------------------------------------------


def test_done_deletes_an_item_with_added_variants_and_counts_them(tracker):
    item = listed(tracker)
    run(tracker.add_offer(item, 0))
    run(tracker.add_offer(item, 1))

    reply = run(tracker.end_inbox_item(item))

    assert (reply.outcome, reply.count) == (InboxOutcome.DONE, 2)
    assert entry(tracker, item) is None


def test_nothing_chosen_moves_the_item_to_the_inbox_with_its_reason(tracker, clock):
    item = listed(tracker)

    reply = run(tracker.end_inbox_item(item))

    assert reply.outcome == InboxOutcome.NOT_CHOSEN
    kept = entry(tracker, item)
    assert (kept.state, kept.reason, kept.moved_at) == (InboxState.INBOX, InboxReason.NOT_CHOSEN, NOW.replace(tzinfo=None))
    assert INBOX_REASONS[InboxReason.NOT_CHOSEN] == "не выбрано"
    assert len(kept.variants) == 3  # the tab shows them


def test_nothing_chosen_on_an_item_in_the_inbox_only_changes_its_reason(tracker, clock):
    item = listed(tracker)
    take(tracker, "Второй пост")  # moves the first one to «Входящие» «без ответа»
    clock.now = NOW + timedelta(minutes=5)

    run(tracker.end_inbox_item(item))

    kept = entry(tracker, item)
    assert (kept.reason, kept.moved_at) == (InboxReason.NOT_CHOSEN, NOW.replace(tzinfo=None))


def test_the_end_of_a_gone_item_is_unknown(tracker):
    with pytest.raises(UnknownInboxItem):
        run(tracker.end_inbox_item(9))


# --- the 12 hours and a new post (5.4) -------------------------------------------------------------------


def test_the_12_hours_delete_a_waiting_item_with_an_added_variant_and_move_one_without(tracker, clock):
    added = listed(tracker)
    other = take(tracker, "Пост без ответа")  # moves the first one to «Входящие»
    run(tracker.add_offer(added, 0))
    with tracker.session_factory() as session:  # two waiting items, as items left from before may be
        session.get(InboxRecord, added).state = InboxState.WAITING
        session.commit()
    clock.now = NOW + timedelta(hours=12)

    assert run(tracker.expire_inbox()) == 2
    assert entry(tracker, added) is None
    assert (entry(tracker, other).state, entry(tracker, other).reason) == (InboxState.INBOX, InboxReason.NO_ANSWER)


def test_the_12_hours_delete_an_item_with_an_added_variant_silently(tracker, clock):
    item = listed(tracker)
    run(tracker.add_offer(item, 0))
    clock.now = NOW + timedelta(hours=12)

    assert run(tracker.expire_inbox()) == 1
    assert entry(tracker, item) is None


def test_the_12_hours_move_an_item_without_an_added_variant(tracker, clock):
    item = listed(tracker)
    clock.now = NOW + timedelta(hours=12)

    run(tracker.expire_inbox())

    assert (entry(tracker, item).state, entry(tracker, item).reason) == (InboxState.INBOX, InboxReason.NO_ANSWER)


def test_a_new_post_deletes_a_waiting_item_with_an_added_variant_and_does_not_count_it(tracker, clock):
    item = listed(tracker)
    run(tracker.add_offer(item, 0))
    clock.now = NOW + timedelta(minutes=1)

    result = run(tracker.take_in(IncomingMessage(text="Следующий пост", forwarded=True)))

    assert result.moved == 0 and entry(tracker, item) is None


def test_a_new_post_moves_a_waiting_item_without_an_added_variant(tracker, clock):
    item = listed(tracker)
    clock.now = NOW + timedelta(minutes=1)

    result = run(tracker.take_in(IncomingMessage(text="Следующий пост", forwarded=True)))

    assert result.moved == 1 and entry(tracker, item).reason == InboxReason.NO_ANSWER


def test_an_item_in_the_inbox_with_an_added_variant_stays_there(tracker, clock):
    item = listed(tracker)
    take(tracker, "Второй пост")
    run(tracker.add_offer(item, 0))
    clock.now = NOW + timedelta(hours=13)
    take(tracker, "Третий пост")

    run(tracker.expire_inbox())

    assert entry(tracker, item).state == InboxState.INBOX


# --- KI-87 and «in the list» -------------------------------------------------------------------------------


def test_the_end_of_the_pause_says_nothing_of_an_item_a_new_post_moved_during_the_lookups(tracker, monkeypatch):
    item = take(tracker, f"Смотрите {STEAM_ELDEN_RING}", links=(STEAM_ELDEN_RING,))
    real = OfferSearch.by_links

    async def a_post_meanwhile(self, *args, **kwargs):
        found = await real(self, *args, **kwargs)
        await tracker.take_in(IncomingMessage(text="Другой пост", forwarded=True))
        return found

    monkeypatch.setattr(OfferSearch, "by_links", a_post_meanwhile)

    reply = run(tracker.inbox_pause_over(item))

    assert reply.outcome == InboxOutcome.NOTHING
    assert [o.external_id for o in stored(tracker, item)] == [ELDEN]  # the tab shows them
    assert entry(tracker, item).state == InboxState.INBOX


def test_the_end_of_the_pause_gives_the_list_of_a_link(tracker):
    item = take(tracker, f"Смотрите {STEAM_ELDEN_RING}", links=(STEAM_ELDEN_RING,))

    reply = run(tracker.inbox_pause_over(item))

    assert reply.outcome == InboxOutcome.VARIANTS and reply.variants.heading == IN_POST
    assert reply.variants.rows[0].text.startswith("🎮 Elden Ring\n")


def test_in_the_list_is_read_each_time_the_item_is_read(tracker):
    item = listed(tracker)
    assert not any(row.in_list for row in entry(tracker, item).variants)

    added = run(tracker.add_title(GAME, ELDEN))  # on the web

    row = entry(tracker, item).variants[2]
    assert (row.in_list, row.added, row.title_id) == (True, False, added.title_id)
    assert row.text.endswith(" · уже в списке")


def test_the_items_of_the_tab_carry_their_variants(tracker):
    item = listed(tracker)
    run(tracker.end_inbox_item(item))
    run(tracker.add_title(GAME, PHANTOM))

    [kept] = run(tracker.inbox_items())

    assert [row.in_list for row in kept.variants] == [True, False, False]
    assert kept.tz is not None and kept.variants[0].poster


def test_an_item_with_every_title_in_the_list_still_shows_its_list(tracker):
    for number in (PHANTOM, WUKONG, ELDEN):
        run(tracker.add_title(GAME, number))
    item = take(tracker, samples()[5])

    reply = run(tracker.answer_kind(item, GAME))

    assert reply.outcome == InboxOutcome.VARIANTS and all(row.in_list for row in reply.variants.rows)
    assert not reply.variants.any_added
    assert run(tracker.end_inbox_item(item)).outcome == InboxOutcome.NOT_CHOSEN


# --- review 9.2b -------------------------------------------------------------------------------------------


def test_a_second_analysis_keeps_the_list_a_variant_was_added_from(tracker):
    item = listed(tracker)
    run(tracker.add_offer(item, 1))

    reply = run(tracker.answer_kind(item, GAME))  # two kind presses at once: the second one ends after the add

    assert [o.added for o in stored(tracker, item)] == [False, True, False]
    assert reply.outcome == InboxOutcome.VARIANTS and reply.variants.any_added
    assert run(tracker.end_inbox_item(item)).outcome == InboxOutcome.DONE


def test_an_add_marks_its_record_even_when_the_list_was_stored_again_meanwhile(tracker, monkeypatch):
    item = listed(tracker)
    real = tracker._titles.add_title

    def reversed_list():
        with tracker._inbox.ctx.write_session() as session:
            record = session.get(InboxRecord, item)
            record.offers = list(reversed(record.offers))
            session.commit()

    async def stored_again_meanwhile(kind, external_id):
        await asyncio.to_thread(reversed_list)  # a second analysis stored its list while the source answered
        return await real(kind, external_id)

    monkeypatch.setattr(tracker._titles, "add_title", stored_again_meanwhile)

    run(tracker.add_offer(item, 0))  # the first variant: Phantom Blade Zero

    assert [(o.external_id, o.added) for o in stored(tracker, item)] == [(ELDEN, False), (WUKONG, False), (PHANTOM, True)]
