"""Closing an inbox item and the choice memory in the core (spec 9.2c · 6, sections 6 and 7) on the saved answers: every
ending with its row (`ending`, `chosen`, what the item had), a removed item gone for each reader, `restore_inbox_item`
within the hour and after it, the deletion an hour later, the cap of the rows, the export."""

import asyncio
import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.tracker import inbox_choices
from app.tracker.candidates import candidates
from app.tracker.context import naive_utc
from app.tracker.core import IncomingMessage, InboxEnding, InboxOutcome, InboxReason, InboxState, UnknownInboxItem
from app.tracker.models import InboxChoice, InboxRecord, TitleKind
from inbox_fakes import NOW, Clients, samples, tracker_on

GAME = TitleKind.GAME
# sample 5: Phantom Blade Zero, Black Myth: Wukong, Elden Ring
PHANTOM, WUKONG, ELDEN = "250618", "136879", "119133"


def run(coro):
    return asyncio.run(coro)


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now

    def after(self, **delta):
        self.now += timedelta(**delta)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def tracker(clock):
    return tracker_on(Clients(), clock=clock)


def take(tracker, text, **fields):
    return run(tracker.take_in(IncomingMessage(text=text, **{"forwarded": True, **fields}))).item_id


def listed(tracker):
    """Sample 5 waiting with its three variants."""
    item = take(tracker, samples()[5], bold=("Phantom Blade Zero",), links=("https://example.com",),
                post_url="https://t.me/games/5")
    reply = run(tracker.answer_kind(item, GAME))
    assert len(reply.variants.rows) == 3
    return item


def in_the_tab(tracker):
    item = listed(tracker)
    run(tracker.end_inbox_item(item))
    assert entry(tracker, item).state == InboxState.INBOX
    return item


def entry(tracker, item):
    return run(tracker.inbox_item(item))


def rows(tracker):
    with tracker.session_factory() as session:
        return list(session.scalars(select(InboxChoice).order_by(InboxChoice.item_id)))


def ends(tracker):
    """Each row: the item, the ending, the chosen titles as (id, from, query)."""
    return [(r.item_id, r.ending, [(c["external_id"], c["from"], c["query"]) for c in r.chosen]) for r in rows(tracker)]


def record(tracker, item):
    with tracker.session_factory() as session:
        return session.get(InboxRecord, item)


def game(tracker, external_id=ELDEN):
    return run(tracker.add_title(GAME, external_id)).title_id


# --- what a row holds -------------------------------------------------------------------------------------------


def test_the_row_has_the_post_the_candidates_the_variants_and_the_chosen_title(tracker):
    item = in_the_tab(tracker)
    run(tracker.add_offer(item, 1))
    before = record(tracker, item)

    run(tracker.forget_inbox_item(item))

    row, = rows(tracker)
    assert (row.item_id, row.closed_at, row.ending, row.kind) == (item, naive_utc(NOW), InboxEnding.ADDED, GAME)
    assert (row.text, row.bold, row.links) == (samples()[5], ["Phantom Blade Zero"], ["https://example.com"])
    assert row.forwarded is True and row.post_url == "https://t.me/games/5"
    found = candidates(before.text, bold=tuple(before.bold), links=tuple(before.links), forwarded=True)
    assert row.candidates == [{"name": one.name, "weight": one.weight, "strong": one.strong} for one in found]
    assert len(found) > 1 and row.offers == before.offers
    assert row.chosen == [{
        "kind": "game", "external_id": WUKONG, "name": "Black Myth: Wukong", "original_name": "Black Myth: Wukong",
        "from": "variant", "query": "",
    }]


def test_a_closed_item_is_removed_with_the_moment_and_keeps_its_reason(tracker):
    item = in_the_tab(tracker)

    run(tracker.forget_inbox_item(item))

    kept = record(tracker, item)
    assert (kept.state, kept.closed_at, kept.reason) == (InboxState.REMOVED, naive_utc(NOW), InboxReason.NOT_CHOSEN)


