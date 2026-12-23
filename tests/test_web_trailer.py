"""The row «Трейлер» · «Обзоры» of the head card and the address the page asks for the found video (ticket 9.2e.06; spec 6
of part 2 of 9.2e), on the real core with fake sources."""

import re
from html import unescape

import pytest

from app.tracker.core import Tracker
from app.tracker.games import FULL
import test_tracker_trailers as core_trailers
from season_helpers import season_id
from test_tracker_trailers import VIDEO, WATCH, game_out, words
from test_web_card import ABYSS, HTMX, add, make_client, run

# the fixtures of the core's tests; assigned, not imported, so a test may take them by name and pyflakes stays quiet
anime, clock, factory = core_trailers.anime, core_trailers.clock, core_trailers.factory
films, games, shows, tracker = core_trailers.films, core_trailers.games, core_trailers.shows, core_trailers.tracker

LINK = re.compile(
    r'<a (?:id="(trailer-link)" )?class="button-link small" href="([^"]+)" target="_blank" rel="noopener" data-outside="app">'
    r"<svg [^>]*>.*?</svg><span>([^<]+)</span></a>", re.S)


@pytest.fixture
def client(tracker, tmp_path):
    return make_client(tracker, tmp_path)


def video_row(html):
    """The row: (what the page asks for the video, the buttons as (id, address, words))."""
    [row] = re.findall(r'<p class="video-links">(.*?)</p>', html, re.S)
    asks = re.search(r'<span hx-get="([^"]+)" hx-trigger="load" hx-swap="outerHTML">\s*<a id="trailer-link"', row)
    assert ("hx-" in row) == (asks is not None)
    return asks and asks.group(1), [(i, unescape(address), text) for i, address, text in LINK.findall(row)]


def test_every_kind_has_the_trailer_last_in_the_head_card_and_a_game_that_is_out_the_reviews(tracker, client, games):
    games.put("1", game_out((FULL, "2025-01-01")), "Hades II")
    games.put("2", game_out((FULL, "2028-01-01")), "The Witcher IV")
    numbers = [("movie", "1"), ("series", "10"), ("anime", ABYSS), ("game", "1"), ("game", "2")]

    shown = []
    for kind, number in numbers:
        title = add(tracker, kind, number)
        html = client.get(f"/titles/{title}").text
        ask, found = video_row(html)
        assert ask == f"/titles/{title}/trailer" and found[0][0] == "trailer-link"
        assert re.search(r'<p class="video-links">.*?</p>\s*</div>\s*</section>', html, re.S)
        shown.append([words(address) for _, address, _ in found])
        assert [text for *_, text in found] == ["Трейлер", "Обзоры"][:len(found)]

    assert shown[0] == ["Дюна 2021 трейлер"] and shown[1] == ["Идущий сезон 1 трейлер"]
    assert shown[2][0].endswith("сезон 1 трейлер")
    assert shown[3:] == [["Hades II трейлер", "Hades II обзор"], ["The Witcher IV трейлер"]]


def test_the_row_stands_without_a_description_too(tracker, client):
    html = client.get(f"/titles/{add(tracker, 'series', '12')}").text

    assert 'class="overview' not in html and len(video_row(html)[1]) == 1


def test_the_page_gets_the_same_button_with_the_video_and_next_time_it_is_there_at_once(tracker, client, films):
    title = add(tracker, "movie", "1")
    films.says = {"1": VIDEO}
    page = client.get(f"/titles/{title}").text

    answer = client.get(f"/titles/{title}/trailer", headers=HTMX)

    assert answer.status_code == 200 and "hx-" not in answer.text
    [old], [new] = re.findall(r'<a id="trailer-link".*?</a>', page, re.S), re.findall(r"<a .*?</a>", answer.text, re.S)
    assert video_row(page)[1][0][1] != WATCH and new == re.sub(r'href="[^"]+"', f'href="{WATCH}"', old)
    assert video_row(client.get(f"/titles/{title}").text) == (None, [("trailer-link", WATCH, "Трейлер")])
    client.get(f"/titles/{title}/trailer", headers=HTMX)
    assert len(films.packs) == 1  # one request within a day


