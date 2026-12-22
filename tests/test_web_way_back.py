"""Where «‹» of a card leads (spec 9.2e · 1, 6.1): every line of the table — the card named in `card=`, the remembered
section after a «‹», the section of the `Referer`, the Список or the Архив —, the memory `card_section` and its limit, no
loop between two cards, the filters kept through «card → card → ‹ → ‹», a name with markup. The way the browser goes is
driven as it goes: `Walk` opens the links of the page it is on and sends the address of that page as the `Referer`."""

import logging
import re
from html import unescape

import pytest

from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.web.way_back import SECTION_LIMIT
from test_web_card import FILM, LONG, NASTY, SHOW, T0, FakeSender, FakeSource, add, make_client, run
from web_helpers import menu_item

SITE = "http://localhost"
FILTERED = "/list?kind=movie&status=all&q=%D0%B4%D1%8E%D0%BD%D0%B0"


def back_of(html):
    """The address and the words of the back link, as the browser reads them."""
    found = re.search(r'<a class="back-link" href="([^"]*)"><svg\b.*?</svg><span>([^<]*)</span></a>', html, re.S)
    assert found, "no back link"
    return unescape(found.group(1)), unescape(found.group(2))


class Walk:
    """A browser that goes by links: each page is asked with the address of the page before it."""

    def __init__(self, client, start):
        self.client, self.address, self.html = client, start, ""

    def go(self, address):
        page = self.client.get(address, headers={"Referer": SITE + self.address})
        assert page.status_code == 200
        self.address, self.html = address, page.text
        return self

    def back(self):
        return self.go(back_of(self.html)[0])

    @property
    def link(self):
        return back_of(self.html)


@pytest.fixture
def tracker():
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: T0, sender=FakeSender(),
        sources={"movie": FakeSource("tmdb_movie", FILM, NASTY, LONG), "series": FakeSource("tmdb_tv", SHOW)},
    )


@pytest.fixture
def client(tracker, tmp_path):
    return make_client(tracker, tmp_path)


@pytest.fixture
def film(tracker):
    return add(tracker, "movie", "1")


@pytest.fixture
def show(tracker):
    return add(tracker, "series", "10")


def test_a_card_opened_from_a_card_leads_back_to_it_by_its_name(client, film, show):
    page = client.get(f"/titles/{film}?card={show}", headers={"Referer": f"{SITE}/titles/{show}"}).text

    assert back_of(page) == (f"/titles/{show}", "Идущий")
    assert menu_item(page, "/list") == ("Список", True)


def test_the_list_with_filters_a_card_another_card_and_back_twice_ends_in_the_same_list(client, film, show):
    walk = Walk(client, FILTERED).go(f"/titles/{show}")
    assert walk.link == (FILTERED, "Список")

    walk.go(f"/titles/{film}?card={show}")
    assert walk.link == (f"/titles/{show}", "Идущий")

    walk.back()
    assert walk.link == (FILTERED, "Список")


@pytest.mark.parametrize("start, word", [
    ("/", "Лента"), ("/archive?group=year&open=2021", "Архив"), ("/search?kind=movie&q=dune", "Поиск"),
    ("/inbox?open=5", "Входящие"),
])
def test_the_way_back_ends_in_the_section_the_first_card_was_opened_from(client, film, show, start, word):
    walk = Walk(client, start).go(f"/titles/{show}").go(f"/titles/{film}?card={show}").back()

    assert walk.link == (start + ("#inbox-5" if word == "Входящие" else ""), word)


def test_two_cards_that_link_to_each_other_make_no_loop(client, film, show):
    walk = Walk(client, FILTERED).go(f"/titles/{show}")
    for _ in range(3):  # there and there again, by links
        walk.go(f"/titles/{film}?card={show}").go(f"/titles/{show}?card={film}")

    assert walk.link == (f"/titles/{film}", "Дюна")
    walk.back()
    assert walk.link == (FILTERED, "Список")  # not the show again


def test_three_cards_in_a_row_end_in_the_section_too(client, tracker, film, show):
    third = add(tracker, "movie", "3")
    walk = Walk(client, FILTERED).go(f"/titles/{show}").go(f"/titles/{film}?card={show}").go(f"/titles/{third}?card={film}")

    assert walk.link == (f"/titles/{film}", "Дюна")
    assert walk.back().link == (FILTERED, "Список")


def test_after_a_back_with_nothing_remembered_the_card_leads_to_the_list(client, film, show):
    client.get(f"/titles/{show}")  # a button of the bot
    page = client.get(f"/titles/{show}", headers={"Referer": f"{SITE}/titles/{film}?card={show}"}).text

    assert back_of(page) == ("/list", "Список")