# --- the endings (6.1) --------------------------------------------------------------------------------------------


def test_remove_without_an_add_chose_nothing(tracker):
    item = in_the_tab(tracker)

    assert run(tracker.forget_inbox_item(item)) is True
    assert ends(tracker) == [(item, InboxEnding.REMOVED, [])]


def test_not_saving_in_the_bot_has_its_own_ending(tracker):
    item = take(tracker, "Пост")

    run(tracker.forget_inbox_item(item, InboxEnding.NOT_SAVED))

    assert ends(tracker) == [(item, InboxEnding.NOT_SAVED, [])] and rows(tracker)[0].kind is None


def test_done_in_the_bot_chose_the_variants_added(tracker):
    item = listed(tracker)
    run(tracker.add_offer(item, 0))
    run(tracker.add_offer(item, 2))

    reply = run(tracker.end_inbox_item(item))

    assert (reply.outcome, reply.count) == (InboxOutcome.DONE, 2) and entry(tracker, item) is None
    assert ends(tracker) == [(item, InboxEnding.ADDED, [(PHANTOM, "variant", ""), (ELDEN, "variant", "")])]


def test_a_title_taken_back_is_no_choice(tracker):
    item = in_the_tab(tracker)
    taken_back = run(tracker.add_offer(item, 0)).title_id
    run(tracker.add_offer(item, 1))
    run(tracker.delete_title(taken_back))

    run(tracker.forget_inbox_item(item))

    assert ends(tracker) == [(item, InboxEnding.ADDED, [(WUKONG, "variant", "")])]


def test_done_with_every_title_taken_back_is_as_good_as_remove(tracker):
    item = listed(tracker)
    run(tracker.delete_title(run(tracker.add_offer(item, 0)).title_id))

    run(tracker.end_inbox_item(item))

    assert ends(tracker) == [(item, InboxEnding.REMOVED, [])]


def test_a_title_added_in_the_search_closes_the_item_with_its_query(tracker):
    item = in_the_tab(tracker)
    run(tracker.add_offer(item, 1))

    run(tracker.resolve_inbox(item, game(tracker), "элден ринг"))

    assert ends(tracker) == [(item, InboxEnding.ADDED, [(WUKONG, "variant", ""), (ELDEN, "search", "элден ринг")])]
    chosen = rows(tracker)[0].chosen[1]
    assert (chosen["name"], chosen["kind"]) == ("Elden Ring", "game")


def test_this_one_is_an_ending_of_its_own(tracker):
    item = in_the_tab(tracker)

    run(tracker.resolve_inbox(item, game(tracker), "elden", InboxEnding.THIS_ONE))

    assert ends(tracker) == [(item, InboxEnding.THIS_ONE, [(ELDEN, "search", "elden")])]


def test_a_title_gone_meanwhile_closes_the_item_as_remove(tracker):
    item = in_the_tab(tracker)

    run(tracker.resolve_inbox(item, 999, "elden", InboxEnding.THIS_ONE))

    assert ends(tracker) == [(item, InboxEnding.REMOVED, [])] and entry(tracker, item) is None


@pytest.mark.parametrize("stop", ["twelve hours", "a newer post"])
def test_a_waiting_item_with_an_added_variant_is_closed_silently(tracker, clock, stop):
    item = listed(tracker)
    run(tracker.add_offer(item, 0))
    clock.after(hours=12)

    if stop == "twelve hours":
        assert run(tracker.expire_inbox()) == 1
    else:
        take(tracker, "Следующий пост")

    assert ends(tracker) == [(item, InboxEnding.ADDED, [(PHANTOM, "variant", "")])] and entry(tracker, item) is None


def test_an_item_moved_to_the_inbox_is_not_closed(tracker, clock):
    listed(tracker)
    clock.after(hours=12)
    run(tracker.expire_inbox())

    assert rows(tracker) == [] and run(tracker.inbox_count()) == 1


