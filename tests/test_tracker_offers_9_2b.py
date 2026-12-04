"""The search of variants of stage 9.2b (spec section 4) on the owner's seven posts and on fakes of the sources: the
companies dropped and lowered, the searched candidates of 2.10, the variants of 4.7 in order, the queries of a candidate
(normal form, as written, the bridge, the typo), the budget of 10 and the failures before and after the first variant.

The answers are those IGDB and TMDb gave on 2026-12-04 (`fixtures/inbox/answers_9_2b.json`)."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.tracker import offers as offers_module
from app.tracker.candidates import candidates
from app.tracker.core import IncomingMessage, InboxOutcome
from app.tracker.models import InboxRecord, TitleKind
from app.tracker.name_forms import normal
from app.tracker.offer_cards import Offer
from app.tracker.offers import MAX_SEARCHES, OfferSearch, searched
from app.tracker.sources.igdb_games import INBOX_SEARCH_QUERY, SEARCH_QUERY, IgdbGameSource
from inbox_fakes import Clients, tracker_on
from test_tracker_candidates_9_2b import POSTS_FILE, posts

GAME, SERIES, MOVIE = TitleKind.GAME, TitleKind.SERIES, TitleKind.MOVIE
ANSWERS = json.loads((Path(__file__).parent / "fixtures" / "inbox" / "answers_9_2b.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)  # the day the answers were saved
KINDS = {26: GAME, 27: SERIES, 28: GAME, 29: GAME, 31: GAME, 32: GAME, 34: MOVIE}
KI_98 = {"Дамблдор": "Дамблдору"}  # the dictionary leaves this surname in its case (KI-98)

# 4.3: the requests of each post, in order (a candidate's normal form, then as written when it differs and finds no match)
SEARCHES = {
    26: ["game:Hollow Knight: Silksong", "game:Sea of Sorrow"],
    27: ["series:Гарри Поттер", "series:Дамблдору", "series:Макгонагалл", "series:Снейп", "series:Снейпу"],
    28: ["game:Rust"],
    29: ["game:Divinity", "game:Baldur's Gate 3"],
    31: ["game:Dispatch"],
    32: ["game:Ведьмак 4", "game:Ведьмака 4", "game:Ведьмак", "game:The Witcher 4"],  # the bridge: «Ведьмак» → The Witcher
    34: ["movie:Глиноликий"],
}
# 4.7: the variants of each post (number, name, an expansion, weak)
VARIANTS = {
    26: [("115289", "Hollow Knight: Silksong", False, False), ("381684", "Hollow Knight: Silksong - Sea of Sorrow", True, False)],
    27: [("224377", "Гарри Поттер", False, False)],  # «Макгонагалл» and «Снейп» match no series exactly
    28: [("3277", "Rust", False, False)],  # «Rust Rails», «Rust Moon»… only start so, and «Rust» is exact
    29: [("381216", "Divinity", False, False), ("119171", "Baldur's Gate III", False, False)],  # III = 3
    31: [("325609", "Dispatch", False, False), ("181624", "Dispatch", False, False), ("127531", "Dispatch", False, False)],
    32: [("194662", "The Witcher IV", False, False)],
    34: [("1400940", "Клэйфейс", False, True)],  # TMDb's only record for «Глиноликий»: no name of it matches
}


def run(coro):
    return asyncio.run(coro)


def clients_with(**extra) -> Clients:
    return Clients(extra={**ANSWERS, **extra})


def searched_column() -> dict[int, list[str]]:
    text = POSTS_FILE.read_text(encoding="utf-8")
    found = {}
    for number in KINDS:
        block = text.split(f"## Item {number} ")[1]
        found[number] = block.split("Searched: ", 1)[1].split("\n", 1)[0].split("; ")
    return found


def analysed(clients, number):
    text, bold, _ = posts()[number]
    tracker = tracker_on(clients, clock=lambda: NOW)
    item = run(tracker.take_in(IncomingMessage(text=text, bold=bold, forwarded=True))).item_id
    reply = run(tracker.answer_kind(item, KINDS[number]))
    with tracker.session_factory() as session:
        record = session.get(InboxRecord, item)
        offers = [] if record is None else [Offer.read(raw) for raw in record.offers]
    return reply, offers


def weighed(number, clients=None):
    text, bold, _ = posts()[number]
    found = candidates(text, bold=bold, forwarded=True)
    source = IgdbGameSource((clients or clients_with()).igdb)
    return run(OfferSearch(titles=None, pollers=None, company_source=source)._weighed(found))


# --- the posts --------------------------------------------------------------------------------------------------------


def test_the_companies_drop_team_cherry_and_larian_and_lower_facepunch_but_never_the_first_candidate():
    assert [(c.name, c.weight) for c in weighed(26)][:3] == [("Hollow Knight: Silksong", 14), ("Sea of Sorrow", 6)]
    assert [(c.name, c.weight) for c in weighed(28)] == [("Rust", 10), ("Facepunch", 1.75)]
    assert "Larian" not in [c.name for c in weighed(29)]
    # «Rust Games» (2 games) and «Dispatch Games» (6) are studios of IGDB, but the first candidate keeps its weight
    assert weighed(31)[0].name == "Dispatch" and weighed(31)[0].weight == 14


@pytest.mark.parametrize("number", sorted(KINDS))
def test_each_post_searches_the_candidates_of_the_searched_column(number):
    names = [normal(c.name) for c in searched(weighed(number))]

    assert names == [KI_98.get(name, name) for name in searched_column()[number]]


@pytest.mark.parametrize("number", sorted(KINDS))
def test_each_post_gives_the_variants_of_4_7_in_order_within_the_budget(number):
    clients = clients_with()

    reply, offers = analysed(clients, number)

    assert reply.outcome == InboxOutcome.VARIANTS
    assert [(o.external_id, o.name, o.expansion, o.weak) for o in offers] == VARIANTS[number]
    assert clients.searches() == SEARCHES[number]
    assert len(clients.requests.of("igdb")) - len(SEARCHES[number] if KINDS[number] is GAME else []) <= 1  # companies


def test_the_line_of_an_expansion_says_so():
    clients = clients_with()
    text, bold, _ = posts()[26]
    tracker = tracker_on(clients, clock=lambda: NOW)
    item = run(tracker.take_in(IncomingMessage(text=text, bold=bold, forwarded=True))).item_id

    reply = run(tracker.answer_kind(item, GAME))

    name, line = reply.variants.rows[1].text.splitlines()
    assert name == "🎮 Hollow Knight: Silksong - Sea of Sorrow" and line.startswith("дополнение · выйдет 11 декабря 2026 · ПК")
    assert reply.variants.heading == "Нашёл в посте:"


def test_the_web_search_sends_the_query_it_sends_today_and_an_inbox_item_the_one_with_expansions():
    clients = clients_with()
    bodies = []
    games = clients.igdb.games

    async def noted(body, *, at_once=False):
        bodies.append(body)
        return await games(body, at_once=at_once)

    clients.igdb.games = noted
    tracker = tracker_on(clients, clock=lambda: NOW)

    run(tracker.search(GAME, "Sea of Sorrow"))
    item = run(tracker.take_in(IncomingMessage(text="Sea of Sorrow"))).item_id
    run(tracker.answer_kind(item, GAME))

    assert bodies[0] == SEARCH_QUERY.format(query="Sea of Sorrow")
    assert bodies[1] == INBOX_SEARCH_QUERY.format(query="Sea of Sorrow")
    assert run(tracker.search(GAME, "Sea of Sorrow")) == []  # the web finds no update, as before


# --- the queries of a candidate ---------------------------------------------------------------------------------------


def test_the_written_form_is_not_searched_when_the_normal_form_has_a_match():
    clients = clients_with()

    analysed(clients, 27)

    assert "series:Гарри Поттеру" not in clients.searches()  # «Гарри Поттер» found the series


def test_the_bridge_asks_nothing_more_when_the_shortened_name_has_no_exact_record():
    clients = clients_with(**{"game:Ведьмак": [r for r in ANSWERS["game:Ведьмак"] if r["id"] != 80]})

    reply, offers = analysed(clients, 32)

    assert clients.searches() == ["game:Ведьмак 4", "game:Ведьмака 4", "game:Ведьмак"]  # one request, not two
    assert reply.outcome == InboxOutcome.NOT_FOUND


def test_the_bridge_is_only_for_a_russian_name_ending_in_a_number_up_to_99_or_a_roman_one():
    assert offers_module._bridged("Ведьмак 4") == ("Ведьмак", "4")
    assert offers_module._bridged("Мор Утопия 99") == ("Мор Утопия", "99")
    assert offers_module._bridged("Ведьмак iv") == ("Ведьмак", "iv")
    for name in ("Witcher 4", "Ведьмак четыре", "Ведьмак", "Ведьмак 100", "Ведьмак 0", "Ведьмак XXI", "Ведьмак I"):
        assert offers_module._bridged(name) is None, name


def test_a_roman_number_is_bridged_too():
    clients = clients_with(**{"game:Ведьмак IV": [], "game:The Witcher IV": ANSWERS["game:The Witcher 4"]})
    tracker = tracker_on(clients, clock=lambda: NOW)
    item = run(tracker.take_in(IncomingMessage(text="Ведьмак IV"))).item_id

    reply = run(tracker.answer_kind(item, GAME))

    assert clients.searches()[:3] == ["game:Ведьмак IV", "game:Ведьмак", "game:The Witcher IV"]
    assert reply.outcome == InboxOutcome.VARIANTS and "The Witcher IV" in reply.variants.rows[0].text


# --- the budget and the failures --------------------------------------------------------------------------------------


def test_an_analysis_never_makes_more_than_10_searches():
    # four quoted names nobody knows, each three requests: its normal form, as written, the shortened name of the bridge
    clients = Clients()
    tracker = tracker_on(clients, clock=lambda: NOW)
    text = "Вспомнили «Ведьмака 4», «Корсаров 3», «Мора 2» и «Героев 5» — вот это были времена"
    item = run(tracker.take_in(IncomingMessage(text=text, forwarded=True))).item_id

    run(tracker.answer_kind(item, GAME))

    assert MAX_SEARCHES == 10 and len(clients.searches()) == 10
    assert clients.searches()[:3] == ["game:Ведьмак 4", "game:Ведьмака 4", "game:Ведьмак"]


def test_a_source_failing_before_the_first_variant_fails_the_analysis():
    clients = clients_with()
    clients.igdb.fail_from = 2  # the companies answer, the first search fails

    reply, _ = analysed(clients, 26)

    assert reply.outcome == InboxOutcome.SOURCE_FAILED


def test_a_source_failing_after_the_first_variant_shows_what_was_found(caplog):
    clients = clients_with()
    clients.igdb.fail_from = 3  # the companies, «Hollow Knight: Silksong»; «Sea of Sorrow» fails

    with caplog.at_level(logging.WARNING):
        reply, offers = analysed(clients, 26)

    assert reply.outcome == InboxOutcome.VARIANTS and [o.external_id for o in offers] == ["115289"]
    assert "failed after an offer was found" in caplog.text
