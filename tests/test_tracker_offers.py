"""Offers of an inbox item (spec 3, 5, 6 of stage 6.4; section 4 of 9.2b) through the real core and adapters on the
saved live answers: the 18 samples of 5.6, the typos of 5.4, the limits, the weak offer, failures before and after the
first offer, the request budget, the links of section 3. The order of the records and the rounds on made-up records:
`test_tracker_offer_ranking`; the seven posts of 9.2b: `test_tracker_offers_9_2b`; the stored variant, its lines and
the moves of the item: `test_tracker_inbox_variants`."""

import asyncio
import logging
import pytest

from app.tracker.candidates import Candidate
from app.tracker.core import IncomingMessage, InboxOutcome, InboxReason, InboxState
from app.tracker.models import InboxRecord, TitleKind
from app.tracker.offers import MAX_SEARCHES, searched
from app.tracker.offer_cards import CORRECTED, Offer
from inbox_fakes import ANSWERS, Clients, samples, tracker_on

GAME, SERIES, ANIME, MOVIE = TitleKind.GAME, TitleKind.SERIES, TitleKind.ANIME, TitleKind.MOVIE
KINDS = {
    1: GAME, 2: SERIES, 3: GAME, 4: ANIME, 5: GAME, 6: ANIME, 7: GAME, 8: GAME, 9: GAME, 10: GAME, 11: GAME, 12: GAME,
    13: ANIME, 14: ANIME, 15: GAME, 16: GAME, 17: MOVIE, 18: GAME,
}
# 5.6 of 6.4 under the rules of 9.2b: the offers of each sample, the first one first (its number in the source). The
# records of 6.4 have no popularity (0), so an old one beside a newer one is noise (Fishy 2004 of sample 11); sample 7
# goes in rounds (Exodus, Mass Effect, Exodus, …); sample 12 searches «Pixel Ripped» too (a third of «Fabula Rasa»,
# which IGDB has not), and its records start with it
EXPECTED = {
    1: ["414822"], 2: ["289517"], 3: ["370095"], 4: ["62931"], 5: ["250618", "136879", "119133"], 6: ["269"],
    7: ["279621", "73", "379592", "243928", "388931"], 8: ["222342"], 9: ["319082"], 10: ["404716"], 11: ["422039"],
    12: ["242384", "119336", "29839"], 13: ["54852"], 14: ["39535"], 15: ["250618"], 16: ["381235"], 17: ["1485839"],
    18: ["225582"],
}


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def clients():
    return Clients()


@pytest.fixture
def tracker(clients):
    return tracker_on(clients)


def take(tracker, text, *, forwarded=False, links=()):
    return run(tracker.take_in(IncomingMessage(text=text, forwarded=forwarded, links=links))).item_id


def stored(tracker, item_id):
    with tracker.session_factory() as session:
        item = session.get(InboxRecord, item_id)
        return None if item is None else [Offer.read(raw) for raw in item.offers]


def entry(tracker, item_id):
    return run(tracker.inbox_item(item_id))


def analysed(tracker, text, kind, *, forwarded=True):
    item = take(tracker, text, forwarded=forwarded)
    return item, run(tracker.answer_kind(item, kind))


# --- the 18 samples --------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", range(1, 19))
def test_each_sample_gives_the_offers_of_the_table_within_the_budget(tracker, clients, number):
    item, reply = analysed(tracker, samples()[number], KINDS[number])

    assert [offer.external_id for offer in stored(tracker, item)] == EXPECTED[number]
    assert 1 <= len(clients.searches()) <= 4  # measured on the 18 samples: 4 for sample 12, else 1–3
    assert reply.outcome == InboxOutcome.VARIANTS
    assert [row.number for row in reply.variants.rows] == list(range(len(EXPECTED[number])))
    assert entry(tracker, item).state == InboxState.WAITING


def test_a_post_nobody_knows_goes_to_the_inbox_as_not_found(tracker):
    item, reply = analysed(tracker, "Fabula Rasa", GAME, forwarded=False)  # IGDB has no Fabula Rasa

    assert reply.outcome == InboxOutcome.NOT_FOUND
    assert (entry(tracker, item).state, entry(tracker, item).reason) == (InboxState.INBOX, InboxReason.NOT_FOUND)