def test_closing_twice_writes_one_row(tracker, clock):
    item = in_the_tab(tracker)
    run(tracker.forget_inbox_item(item))
    clock.after(minutes=1)

    assert run(tracker.forget_inbox_item(item, InboxEnding.NOT_SAVED)) is False
    run(tracker.resolve_inbox(item, game(tracker), "elden"))

    assert ends(tracker) == [(item, InboxEnding.REMOVED, [])] and rows(tracker)[0].closed_at == naive_utc(NOW)


# --- a removed item is gone for everyone ----------------------------------------------------------------------------


def test_no_reader_sees_a_removed_item(tracker):
    item = in_the_tab(tracker)
    run(tracker.forget_inbox_item(item))

    assert entry(tracker, item) is None and run(tracker.inbox_items()) == [] and run(tracker.inbox_count()) == 0
    for press in (
        lambda: tracker.answer_kind(item, GAME), lambda: tracker.add_offer(item, 0), lambda: tracker.end_inbox_item(item),
    ):
        with pytest.raises(UnknownInboxItem):
            run(press())
    assert run(tracker.inbox_pause_over(item)).outcome == InboxOutcome.NOTHING
    assert record(tracker, item).state == InboxState.REMOVED and run(tracker.list_titles()) == []


def test_a_removed_waiting_item_is_not_asked_about_at_the_start_and_does_not_expire_into_the_tab(tracker, clock):
    item = take(tracker, "Пост")
    assert run(tracker.inbox_unanswered()) == [item]
    run(tracker.forget_inbox_item(item, InboxEnding.NOT_SAVED))

    assert run(tracker.inbox_unanswered()) == []
    clock.after(minutes=30)
    assert run(tracker.expire_inbox()) == 0 and run(tracker.inbox_count()) == 0


def test_a_message_does_not_join_a_removed_item(tracker, clock):
    item = take(tracker, "Альбом", media_group_id="a")
    run(tracker.forget_inbox_item(item, InboxEnding.NOT_SAVED))
    clock.after(seconds=1)

    result = run(tracker.take_in(IncomingMessage(text="", media="photo", media_group_id="a", forwarded=True)))

    assert (result.item_id, result.joined, result.moved) == (item + 1, False, 0)
    assert record(tracker, item).text == "Альбом"


def test_an_add_that_ends_after_the_removal_marks_nothing(tracker, monkeypatch):
    item = in_the_tab(tracker)
    real = tracker._titles.add_title

    async def removed_meanwhile(kind, external_id):
        await tracker.forget_inbox_item(item)
        return await real(kind, external_id)

    monkeypatch.setattr(tracker._titles, "add_title", removed_meanwhile)
    reply = run(tracker.add_offer(item, 0))

    assert reply.outcome == InboxOutcome.ADDED and reply.variants is None
    assert not any(offer["added"] for offer in record(tracker, item).offers)


def test_the_export_has_neither_the_removed_item_nor_the_memory(tracker):
    gone = in_the_tab(tracker)
    kept = take(tracker, "Остался")
    run(tracker.forget_inbox_item(gone))

    document = json.loads(run(tracker.export_all()).content)

    assert [item["id"] for item in document["inbox"]] == [kept]
    assert "inbox_choices" not in document and "Phantom Blade Zero" not in json.dumps(document, ensure_ascii=False)


# --- «Вернуть» --------------------------------------------------------------------------------------------------


def test_a_restored_item_is_as_it_was_and_its_row_goes(tracker, clock):
    item = in_the_tab(tracker)
    run(tracker.add_offer(item, 1))
    before = entry(tracker, item)
    run(tracker.forget_inbox_item(item))
    clock.after(minutes=59)

    assert run(tracker.restore_inbox_item(item)) is True

    assert entry(tracker, item) == before and [i.id for i in run(tracker.inbox_items())] == [item]
    assert rows(tracker) == [] and record(tracker, item).closed_at is None


