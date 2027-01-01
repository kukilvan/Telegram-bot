"""The language an inbox item is searched in (spec 8.4 of stage 8.2) through the real core and adapters on made-up answers
of TMDb in two languages: an English post and a Russian one in either language of the app, the second search for the names
of now, the typo in the other language, the budget. Shikimori and IGDB, which give every name at once, are asked once."""

import asyncio
import logging

import pytest

from app import language
from app.language import Language
from app.tracker.core import IncomingMessage, InboxOutcome
from app.tracker.models import InboxRecord, TitleKind
from app.tracker.offer_cards import Offer
from app.tracker.offers import MAX_SEARCHES
from inbox_fakes import Clients, tracker_on

GAME, SERIES, MOVIE, ANIME = TitleKind.GAME, TitleKind.SERIES, TitleKind.MOVIE, TitleKind.ANIME
RU, EN = Language.RU, Language.EN
ENGLISH_POST = "the new season of Money Heist is out today, and it is good"
RUSSIAN_POST = "Вчера вышел новый сезон сериала Бумажный дом, и он хорош"


@pytest.fixture(autouse=True)
def russian_again():
    yield
    language.choose(RU)


def show(number, name, original, poster="/p.jpg"):
    return {"id": number, "name": name, "original_name": original, "first_air_date": "2026-05-02", "popularity": 50.0,
            "poster_path": poster}


IN_RUSSIAN = show(71446, "Бумажный дом", "La casa de papel", "/ru.jpg")
IN_ENGLISH = show(71446, "Money Heist", "La casa de papel", "/en.jpg")
ANSWERS = {
    "series:Money Heist": [IN_RUSSIAN], "series-en:Money Heist": [IN_ENGLISH],
    "series:Бумажный дом": [IN_RUSSIAN], "series-en:Бумажный дом": [IN_ENGLISH],
}


def analysed(spoken, text, kind=SERIES, *, answers=None, forwarded=True, fail_from=None):
    language.choose(spoken)
    clients = Clients(extra=ANSWERS if answers is None else answers)
    clients.tmdb.fail_from = fail_from
    tracker = tracker_on(clients)
    item = asyncio.run(tracker.take_in(IncomingMessage(text=text, forwarded=forwarded))).item_id
    reply = asyncio.run(tracker.answer_kind(item, kind))
    with tracker.session_factory() as session:
        offers = [Offer.read(raw) for raw in session.get(InboxRecord, item).offers]
    return reply, offers, clients.searches()


def shown(offers):
    return [(offer.external_id, offer.name, offer.poster, offer.weak) for offer in offers]


def test_an_english_post_is_matched_in_english_and_shown_in_the_language_of_now():
    _, offers, searches = analysed(RU, ENGLISH_POST)

    assert searches == ["series-en:Money Heist", "series:Money Heist"]
    assert shown(offers) == [("71446", "Бумажный дом", "/ru.jpg", False)]  # matched: no weak variant
    assert offers[0].original_name == "La casa de papel"


def test_an_english_post_in_an_english_app_is_searched_once():
    _, offers, searches = analysed(EN, ENGLISH_POST)

    assert searches == ["series-en:Money Heist"]
    assert shown(offers) == [("71446", "Money Heist", "/en.jpg", False)]


def test_a_russian_post_is_searched_in_russian_whatever_the_app_speaks():
    _, in_russian, searches = analysed(RU, RUSSIAN_POST)
    _, in_english, searches_in_english = analysed(EN, RUSSIAN_POST)

    assert searches == ["series:Бумажный дом"]
    assert searches_in_english == ["series:Бумажный дом", "series-en:Бумажный дом"]
    assert shown(in_russian) == [("71446", "Бумажный дом", "/ru.jpg", False)]
    assert shown(in_english) == [("71446", "Money Heist", "/en.jpg", False)]  # the same variant


def test_a_variant_the_second_search_lacks_keeps_its_name():
    answers = {"series-en:Money Heist": [IN_ENGLISH], "series:Money Heist": [show(5, "Другой", "Other")]}

    _, offers, _ = analysed(RU, ENGLISH_POST, answers=answers)

    assert shown(offers) == [("71446", "Money Heist", "/en.jpg", False)]


def test_a_variant_without_a_poster_in_the_second_search_keeps_its_poster():
    answers = {**ANSWERS, "series:Money Heist": [show(71446, "Бумажный дом", "La casa de papel", None)]}

    _, offers, _ = analysed(RU, ENGLISH_POST, answers=answers)

    assert shown(offers) == [("71446", "Бумажный дом", "/en.jpg", False)]