def test_the_weak_offer_of_sample_2_is_the_record_tmdb_found_by_a_name_it_does_not_return(tracker):
    item, reply = analysed(tracker, samples()[2], SERIES)

    assert reply.variants.rows[0].text.startswith("📺 Работа с призрачными перспективами (꿀알바)\n")


def test_sample_15_marks_the_game_added_before_in_the_list_and_keeps_the_item(tracker):
    added = run(tracker.add_title(GAME, "250618"))

    item, reply = analysed(tracker, samples()[15], GAME)

    [row] = reply.variants.rows
    assert (reply.outcome, row.in_list, row.title_id, row.added) == (InboxOutcome.VARIANTS, True, added.title_id, False)
    assert row.text.endswith(" · уже в списке")
    assert entry(tracker, item).state == InboxState.WAITING


# --- typos (5.4) -----------------------------------------------------------------------------------------

TYPOS = [
    ("Реинкарнация безработнго", ANIME, ["39535"], 3),
    ("Phantom Blad Zero", GAME, ["250618"], 4),
    ("Ведьмак 3 Дикая охта", GAME, ["1942"], 3),  # The Witcher 3: Wild Hunt, by «Ведьмак 3: Дикая охота»
    ("Cyberpnk 2077", GAME, ["1877"], 4),  # Cyberpunk 2077; «Cyberpunk 2077: Turf Wars» starts so, and an exact is there
    ("Игра в кальмра", SERIES, ["93405"], 3),
    ("Eldn Ring", MOVIE, ["1485839"], 5),  # «Eldn» in English too (KI-61): TMDb finds nothing close in Russian
]


@pytest.mark.parametrize(("name", "kind", "corrected", "count"), TYPOS)
def test_a_typo_of_a_name_message_is_corrected_with_the_searches_of_the_table(tracker, clients, name, kind, corrected, count):
    item, reply = analysed(tracker, name, kind, forwarded=False)

    offers = stored(tracker, item)
    assert [o.external_id for o in offers if o.corrected] == corrected
    assert offers[0].corrected
    assert reply.variants.heading == (CORRECTED if all(o.corrected for o in offers) else "Нашёл:")
    assert len(clients.searches()) == count


def test_dead_end_job_is_not_corrected_and_keeps_its_weak_offer(tracker, clients):
    item, reply = analysed(tracker, "Dead-End Job", SERIES, forwarded=False)

    assert [(o.external_id, o.corrected) for o in stored(tracker, item)] == [("289517", False)]
    assert reply.variants.heading == "Нашёл:"  # a name message
    # the saved answers of 6.4 have no English searches: the English «Dead-End» and «Job» find nothing (KI-61)
    assert clients.searches() == [
        "series:Dead-End Job", "series:Dead-End", "series-en:Dead-End", "series:Job", "series-en:Job",
    ]


def test_the_weak_offer_comes_after_the_corrected_ones(tracker):
    item, _ = analysed(tracker, "Реинкарнация безработнго", ANIME, forwarded=False)

    assert [o.corrected for o in stored(tracker, item)] == [True, False]


def test_a_one_word_name_is_not_corrected(tracker, clients):
    analysed(tracker, "Cyberpnk", GAME, forwarded=False)

    assert clients.searches() == ["game:Cyberpnk"]


def test_a_post_is_no_name_message_and_is_not_corrected(tracker, clients):
    analysed(tracker, "Phantom Blad Zero", GAME, forwarded=True)

    assert clients.searches() == ["game:Phantom Blad Zero"]


# --- the limits ------------------------------------------------------------------------------------------


def test_a_third_of_the_first_weight_four_candidates_at_most_and_each_name_once():
    found = [
        Candidate("A", 12, 0), Candidate("B", 6, 1), Candidate("a", 5, 2), Candidate("C", 4, 3), Candidate("D", 4, 4),
        Candidate("E", 4, 5), Candidate("F", 3.9, 6),
    ]

    assert [c.name for c in searched(found)] == ["A", "B", "C", "D"]  # «a» is «A» again
    assert [c.name for c in searched([Candidate("Fishy", 24, 0), Candidate("Scary Baboon", 6, 1)])] == ["Fishy"]
    assert [c.name for c in searched([Candidate("Rust", 10, 0), Candidate("Facepunch", 1.75, 5)])] == ["Rust"]
    assert searched([Candidate("Них", -4, 0), Candidate("Тоже", -5, 1)]) == [Candidate("Них", -4, 0)]
    assert searched([]) == []


