"""The Поиск in the browser (spec 9.2c · 5): the search card with the segments of the kind under the field, the hint card
of each case, the rows with their line, platforms and «✓ В списке · статус», the side of each case («+», «×», «›»),
«Добавить» answering in place (the side, the line and the notice out of band; a 303 back to the search without HTMX),
the memory of the adds in the session (`search_added`: created titles only, 20 kept, an hour) and «Убрать». The look is
checked on a fake core; the way «press → database» on the real core with fake sources."""

import asyncio
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker.core import SourceFailed, SourceNotConfigured, TitleNotFound, Tracker, UnknownTitle
from app.tracker.db import create_session_factory
from app.tracker.kinds import KINDS
from app.tracker.models import TitleKind, TitleStatus
from app.tracker.results import AddResult, DeleteResult, WatchableSeason
from app.tracker.seasons import Episode, Season
from app.tracker.sources.tmdb_movies import MovieSnapshot, Suggestion
from app.tracker.sources.tmdb_series import SeriesSnapshot
from app.web import create_web_app
from app.web.posters import image_sources
from app.web.recent_adds import ADDED_KEPT
from web_helpers import error_markup, menu_item, notice_text, without_icons

PASSWORD = "correct horse battery"
HTMX = {"HX-Request": "true"}
T0 = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)
SERIES_NOTE = "Аниме лучше искать в «Аниме»"
GAMES_NOTE = "Игры лучше искать по-английски"
START = "Наберите название по-русски или по-английски — подсказки появятся сами."

DUNE = Suggestion(TitleKind.MOVIE, "438631", "Дюна", "Dune", 2021, poster_path="/dune.jpg")
DUNE_2 = Suggestion(TitleKind.MOVIE, "693134", "Дюна: Часть вторая", "Dune: Part Two", 2024, title_id=7,
                    status=TitleStatus.WATCHED)
DUNE_3 = Suggestion(TitleKind.MOVIE, "1170608", "Дюна: Часть третья", "Dune: Part Three", 2026,
                    ahead="выйдет 18 дек 2026")
NASTY = Suggestion(TitleKind.MOVIE, "666", '<script>alert("x")</script> & «Q»', '"><img src=x onerror=y>', 2000)
JJK = Suggestion(
    TitleKind.ANIME, "40748", "Магическая битва", "Jujutsu Kaisen", 2020,
    poster_path="https://shikimori.io/uploads/poster/animes/40748/a.jpeg",
)


class FakeTracker:
    """The one door the pages use: what the search asks for, and a record of the calls."""

    def __init__(self, suggestions=(), error=None, added=AddResult(5, created=True, name="Дюна"), seasons=(),
                 card=None, gone=False):
        self.suggestions = list(suggestions)
        self.error = error
        self.added = added
        self.seasons = list(seasons)
        self.card = card
        self.gone = gone
        self.searched = []
        self.adds = []
        self.deleted = []

    async def overview(self):
        raise RuntimeError("no status line in these tests")

    async def inbox_count(self):
        return 0

    async def search(self, kind, query):
        self.searched.append((kind, query))
        if self.error is not None:
            raise self.error
        return self.suggestions

    async def add_title(self, kind, external_id):
        self.adds.append((kind, external_id))
        if self.error is not None:
            raise self.error
        return self.added

    async def watchable_seasons(self, title_id):
        return self.seasons

    async def title_card(self, title_id):
        return self.card

    async def delete_title(self, title_id):
        self.deleted.append(title_id)
        if self.gone:
            raise UnknownTitle(title_id)
        return DeleteResult("Дюна")


class Clock:
    """The wall clock of the web, moved by hand."""

    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now


def make_client(tracker, tmp_path, now=lambda: T0):
    app = create_web_app(
        health=Health().report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker,
        image_sources=image_sources("https://shikimori.io"), now=now,
    )
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def failing(cause):
    try:
        raise SourceFailed("tmdb_movie") from cause
    except SourceFailed as exc:
        return exc


def checked(html):
    return re.findall(r'<input type="radio" name="kind" value="(\w+)" checked>', html)


def rows(html):
    """The rows of the suggestions, each as its markup."""
    return re.findall(r'<li class="suggestion">.*?</li>', html, re.S)


def row_of(html, external_id):
    found = [row for row in rows(html) if f'id="in-movie-{external_id}"' in row or f'value="{external_id}"' in row]
    assert len(found) == 1, external_id
    return found[0]