def test_an_item_restored_and_closed_again_has_the_row_of_the_last_end(tracker, clock):
    item = in_the_tab(tracker)
    run(tracker.forget_inbox_item(item))
    run(tracker.restore_inbox_item(item))
    clock.after(minutes=5)
    run(tracker.resolve_inbox(item, game(tracker), "elden"))

    assert ends(tracker) == [(item, InboxEnding.ADDED, [(ELDEN, "search", "elden")])]
    assert rows(tracker)[0].closed_at == naive_utc(NOW) + timedelta(minutes=5)


def test_an_item_in_the_tab_is_there_already(tracker):
    item = in_the_tab(tracker)

    assert run(tracker.restore_inbox_item(item)) is True and entry(tracker, item).reason == InboxReason.NOT_CHOSEN


def test_a_waiting_item_and_one_that_never_was_are_not_restored(tracker):
    item = take(tracker, "Пост")

    assert run(tracker.restore_inbox_item(item)) is False and run(tracker.restore_inbox_item(999)) is False
    assert entry(tracker, item).state == InboxState.WAITING


def test_one_closed_in_the_chat_comes_back_with_a_reason(tracker):
    item = take(tracker, "Пост")
    run(tracker.forget_inbox_item(item, InboxEnding.NOT_SAVED))

    assert run(tracker.restore_inbox_item(item)) is True
    back = entry(tracker, item)
    assert (back.state, back.reason, back.moved_at) == (InboxState.INBOX, InboxReason.NO_ANSWER, naive_utc(NOW))


@pytest.mark.parametrize("expired", [True, False])
def test_after_its_hour_an_item_does_not_come_back_whether_the_minute_job_ran_or_not(tracker, clock, expired):
    item = in_the_tab(tracker)
    run(tracker.forget_inbox_item(item))
    clock.after(minutes=61)
    if expired:
        run(tracker.expire_inbox())

    assert run(tracker.restore_inbox_item(item)) is False
    assert run(tracker.inbox_count()) == 0 and len(rows(tracker)) == 1


# --- an hour later, and the cap -----------------------------------------------------------------------------------


def test_the_minute_job_deletes_an_item_closed_an_hour_ago_and_its_row_stays(tracker, clock):
    item = in_the_tab(tracker)
    run(tracker.forget_inbox_item(item))

    clock.after(minutes=59)
    assert run(tracker.expire_inbox()) == 0 and record(tracker, item) is not None
    clock.after(minutes=2)
    assert run(tracker.expire_inbox()) == 0 and record(tracker, item) is None
    assert ends(tracker) == [(item, InboxEnding.REMOVED, [])]

    assert take(tracker, "Новый пост") == item + 1  # its number is never reused


def test_the_oldest_rows_go_when_there_are_too_many(tracker, clock, monkeypatch):
    monkeypatch.setattr(inbox_choices, "MAX_CHOICES", 3)
    for number in range(5):
        item = take(tracker, f"Пост {number}")
        run(tracker.forget_inbox_item(item, InboxEnding.NOT_SAVED))
        clock.after(minutes=1)

    assert [row.text for row in rows(tracker)] == ["Пост 2", "Пост 3", "Пост 4"]


def test_the_memory_keeps_two_thousand_rows(tracker):
    with tracker.session_factory() as session:
        session.add_all(
            InboxChoice(
                item_id=number, closed_at=datetime(2026, 1, 1) + timedelta(minutes=number), ending=InboxEnding.REMOVED,
                text="", bold=[], links=[], forwarded=False, candidates=[], offers=[], chosen=[],
            )
            for number in range(10_000, 12_000)
        )
        session.commit()
    item = take(tracker, "Пост")

    run(tracker.forget_inbox_item(item))

    kept = [row.item_id for row in rows(tracker)]
    assert len(kept) == 2_000 and item in kept and 10_000 not in kept and 10_001 in kept