def test_five_offers_at_most_and_each_record_once(tracker):
    item, _ = analysed(tracker, samples()[7], GAME)

    offers = stored(tracker, item)
    assert len(offers) == 5 == len({(o.kind, o.external_id) for o in offers})


# --- failures and the budget -----------------------------------------------------------------------------


def test_a_source_failing_before_the_first_offer_ends_with_source_failed(tracker, clients):
    clients.igdb.fail_from = 1

    item, reply = analysed(tracker, samples()[5], GAME)

    assert (reply.outcome, reply.kind) == (InboxOutcome.SOURCE_FAILED, GAME)
    assert (entry(tracker, item).state, entry(tracker, item).reason) == (InboxState.INBOX, InboxReason.SOURCE_FAILED)


def test_a_source_failing_after_the_first_offer_is_only_logged(tracker, clients, caplog):
    clients.igdb.fail_from = 3  # the first request is the one about the companies

    with caplog.at_level(logging.WARNING):
        item, reply = analysed(tracker, samples()[5], GAME)

    assert reply.outcome == InboxOutcome.VARIANTS
    assert [o.external_id for o in stored(tracker, item)] == ["250618"]
    assert "failed after an offer was found" in caplog.text


def test_a_failure_in_the_correction_before_any_offer_fails_the_analysis(tracker, clients):
    clients.tmdb.fail_from = 2

    _, reply = analysed(tracker, "Eldn Ring", MOVIE, forwarded=False)

    assert reply.outcome == InboxOutcome.SOURCE_FAILED


def test_games_without_the_keys_of_igdb_are_not_connected():
    clients = Clients(igdb_keys=False)
    tracker = tracker_on(clients)

    item, reply = analysed(tracker, samples()[5], GAME)

    assert reply.outcome == InboxOutcome.NOT_CONNECTED
    assert entry(tracker, item).reason == InboxReason.NOT_CONNECTED
    assert clients.requests == []


@pytest.mark.parametrize(("text", "kind"), [(name, kind) for name, kind, _, _ in TYPOS] + [("Dead-End Job", SERIES)])
def test_no_item_makes_more_requests_than_the_budget(tracker, clients, text, kind):
    analysed(tracker, text, kind, forwarded=False)

    # 8.4 of 9.1d: a kind press — at most 17 requests; 4.3 of 9.2b: at most `MAX_SEARCHES` searches
    assert len(clients.requests) <= 17 and len(clients.searches()) <= MAX_SEARCHES == 10


# --- links (section 3) -----------------------------------------------------------------------------------


def paused(tracker, text, links=()):
    item = take(tracker, text, links=links)
    return item, run(tracker.inbox_pause_over(item))


@pytest.mark.parametrize(("link", "kind", "number"), [
    ("https://store.steampowered.com/app/1245620/ELDEN_RING/", GAME, "119133"),
    ("https://www.themoviedb.org/movie/1485839-elden-ring", MOVIE, "1485839"),
    ("https://www.themoviedb.org/ru/tv/289517", SERIES, "289517"),
    ("https://shikimori.one/animes/z57612-kikansha-no-mahou", ANIME, "57612"),
    ("https://www.imdb.com/title/tt1160419/", MOVIE, "438631"),
    ("https://www.imdb.com/title/tt11280740/", SERIES, "95396"),
])
def test_a_link_of_a_source_gives_an_offer_and_no_question(tracker, link, kind, number):
    item, reply = paused(tracker, link)

    assert reply.outcome == InboxOutcome.VARIANTS and reply.kind == kind
    first = stored(tracker, item)[0]
    assert (first.kind, first.external_id, first.corrected) == (kind, number, False)
    assert reply.variants.heading == "Нашёл в посте:"
    assert (entry(tracker, item).kind, entry(tracker, item).query) == (kind, first.name)  # «Найти» of a link item