def side(row):
    """What stands at the right of a row: «+», «×», «›» or «Это оно»."""
    if 'aria-label="Добавить"' in row:
        return "+"
    if 'aria-label="Убрать"' in row:
        return "×"
    if ">Это оно</button>" in row:
        return "Это оно"
    if '<span class="suggestion-chevron" aria-hidden="true">›</span>' in row:
        return "›"
    raise AssertionError(row)


def add_buttons(html):
    """(kind, id) of every «+» of the suggestions."""
    return re.findall(
        r'<form class="suggestion-side" method="post" action="/titles"[^>]*>\s*<input type="hidden" name="kind" '
        r'value="(\w+)">\s*<input type="hidden" name="external_id" value="([^"]+)">',
        html,
    )


def card_link(html, kind, external_id):
    """The address the place of the link of a row leads to (None: it holds no link)."""
    found = re.search(rf'<span id="to-{kind}-{external_id}" class="suggestion-to"[^>]*>(.*?)</span>(?=\s*</span>|\s*$|\s*<)', html, re.S)
    assert found, (kind, external_id)
    link = re.search(r'<a class="suggestion-link" href="([^"]+)">', found.group(1))
    return link.group(1) if link else None


def in_list_line(html, kind, external_id):
    """The words of the place «✓ В списке» of a row (empty: none)."""
    found = re.search(rf'<span id="in-{kind}-{external_id}" class="suggestion-in"[^>]*>(.*?)</span>(?=\s*</span>|\s*$|\s*<)', html, re.S)
    assert found, (kind, external_id)
    return re.sub(r"<[^>]+>", "", found.group(1))


def ask(client, query="дюна", kind="movie", **params):
    return client.get("/search/suggestions", params={"kind": kind, "q": query, **params}, headers=HTMX)


def press_add(client, external_id="438631", kind="movie", htmx=True, **fields):
    return client.post(
        "/titles", data={"kind": kind, "external_id": external_id, "q": "дюна", **fields}, headers=HTMX if htmx else {}
    )


def press_remove(client, title_id="5", external_id="438631", htmx=True):
    return client.post(
        "/search/remove", data={"title_id": title_id, "kind": "movie", "external_id": external_id, "q": "дюна"},
        headers=HTMX if htmx else {},
    )


# ---- the page --------------------------------------------------------------------------------------------------

def test_the_page_has_the_field_with_find_the_segments_under_it_and_the_menu_with_the_search_marked(tmp_path):
    response = make_client(FakeTracker(), tmp_path).get("/search")

    html = response.text
    assert response.status_code == 200 and '<h1 class="page-heading">Поиск</h1>' in html
    segments = re.findall(r'<label class="segment"><input type="radio" name="kind" value="\w+"(?: checked)?> <span>(\w+)</span>', html)
    assert segments == ["Фильмы", "Сериалы", "Аниме", "Игры"]
    assert '<legend class="visually-hidden">Что ищем</legend>' in html
    field = re.search(r'<input id="query"[^>]*>', html).group(0)
    assert 'placeholder="Название"' in field and 'aria-label="Название — по-русски или по-английски"' in field
    assert "autofocus" in field and '<button type="submit">Найти</button>' in html
    assert html.index('id="query"') < html.index('class="segments"')  # the segments under the field
    assert "<label for=\"query\">" not in html  # the visible label went
    assert menu_item(html, "/search") == ("Поиск", True)
    assert '<div id="search-notice"></div>' in html and '<div id="search-inbox"></div>' in html


def test_the_empty_field_has_the_hint_card(tmp_path):
    html = make_client(FakeTracker(), tmp_path).get("/search").text

    assert f'<div class="card hint-card">{START}</div>' in html


def test_the_first_search_is_for_a_film(tmp_path):
    assert checked(make_client(FakeTracker(), tmp_path).get("/search").text) == ["movie"]


def test_the_kind_of_the_last_search_is_remembered_in_the_session(tmp_path):
    client = make_client(FakeTracker(), tmp_path)

    ask(client, "би", "anime")

    assert checked(client.get("/search").text) == ["anime"]


def test_the_kind_in_the_address_wins_over_the_remembered_one_and_an_unknown_one_counts_as_none(tmp_path):
    client = make_client(FakeTracker(), tmp_path)
    ask(client, "би", "anime")

    assert checked(client.get("/search?kind=series").text) == ["series"]
    assert checked(client.get("/search?kind=book").text) == ["anime"]