def test_no_trailer_is_an_answer_the_search_without_the_asking(tracker, client):
    title = add(tracker, "movie", "1")

    answer = client.get(f"/titles/{title}/trailer", headers=HTMX)

    assert answer.status_code == 200 and "hx-" not in answer.text
    assert words(unescape(LINK.search(answer.text).group(2))) == "Дюна 2021 трейлер"
    assert video_row(client.get(f"/titles/{title}").text)[0] is None


@pytest.mark.parametrize("what", ["gone", "too long a number", "failed", "silent", "a bug"])
def test_nothing_new_to_say_is_204_never_an_error(tracker, client, films, monkeypatch, what):
    title = add(tracker, "movie", "1")
    number = {"gone": 999, "too long a number": 10**30}.get(what, title)
    if what == "failed":
        films.error = RuntimeError("down")
    if what == "silent":
        films.wait = 30
        real = tracker._trailers.link
        monkeypatch.setattr(tracker._trailers, "link", lambda title_id: real(title_id, seconds=0.05))
    if what == "a bug":
        async def broken(self, title_id):
            raise ZeroDivisionError

        monkeypatch.setattr(Tracker, "trailer_link", broken)

    for headers in (HTMX, {}):
        answer = client.get(f"/titles/{number}/trailer", headers=headers)
        assert (answer.status_code, answer.text) == (204, "")


def test_a_press_draws_the_row_from_the_memory_and_asks_for_the_next_season(tracker, client, shows):
    title = add(tracker, "series", "10")
    shows.says = {("10", 1): VIDEO}
    client.get(f"/titles/{title}/trailer", headers=HTMX)
    first = season_id(tracker, title, 1)

    scored = client.post(f"/titles/{title}/score", data={"score": ""}, headers=HTMX).text
    marked = client.post(f"/titles/{title}/seasons/{first}", data={"watched": "1"}, headers=HTMX).text
    unmarked = client.post(f"/titles/{title}/seasons/{first}", data={}, headers=HTMX).text

    assert video_row(scored) == video_row(unmarked) == (None, [("trailer-link", WATCH, "Трейлер")])
    ask, [(_, address, _)] = video_row(marked)
    assert ask == f"/titles/{title}/trailer" and words(address) == "Идущий сезон 2 трейлер"


def test_the_look_of_a_suggestion_has_no_such_row(client):
    look = client.get("/search/preview?kind=movie&id=1")

    assert look.status_code == 200 and "Добавить в список" in look.text and "video-links" not in look.text


def test_the_address_is_behind_the_sign_in(tracker, client):
    title = add(tracker, "movie", "1")
    client.cookies.clear()

    assert client.get(f"/titles/{title}/trailer").status_code == 303
    assert client.get(f"/titles/{title}/trailer", headers=HTMX).status_code == 401


def test_the_late_answers_of_a_shown_card_renew_no_cookie(tracker, client):
    """They come up to 10 s after the card: a cookie of theirs would put back the session from before a press made
    meanwhile (the notice, what «×» may take back). Found or not (204), and the store's address too."""
    title = add(tracker, "movie", "1")
    found = client.get(f"/titles/{title}/trailer", headers=HTMX)
    others = [client.get(f"/titles/{number}/{ask}", headers=HTMX) for number, ask in ((title, "playstation"), (999, "trailer"))]

    assert found.status_code == 200 and [answer.status_code for answer in others] == [204, 204]
    assert not any("set-cookie" in answer.headers for answer in (found, *others))
    assert "set-cookie" in client.get(f"/titles/{title}").headers


def test_an_archived_title_keeps_its_trailer(tracker, client):
    title = add(tracker, "series", "10")
    run(tracker.mark_dropped(title))

    assert len(video_row(client.get(f"/titles/{title}").text)[1]) == 1