def test_a_card_opened_from_nowhere_forgets_the_section(client, film, show):
    Walk(client, FILTERED).go(f"/titles/{film}")
    client.get(f"/titles/{show}")  # a button of the bot: no Referer

    walk = Walk(client, f"/titles/{show}").go(f"/titles/{film}?card={show}").back()
    assert walk.link == ("/list", "Список")


def test_the_last_section_is_the_one_remembered(client, film, show):
    Walk(client, FILTERED).go(f"/titles/{film}")
    walk = Walk(client, "/").go(f"/titles/{show}").go(f"/titles/{film}?card={show}").back()

    assert walk.link == ("/", "Лента")


def test_a_section_opened_from_a_card_is_the_way_back_but_is_not_remembered(client, film, show):
    search = f"/search?kind=movie&q=dune&card={show}"
    walk = Walk(client, FILTERED).go(f"/titles/{show}")
    walk.address = search
    walk.go(f"/titles/{film}")
    assert walk.link == (search, "Поиск")

    walk.address = search  # «‹ Идущий» of that Поиск
    assert walk.go(f"/titles/{show}").link == (FILTERED, "Список")


@pytest.mark.parametrize("extra, remembered", [(0, True), (1, False)])
def test_a_long_address_is_the_way_back_but_is_not_remembered(client, film, show, extra, remembered):
    Walk(client, "/archive").go(f"/titles/{film}")  # an older section must not come out in its place
    long = "/list?q=".ljust(SECTION_LIMIT + extra, "a")
    walk = Walk(client, long).go(f"/titles/{show}")
    assert walk.link == (long, "Список")

    walk.go(f"/titles/{film}?card={show}").back()
    assert walk.link == (long if remembered else "/list", "Список")


@pytest.mark.parametrize("raw", ["999", "", "x", "-1", "1.5", "%D9%A1", "9" * 40, "%22%3E%3Cscript%3E"])
def test_a_card_that_is_not_there_is_as_no_card_in_the_address(client, film, raw):
    page = client.get(f"/titles/{film}?card={raw}", headers={"Referer": SITE + FILTERED})

    assert page.status_code == 200 and back_of(page.text) == (FILTERED, "Список")


def test_a_card_that_names_itself_does_not_lead_to_itself(client, film):
    page = client.get(f"/titles/{film}?card={film}", headers={"Referer": SITE + FILTERED}).text

    assert back_of(page) == (FILTERED, "Список")


def test_a_deleted_card_is_not_the_way_back(client, tracker, film, show):
    run(tracker.delete_title(show))

    page = client.get(f"/titles/{film}?card={show}", headers={"Referer": f"{SITE}/titles/{show}"}).text

    assert back_of(page) == ("/list", "Список")


def test_a_card_that_cannot_be_read_goes_to_the_log_and_the_page_opens(client, tracker, film, show, monkeypatch, caplog):
    read = tracker.title_card

    async def broken(title_id):
        if title_id == show:
            raise RuntimeError("a broken snapshot")
        return await read(title_id)

    monkeypatch.setattr(tracker, "title_card", broken)
    with caplog.at_level(logging.WARNING):
        page = client.get(f"/titles/{film}?card={show}", headers={"Referer": SITE + FILTERED})

    assert page.status_code == 200 and back_of(page.text) == (FILTERED, "Список")
    assert any("to go back to cannot be read" in record.getMessage() for record in caplog.records)


def test_a_name_with_markup_is_text_in_the_back_bar(client, tracker, film):
    nasty = add(tracker, "movie", "2")

    page = client.get(f"/titles/{film}?card={nasty}").text

    assert back_of(page) == (f"/titles/{nasty}", '<script>alert("x")</script> & «Q»')
    assert "<script>alert" not in page


def test_another_site_that_names_the_card_is_not_a_page_of_ours(client, film, show):
    Walk(client, FILTERED).go(f"/titles/{film}")

    page = client.get(f"/titles/{show}", headers={"Referer": f"http://other.example/titles/{film}?card={show}"}).text

    assert back_of(page) == ("/list", "Список")


def test_a_referer_that_is_no_address_does_not_take_the_card_down(client, film):
    page = client.get(f"/titles/{film}", headers={"Referer": "http://[/list"})

    assert page.status_code == 200 and back_of(page.text) == ("/list", "Список")


def test_a_press_answers_without_the_back_bar(client, film, show):
    Walk(client, FILTERED).go(f"/titles/{show}")
    answer = client.post(
        f"/titles/{show}/released-watched",
        headers={"HX-Request": "true", "Referer": f"{SITE}/titles/{show}"},
    )
    assert answer.status_code == 200 and "back-link" not in answer.text

    walk = Walk(client, f"/titles/{show}").go(f"/titles/{film}?card={show}").back()
    assert walk.link == (FILTERED, "Список")  # the press left the memory as it was