def test_a_steam_number_igdb_does_not_know_is_searched_by_the_name_steam_gives(clients):
    nightreign = ANSWERS["igdb-games-by-steam:2622380"]
    clients = Clients(extra={"igdb-games-by-steam:2622380": [], "game:ELDEN RING NIGHTREIGN": nightreign})
    tracker = tracker_on(clients)

    item, reply = paused(tracker, "https://store.steampowered.com/app/2622380/")

    assert reply.outcome == InboxOutcome.VARIANTS
    assert [o.external_id for o in stored(tracker, item)] == ["325591"]
    assert clients.requests == [("igdb", "steam:2622380"), ("steam", "appdetails:2622380"), ("igdb", "game:ELDEN RING NIGHTREIGN")]


def test_the_kind_of_an_item_is_that_of_the_first_link_that_gave_an_offer_not_of_a_steam_name(clients):
    # review 6.4, F7: a Steam number IGDB does not know gives only a name; the TMDb link after it gives the offer
    nightreign = ANSWERS["igdb-games-by-steam:2622380"]
    clients = Clients(extra={"igdb-games-by-steam:2622380": [], "game:ELDEN RING NIGHTREIGN": nightreign})
    tracker = tracker_on(clients)

    item, reply = paused(
        tracker, "https://store.steampowered.com/app/2622380/ https://www.themoviedb.org/movie/1485839-elden-ring"
    )

    assert reply.outcome == InboxOutcome.VARIANTS and reply.kind == MOVIE
    assert [(o.kind, o.external_id) for o in stored(tracker, item)] == [(MOVIE, "1485839")]
    assert entry(tracker, item).kind == MOVIE
    assert ("igdb", "game:ELDEN RING NIGHTREIGN") not in clients.requests  # a game name is not searched as a movie


def test_an_unknown_steam_number_without_a_steam_name_goes_on_as_an_item_without_links(tracker):
    _, reply = paused(tracker, "https://store.steampowered.com/app/4000000/")

    assert reply.outcome == InboxOutcome.ASK


def test_a_game_link_without_the_keys_of_igdb_says_games_are_not_connected():
    tracker = tracker_on(Clients(igdb_keys=False))

    item, reply = paused(tracker, "https://store.steampowered.com/app/1245620/")

    assert reply.outcome == InboxOutcome.NOT_CONNECTED
    assert (entry(tracker, item).state, entry(tracker, item).reason) == (InboxState.INBOX, InboxReason.NOT_CONNECTED)


def test_a_failing_link_source_goes_on_as_an_item_without_links(tracker, clients):
    clients.igdb.fail_from = 1

    _, reply = paused(tracker, "https://store.steampowered.com/app/1245620/")

    assert reply.outcome == InboxOutcome.ASK


def test_a_link_and_a_name_give_the_link_offer_first_then_the_candidates_of_its_kind(tracker):
    item, _ = paused(tracker, "Скидки недели\nBlack Myth: Wukong и Elden Ring https://store.steampowered.com/app/1245620/")

    # Elden Ring of the link, Black Myth: Wukong; «Elden Ring Nightreign» only starts with «Elden Ring», whose exact
    # record (the offer of the link already) is in the answer
    assert [o.external_id for o in stored(tracker, item)] == ["119133", "136879"]


def test_a_link_without_a_source_and_no_name_is_asked_about(tracker):
    _, reply = paused(tracker, "https://youtube.com/watch?v=1")

    assert reply.outcome == InboxOutcome.ASK


# --- «Входящие» ------------------------------------------------------------------------------------------


def test_a_kind_press_of_an_item_in_the_inbox_sends_the_list_and_keeps_it_there(tracker):
    first = take(tracker, "Phantom Blade Zero")
    take(tracker, "Что-то ещё")  # moves the first one to «Входящие» «без ответа»

    reply = run(tracker.answer_kind(first, GAME))

    assert reply.outcome == InboxOutcome.VARIANTS
    assert entry(tracker, first).state == InboxState.INBOX
    assert entry(tracker, first + 1).state == InboxState.WAITING