def test_the_form_asks_after_a_pause_at_a_change_and_at_enter_and_drops_a_stale_request(tmp_path):
    html = make_client(FakeTracker(), tmp_path).get("/search").text

    form = re.search(r'<form class="search-form"[^>]*>', html).group(0)
    assert 'method="get" action="/search"' in form and 'hx-get="/search/suggestions"' in form
    assert 'hx-trigger="input delay:500ms, submit"' in form and 'hx-sync="this:replace"' in form
    assert 'hx-target="#suggestions"' in form and 'hx-indicator="#searching"' in form
    assert '<p id="searching" class="searching" role="status">Ищу…</p>' in html


def test_under_the_series_and_the_games_there_is_the_kinds_note(tmp_path):
    client = make_client(FakeTracker(), tmp_path)

    assert SERIES_NOTE in client.get("/search?kind=series").text
    assert GAMES_NOTE in client.get("/search?kind=game").text
    assert SERIES_NOTE not in client.get("/search?kind=movie").text
    assert KINDS[TitleKind.SERIES].search_note.startswith(SERIES_NOTE)


def test_the_answer_with_the_suggestions_brings_the_line_of_the_kind_out_of_band(tmp_path):
    client = make_client(FakeTracker(), tmp_path)

    series = ask(client, "", "series").text
    movie = ask(client, "", "movie").text

    assert re.search(r'<p id="kind-note" class="kind-note" hx-swap-oob="true">Аниме лучше искать', series)
    assert '<p id="kind-note" class="kind-note" hx-swap-oob="true"></p>' in movie


def test_the_answer_puts_the_address_of_the_search_in_the_bar_so_the_card_leads_back_to_it(tmp_path):
    client = make_client(FakeTracker([DUNE]), tmp_path)

    response = ask(client, "  дюна ")

    assert response.headers["HX-Replace-Url"] == "/search?kind=movie&q=%D0%B4%D1%8E%D0%BD%D0%B0"
    assert "HX-Replace-Url" not in ask(client, "дюна", "book").headers


# ---- the hint card ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("query", ["д", " д ", "   ", "\t"])
def test_less_than_two_letters_does_not_reach_the_core(tmp_path, query):
    tracker = FakeTracker([DUNE])

    html = ask(make_client(tracker, tmp_path), query).text

    assert tracker.searched == []
    hint = "Наберите хотя бы две буквы" if query.strip() else START
    assert f'<div class="card hint-card">{hint}</div>' in html


def test_the_query_is_trimmed_and_cut_to_a_hundred_letters(tmp_path):
    tracker = FakeTracker([DUNE])
    client = make_client(tracker, tmp_path)

    ask(client, "  дюна  ")
    ask(client, "я" * 150)

    assert tracker.searched == [(TitleKind.MOVIE, "дюна"), (TitleKind.MOVIE, "я" * 100)]


def test_nothing_found_says_so_with_the_query(tmp_path):
    html = ask(make_client(FakeTracker([]), tmp_path), "ыыы").text

    assert ('<div class="card hint-card">Ничего не нашлось по запросу «ыыы». Попробуйте другое название или другой '
            'тип</div>') in html


@pytest.mark.parametrize("kind, name", [("movie", "TMDb"), ("anime", "Shikimori")])
def test_a_failing_source_is_the_red_line_in_the_hint_card_with_its_name_and_a_200(tmp_path, kind, name, caplog):
    tracker = FakeTracker(error=failing(ConnectionError("down")))

    response = ask(make_client(tracker, tmp_path), "дюна", kind)

    assert response.status_code == 200
    text = f"Не удалось связаться с {name}. Попробуйте чуть позже"
    assert f'<div class="card hint-card">{error_markup(text)}</div>' in without_icons(response.text)
    assert "ConnectionError" in caplog.text  # the exact cause is in the log


def test_an_unknown_kind_says_there_is_no_such_kind(tmp_path):
    tracker = FakeTracker([DUNE])

    html = ask(make_client(tracker, tmp_path), "дюна", "book").text

    assert "Такого типа нет" in html and tracker.searched == []


def test_games_without_the_keys_of_igdb_say_they_are_not_connected_as_a_muted_line(tmp_path):
    client = make_client(FakeTracker(error=SourceNotConfigured("no keys")), tmp_path)

    html = ask(client, "hades", "game").text
    added = press_add(client, "1", "game").text

    line = "Игры не подключены: в файле настроек запуска (.env) нет ключей IGDB — IGDB_CLIENT_ID и IGDB_CLIENT_SECRET"
    assert f'<div class="card hint-card">{line}</div>' in html and 'role="alert"' not in html
    assert line in added