def test_a_weak_variant_is_shown_in_the_language_of_now_too():
    answers = {"series-en:Money Heist": [show(7, "Korea", "K")], "series:Money Heist": [show(7, "Корея", "K")]}

    _, offers, _ = analysed(RU, ENGLISH_POST, answers=answers)

    assert shown(offers) == [("7", "Корея", "/p.jpg", True)]


def test_a_failure_of_the_second_search_leaves_the_names_as_they_came(caplog):
    with caplog.at_level(logging.WARNING):
        reply, offers, _ = analysed(RU, ENGLISH_POST, fail_from=2)

    assert reply.outcome == InboxOutcome.VARIANTS
    assert shown(offers) == [("71446", "Money Heist", "/en.jpg", False)]
    assert "failed after an offer was found" in caplog.text


@pytest.mark.parametrize("spoken, name, searches", [
    (RU, "Бумажный дом", ["series:Бумажный дом"]),
    (EN, "Бумажный дом", ["series:Бумажный дом", "series-en:Бумажный дом"]),
    (EN, "Money Heist", ["series-en:Money Heist"]),
])
def test_a_name_message_is_searched_in_the_language_of_its_letters_else_of_now(spoken, name, searches):
    _, offers, made = analysed(spoken, name, forwarded=False)

    assert made == searches
    assert shown(offers) == [("71446", "Money Heist" if spoken is EN else "Бумажный дом", offers[0].poster, False)]


def test_a_typo_is_looked_for_in_the_other_language():
    in_russian = analysed(RU, "Money Hest", answers={"series-en:Money": [IN_ENGLISH], **ANSWERS}, forwarded=False)
    in_english = analysed(EN, "Бумажный дм", answers={"series-en:Бумажный": [IN_ENGLISH], **ANSWERS,
                                                     "series:Бумажный": [IN_RUSSIAN]}, forwarded=False)

    assert in_russian[2] == ["series:Money Hest", "series:Money", "series-en:Money", "series:Money Heist"]
    assert shown(in_russian[1]) == [("71446", "Бумажный дом", "/ru.jpg", False)]
    # Cyrillic: Russian first; the names of now come last
    assert in_english[2] == ["series:Бумажный дм", "series:Бумажный", "series:Бумажный дом", "series-en:Бумажный дом"]
    assert shown(in_english[1]) == [("71446", "Money Heist", "/en.jpg", False)]
    assert in_russian[1][0].corrected and in_english[1][0].corrected


def test_a_latin_typo_in_an_english_app_is_looked_for_in_russian_second():
    _, offers, searches = analysed(EN, "Bumazhny dm", answers={
        "series:Bumazhny": [show(9, "Bumazhny dom", "B")], "series-en:Bumazhny dom": [show(9, "Paper House", "B")],
    }, forwarded=False)

    assert searches == ["series-en:Bumazhny dm", "series-en:Bumazhny", "series:Bumazhny", "series-en:Bumazhny dom"]
    assert shown(offers) == [("9", "Paper House", "/p.jpg", False)]


@pytest.mark.parametrize("kind, service", [(GAME, "game"), (ANIME, "anime")])
@pytest.mark.parametrize("spoken", [RU, EN])
def test_shikimori_and_igdb_are_asked_once(kind, service, spoken):
    _, _, searches = analysed(spoken, ENGLISH_POST, kind, answers={})

    assert searches == [f"{service}:Money Heist"]


def test_an_analysis_never_makes_more_searches_than_its_budget():
    names = ["Silver Wood", "Golden River", "Iron Mountain", "Copper Valley"]
    text = "\n".join(f"we saw the movie {name} and it was there" for name in names)
    answers = {
        f"{prefix}:{name}": [{"id": number, "title": name, "release_date": "2026-05-02", "popularity": 9.0}]
        for number, name in enumerate(names, 1) for prefix in ("movie", "movie-en")
    }

    _, offers, searches = analysed(RU, text, MOVIE, answers=answers)

    assert [offer.name for offer in offers] == names
    assert len(searches) == 8 <= MAX_SEARCHES == 10  # one search finds, one names each
    assert searches[:4] == [f"movie-en:{name}" for name in names]  # the variants first, their names last


def test_when_the_budget_ends_the_rest_keeps_its_names(monkeypatch):
    monkeypatch.setattr("app.tracker.offers.MAX_SEARCHES", 1)

    reply, offers, searches = analysed(RU, ENGLISH_POST)

    assert (reply.outcome, searches) == (InboxOutcome.VARIANTS, ["series-en:Money Heist"])
    assert shown(offers) == [("71446", "Money Heist", "/en.jpg", False)]