def test_a_kind_without_a_source_says_there_is_no_such_kind(tmp_path):
    html = ask(make_client(FakeTracker(error=KeyError("anime")), tmp_path), "битва", "anime").text

    assert "Такого типа нет" in html


def test_an_unexpected_error_is_the_sentence_of_the_net(tmp_path):
    response = ask(make_client(FakeTracker(error=ValueError("boom")), tmp_path))

    assert response.status_code == 200 and "Не получилось. Попробуйте ещё раз" in response.text


# ---- the rows --------------------------------------------------------------------------------------------------

def test_a_row_not_in_the_list_has_its_line_a_round_plus_and_the_link_to_its_look(tmp_path):
    response = ask(make_client(FakeTracker([DUNE]), tmp_path))

    html = response.text
    assert response.status_code == 200 and "<html" not in html
    row = row_of(html, "438631")
    assert '<span class="suggestion-main">' in row
    assert card_link(row, "movie", "438631") == "/search/preview?kind=movie&amp;id=438631&amp;q=%D0%B4%D1%8E%D0%BD%D0%B0"
    assert 'src="https://image.tmdb.org/t/p/w92/dune.jpg"' in row and 'loading="lazy"' in row
    assert '<span class="suggestion-name">Дюна</span>' in row and '<span class="suggestion-line">Dune · 2021</span>' in row
    assert in_list_line(row, "movie", "438631") == "" and side(row) == "+"
    assert add_buttons(html) == [("movie", "438631")]


def test_the_plus_is_a_round_button_with_its_drawing_its_word_and_an_answer_in_place(tmp_path):
    row = row_of(ask(make_client(FakeTracker([DUNE]), tmp_path)).text, "438631")

    form = re.search(r'<form class="suggestion-side"[^>]*>', row).group(0)
    assert 'method="post" action="/titles" hx-post="/titles" hx-target="this" hx-swap="outerHTML"' in form
    assert 'hx-disabled-elt="find button"' in form
    button = re.search(r'<button[^>]*>.*?</button>', row, re.S).group(0)
    assert 'class="round-button round-add" aria-label="Добавить" title="Добавить"' in button
    assert '<path d="M12 5v14M5 12h14"/>' in button  # the drawing `plus`
    assert '<input type="hidden" name="q" value="дюна">' in row


def test_a_row_in_the_list_is_the_link_to_its_card_with_its_status_and_the_chevron(tmp_path):
    row = row_of(ask(make_client(FakeTracker([DUNE_2]), tmp_path)).text, "693134")

    assert card_link(row, "movie", "693134") == "/titles/7"
    assert '<a class="suggestion-link" href="/titles/7"><span class="visually-hidden">Дюна: Часть вторая</span></a>' in row
    assert '<span class="suggestion-line">Dune: Part Two · 2024</span>' in row
    assert in_list_line(row, "movie", "693134") == "✓ В списке · Посмотрел"
    assert side(row) == "›" and "<form" not in row


def test_a_release_ahead_has_its_words_in_place_of_the_year(tmp_path):
    row = row_of(ask(make_client(FakeTracker([DUNE_3]), tmp_path)).text, "1170608")

    assert '<span class="suggestion-line">Dune: Part Three · выйдет 18 дек 2026</span>' in row


@pytest.mark.parametrize("original, year, line", [
    ("Дюна", 2021, "2021"),  # the name is its original
    ("", 2021, "2021"),
    ("Dune", None, "Dune"),
    ("", None, None),
])
def test_the_line_has_only_what_there_is(tmp_path, original, year, line):
    suggestion = Suggestion(TitleKind.MOVIE, "1", "Дюна", original, year)

    row = row_of(ask(make_client(FakeTracker([suggestion]), tmp_path)).text, "1")

    found = re.search(r'<span class="suggestion-line">(.*?)</span>', row)
    assert (found.group(1) if found else None) == line


def test_a_game_row_has_its_platforms(tmp_path):
    game = Suggestion(TitleKind.GAME, "1942", "Ведьмак 3", "The Witcher 3", 2015, details="ПК, PS4, Xbox One")

    html = ask(make_client(FakeTracker([game]), tmp_path), "ведьмак", "game").text

    assert '<span class="suggestion-platforms">ПК, PS4, Xbox One</span>' in html


def test_an_anime_suggestion_shows_the_shikimori_poster_as_it_is(tmp_path):
    html = ask(make_client(FakeTracker([JJK]), tmp_path), "битва", "anime").text

    assert 'src="https://shikimori.io/uploads/poster/animes/40748/a.jpeg"' in html and "🎌" in html


def test_at_most_ten_suggestions_are_shown(tmp_path):
    many = [Suggestion(TitleKind.MOVIE, str(n), f"Фильм {n}", "", 2000) for n in range(15)]

    html = ask(make_client(FakeTracker(many), tmp_path), "фильм").text

    assert len(rows(html)) == 10


def test_the_whole_page_with_a_query_comes_with_the_suggestions_without_htmx(tmp_path):
    tracker = FakeTracker([DUNE])
    client = make_client(tracker, tmp_path)

    html = client.get("/search", params={"kind": "series", "q": "дюна"}).text

    assert "<html" in html and add_buttons(html) == [("series", "438631")] and 'value="дюна"' in html
    assert tracker.searched == [(TitleKind.SERIES, "дюна")]
    assert checked(client.get("/search").text) == ["series"]  # a search from the page is remembered too


def test_a_name_with_tags_and_quotes_is_shown_as_text(tmp_path):
    html = ask(make_client(FakeTracker([NASTY]), tmp_path), "<script>").text

    assert "<script>" not in html and "onerror=y>" not in html
    assert "&lt;script&gt;" in html and "&#34;&gt;&lt;img" in html


# ---- «Добавить» ------------------------------------------------------------------------------------------------

def test_adding_through_htmx_keeps_the_page_the_side_becomes_remove_and_the_line_and_the_notice_come(tmp_path):
    tracker = FakeTracker()
    client = make_client(tracker, tmp_path)

    response = press_add(client)

    html = response.text
    assert response.status_code == 200 and "HX-Redirect" not in response.headers
    assert tracker.adds == [(TitleKind.MOVIE, "438631")]
    assert html.lstrip().startswith('<form class="suggestion-side" method="post" action="/search/remove"')
    assert '<input type="hidden" name="title_id" value="5">' in html and side(html) == "×"
    assert re.search(r'<span id="in-movie-438631" class="suggestion-in" hx-swap-oob="true">', html)
    assert in_list_line(html, "movie", "438631") == "✓ В списке · Хочу посмотреть"
    # the row opens its card at once
    assert re.search(r'<span id="to-movie-438631" class="suggestion-to" hx-swap-oob="true"><a class="suggestion-link" '
                     r'href="/titles/5"><span class="visually-hidden">Дюна</span></a></span>', html)
    assert '<div id="search-notice" hx-swap-oob="true">' in html
    assert notice_text(html) == "Добавлено в список: «Дюна»"
    assert 'id="menu"' not in html and "search-inbox" not in html
    assert "Добавлено" not in client.get("/search").text  # nothing waits for the next page


def test_the_cross_is_a_round_button_with_its_drawing_and_its_word(tmp_path):
    html = press_add(make_client(FakeTracker(), tmp_path)).text

    button = re.search(r'<button[^>]*>.*?</button>', html, re.S).group(0)
    assert 'class="round-button round-remove" aria-label="Убрать" title="Убрать"' in button
    assert '<path d="M7 7l10 10M17 7L7 17"/>' in button  # the drawing `cross`
    assert 'hx-post="/search/remove" hx-target="this" hx-swap="outerHTML"' in html


def test_a_title_with_seasons_to_mark_says_to_mark_them_in_the_card(tmp_path):
    client = make_client(FakeTracker(added=AddResult(5, True, "Укрытие"), seasons=[WatchableSeason(7, 1, False)]), tmp_path)

    html = press_add(client, "125988", "series").text

    assert notice_text(html) == "Добавлено в список: «Укрытие». Сезоны, которые уже посмотрели, отметьте в карточке"
    assert in_list_line(html, "series", "125988") == "✓ В списке · Хочу посмотреть"


def test_a_title_that_was_in_the_list_says_so_with_its_own_status_and_the_chevron_to_its_card(tmp_path):
    card = SimpleNamespace(kind=TitleKind.ANIME, status=TitleStatus.IN_PROGRESS, name="Магическая битва")
    client = make_client(FakeTracker(added=AddResult(3, created=False), card=card), tmp_path)

    html = press_add(client, "40748", "anime").text

    assert notice_text(html) == "Этот тайтл уже в списке"
    assert in_list_line(html, "anime", "40748") == "✓ В списке · Смотрю"
    assert re.search(r'<a class="suggestion-side suggestion-chevron" href="/titles/3"><span aria-hidden="true">›</span>', html)
    assert card_link(html, "anime", "40748") == "/titles/3" and "<form" not in html


def test_a_title_that_was_in_the_list_and_is_gone_meanwhile_gets_the_plus_again(tmp_path):
    client = make_client(FakeTracker(added=AddResult(3, created=False), card=None), tmp_path)

    html = press_add(client).text

    assert side(html) == "+" and in_list_line(html, "movie", "438631") == ""
    assert card_link(html, "movie", "438631").startswith("/search/preview?kind=movie&amp;id=438631&amp;q=")


def test_without_htmx_adding_goes_back_to_the_search_with_the_notice(tmp_path):
    client = make_client(FakeTracker([DUNE]), tmp_path)

    response = press_add(client, htmx=False)

    assert response.status_code == 303 and response.headers["location"] == "/search?kind=movie&q=%D0%B4%D1%8E%D0%BD%D0%B0"
    assert notice_text(client.get(response.headers["location"]).text) == "Добавлено в список: «Дюна»"


def test_adding_from_the_look_is_a_redirect_to_the_search_even_with_htmx(tmp_path):
    client = make_client(FakeTracker(), tmp_path)

    response = press_add(client, **{"from": "preview"})

    assert response.status_code == 303 and response.headers["location"].startswith("/search?kind=movie")
    assert notice_text(client.get("/search").text) == "Добавлено в список: «Дюна»"


@pytest.mark.parametrize("error, text", [
    (TitleNotFound("tmdb_movie:1"), "TMDb больше не знает этот тайтл. Поищите заново"),
    (failing(TimeoutError("slow")), "Не удалось связаться с TMDb. Попробуйте чуть позже"),
    (KeyError("movie"), "Такого типа нет"),
])
def test_what_went_wrong_with_adding_is_said_in_place_of_the_button(tmp_path, error, text):
    response = press_add(make_client(FakeTracker(error=error), tmp_path), "1")

    assert response.status_code == 200 and "HX-Redirect" not in response.headers
    assert without_icons(response.text).strip() == error_markup(text)


def test_without_htmx_what_went_wrong_goes_back_to_the_search_with_a_line(tmp_path):
    client = make_client(FakeTracker(error=TitleNotFound("x")), tmp_path)

    response = press_add(client, "1", htmx=False)

    assert response.status_code == 303 and response.headers["location"] == "/search?kind=movie&q=%D0%B4%D1%8E%D0%BD%D0%B0"
    assert "TMDb больше не знает этот тайтл" in client.get("/search").text


def test_adding_an_unknown_kind_does_not_reach_the_core(tmp_path):
    tracker = FakeTracker()

    response = press_add(make_client(tracker, tmp_path), "1", "book")

    assert "Такого типа нет" in response.text and tracker.adds == []


# ---- the memory of the adds ------------------------------------------------------------------------------------

def listed(title_id, external_id="438631"):
    """The suggestion of a title in the list."""
    return Suggestion(TitleKind.MOVIE, external_id, "Дюна", "Dune", 2021, title_id=title_id, status=TitleStatus.WANT)


def test_a_title_added_from_this_search_shows_the_cross_and_another_session_the_chevron(tmp_path):
    tracker = FakeTracker([listed(5)])
    client = make_client(tracker, tmp_path)
    press_add(client)

    mine = row_of(ask(client).text, "438631")
    other = row_of(ask(make_client(tracker, tmp_path)).text, "438631")

    assert side(mine) == "×" and card_link(mine, "movie", "438631") == "/titles/5"
    assert in_list_line(mine, "movie", "438631") == "✓ В списке · Хочу посмотреть"
    assert side(other) == "›"


def test_a_title_that_was_in_the_list_already_is_not_remembered(tmp_path):
    client = make_client(FakeTracker([listed(3)], added=AddResult(3, created=False), card=None), tmp_path)

    press_add(client)

    assert side(row_of(ask(client).text, "438631")) == "›"


def test_the_cross_shows_for_an_hour(tmp_path):
    clock = Clock()
    client = make_client(FakeTracker([listed(5)]), tmp_path, now=clock)
    press_add(client)

    clock.now = T0 + timedelta(hours=1)
    at_the_hour = side(row_of(ask(client).text, "438631"))
    clock.now = T0 + timedelta(hours=1, seconds=1)
    after = side(row_of(ask(client).text, "438631"))

    assert (at_the_hour, after) == ("×", "›")
    assert press_remove(client).text.count("Убрать можно только что добавленный тайтл") == 1  # gone for «Убрать» too


def test_twenty_adds_are_kept_the_newest_first(tmp_path):
    tracker = FakeTracker()
    client = make_client(tracker, tmp_path)
    for number in range(1, ADDED_KEPT + 2):
        tracker.added = AddResult(number, created=True, name=f"Фильм {number}")
        press_add(client, str(number))
    tracker.suggestions = [listed(1, "1"), listed(2, "2"), listed(ADDED_KEPT + 1, str(ADDED_KEPT + 1))]

    html = ask(client).text

    assert [side(row_of(html, i)) for i in ("1", "2", str(ADDED_KEPT + 1))] == ["›", "×", "×"]


# ---- «Убрать» --------------------------------------------------------------------------------------------------

def test_remove_deletes_a_title_just_added_and_the_row_gets_the_plus_again(tmp_path):
    tracker = FakeTracker([listed(5)])
    client = make_client(tracker, tmp_path)
    press_add(client)

    response = press_remove(client)

    html = response.text
    assert response.status_code == 200 and tracker.deleted == [5]
    assert html.lstrip().startswith('<form class="suggestion-side" method="post" action="/titles"') and side(html) == "+"
    assert '<input type="hidden" name="external_id" value="438631">' in html
    assert re.search(r'<span id="in-movie-438631" class="suggestion-in" hx-swap-oob="true"></span>', html)
    assert card_link(html, "movie", "438631").startswith("/search/preview?kind=movie&amp;id=438631&amp;")  # the look again
    assert 'hx-swap-oob="true"><a class="suggestion-link" href="/search/preview?' in html
    assert notice_text(html) == "Убрано из списка: «Дюна»"
    assert side(row_of(ask(client).text, "438631")) == "›"  # the entry left the memory


def test_remove_refuses_a_title_not_added_from_this_search_and_deletes_nothing(tmp_path):
    tracker = FakeTracker()
    client = make_client(tracker, tmp_path)

    refused = press_remove(client, "7")
    garbage = press_remove(client, "x7")

    text = "Убрать можно только что добавленный тайтл — удалите его в карточке"
    assert without_icons(refused.text).strip() == error_markup(text) == without_icons(garbage.text).strip()
    assert tracker.deleted == []


def test_remove_of_a_title_already_gone_says_so_and_forgets_it(tmp_path):
    tracker = FakeTracker(gone=True)
    client = make_client(tracker, tmp_path)
    press_add(client)

    html = press_remove(client).text

    assert notice_text(html) == "Тайтла уже нет в списке" and side(html) == "+"
    assert "Убрать можно только" in press_remove(client).text


def test_without_htmx_remove_goes_back_to_the_search_with_the_notice(tmp_path):
    client = make_client(FakeTracker(), tmp_path)
    press_add(client)

    response = press_remove(client, htmx=False)

    assert response.status_code == 303 and response.headers["location"] == "/search?kind=movie&q=%D0%B4%D1%8E%D0%BD%D0%B0"
    assert notice_text(client.get("/search").text) == "Убрано из списка: «Дюна»"


def test_a_deletion_that_failed_can_be_pressed_again(tmp_path, monkeypatch):
    tracker = FakeTracker()
    client = make_client(tracker, tmp_path)
    press_add(client)

    async def locked(title_id):
        raise RuntimeError("database is locked")

    with monkeypatch.context() as broken:
        broken.setattr(tracker, "delete_title", locked)
        assert "Не получилось" in press_remove(client).text

    assert notice_text(press_remove(client).text) == "Убрано из списка: «Дюна»"


def test_a_spoiled_memory_in_the_session_counts_as_none(tmp_path):
    """A browser cannot write the signed session itself; the reading is still careful with what it finds there."""
    from app.web import recent_adds

    class Request:
        session = {recent_adds.ADDED_KEY: [[5, int(T0.timestamp())], "x", [0, 1], [6, "y"], [7]]}

    request = Request()
    original = recent_adds._now
    recent_adds._now = lambda request: int(T0.timestamp())
    try:
        assert recent_adds.ids(request) == {5}
        assert request.session[recent_adds.ADDED_KEY] == [[5, int(T0.timestamp())]]
    finally:
        recent_adds._now = original


# ---- the guard ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method, address", [
    ("get", "/search"), ("get", "/search?kind=movie&q=дюна"), ("get", "/search/suggestions?kind=movie&q=дюна"),
    ("post", "/titles"), ("post", "/search/remove"),
])
def test_the_search_is_closed_without_the_sign_in(tmp_path, method, address):
    tracker = FakeTracker([DUNE])
    app = create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "s", tracker=tracker)
    client = TestClient(app, follow_redirects=False)

    data = {"kind": "movie", "external_id": "1", "title_id": "1"}
    response = getattr(client, method)(address, **({"data": data} if method == "post" else {}))

    assert response.status_code in (303, 401) and tracker.searched == [] and tracker.adds == [] and tracker.deleted == []


@pytest.mark.parametrize("address", ["/titles", "/search/remove"])
def test_a_press_from_a_foreign_page_is_refused(tmp_path, address):
    tracker = FakeTracker()
    client = make_client(tracker, tmp_path)

    response = client.post(
        address, data={"kind": "movie", "external_id": "1", "title_id": "5"}, headers={"Origin": "https://evil.example"}
    )

    assert response.status_code == 403 and tracker.adds == [] and tracker.deleted == []


# ---- on the real core ------------------------------------------------------------------------------------------

class FakeSender:
    async def send(self, message, actions=()):
        pass


class SlowSource:
    """A movie source that takes a moment to answer, so two presses are both waiting for it at once."""

    source_key = "tmdb_movie"

    def __init__(self):
        self.snapshots = 0

    async def suggest(self, query):
        return [Suggestion(TitleKind.MOVIE, "1", "Дюна", "Dune", 2021, poster_path="/dune.jpg")]

    async def snapshot(self, external_id):
        self.snapshots += 1
        for _ in range(100):  # until both presses are inside (5 s at most): a fixed pause failed on a busy PC (9.2b)
            if self.snapshots >= 2:
                break
            await asyncio.sleep(0.05)
        return MovieSnapshot(external_id="1", name="Дюна", original_name="Dune", year=2021)


class SeriesSource:
    source_key = "tmdb_tv"

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        season = Season(1, "Сезон 1", 2, (Episode(1, datetime(2025, 1, 1)), Episode(2, datetime(2025, 1, 8))))
        return SeriesSnapshot(external_id=external_id, name="Сериал", original_name="Show", year=2025, seasons=[season])


def real_tracker():
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: T0, sender=FakeSender(),
        sources={"movie": SlowSource(), "series": SeriesSource()},
    )


def test_two_presses_at_once_on_the_real_core_make_one_title(tmp_path):
    tracker = real_tracker()
    app = create_web_app(health=Health().report, password=PASSWORD, secret_file=tmp_path / "s", tracker=tracker)

    async def both():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            assert (await client.post("/login", data={"password": PASSWORD})).status_code == 303
            press = {"data": {"kind": "movie", "external_id": "1"}, "headers": HTMX}
            return await asyncio.gather(client.post("/titles", **press), client.post("/titles", **press))

    answers = asyncio.run(both())

    assert sorted(notice_text(answer.text) for answer in answers) == ["Добавлено в список: «Дюна»", "Этот тайтл уже в списке"]
    assert tracker.sources[TitleKind.MOVIE].snapshots == 2  # both waited for the source
    assert [t.id for t in asyncio.run(tracker.list_titles())] == [1]


def test_a_title_added_and_removed_on_the_real_core(tmp_path):
    tracker = real_tracker()
    client = make_client(tracker, tmp_path)

    before = ask(client).text
    press_add(client, "1")
    after = ask(client).text
    press_remove(client, "1", "1")
    removed = ask(client).text

    assert add_buttons(before) == [("movie", "1")]
    assert side(row_of(after, "1")) == "×" and in_list_line(after, "movie", "1") == "✓ В списке · Хочу посмотреть"
    assert add_buttons(removed) == [("movie", "1")] and asyncio.run(tracker.list_titles()) == []


def test_without_htmx_the_search_after_adding_a_series_says_to_mark_the_seasons_in_the_card(tmp_path):
    client = make_client(real_tracker(), tmp_path)

    response = client.post("/titles", data={"kind": "series", "external_id": "10"})
    page = client.get(response.headers["location"]).text

    assert notice_text(page) == "Добавлено в список: «Сериал». Сезоны, которые уже посмотрели, отметьте в карточке"


def test_the_search_after_adding_a_film_has_only_the_line_added(tmp_path):
    client = make_client(real_tracker(), tmp_path)

    response = client.post("/titles", data={"kind": "movie", "external_id": "1"})

    assert notice_text(client.get(response.headers["location"]).text) == "Добавлено в список: «Дюна»"
