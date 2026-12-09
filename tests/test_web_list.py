"""The list in the browser: the heading with «⋯», the search card (the field, the filter icon with its badge, the chips of
the chosen, the panel of filters with counts, the row «Выход» and «По выходу»), the rows «год · статус» with the date
pill of the next release, the empty cards, the out-of-band pieces of the
results, the mode of choosing and deleting several titles at once. On the real core (rows put straight into the database); the presses go through the web
app."""

import logging
import re
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.runtime import Health
from app.tracker import movie_events, scores
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.games import GameState, Release
from app.tracker.models import ExternalId, SourceSnapshot, Title, TitleKind, TitleStatus
from app.tracker.platforms import WORLD
from app.tracker.release_dates import ReleaseDate
from app.web import create_web_app
from app.web.posters import image_sources
from web_helpers import menu_item, notice_text

PASSWORD = "correct horse battery"
T0 = datetime(2026, 10, 24, 12, 0)
HTMX = {"HX-Request": "true"}


class FakeSender:
    async def send(self, message, actions=()):
        pass


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory):
    return Tracker(session_factory, clock=lambda: T0.replace(tzinfo=timezone.utc), sender=FakeSender())


@pytest.fixture
def client(tracker, tmp_path):
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(
        health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker,
        image_sources=image_sources("https://shikimori.io"),
    )
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def put(session_factory, name, kind=TitleKind.MOVIE, status=TitleStatus.WANT, minutes=0, poster=None, year=None):
    with session_factory() as session:
        title = Title(
            kind=kind, name=name, original_name=name, genres=[], status=status, tracking_enabled=True, year=year,
            added_at=T0 + timedelta(minutes=minutes), status_changed_at=T0, poster_path=poster,
        )
        session.add(title)
        session.commit()
        return title.id


def shown(html):
    """The names of the rows, top to bottom."""
    return re.findall(r'<span class="list-name">([^<]*?)(?: <span class="list-tag">|</span>)', html)


LINK = r'<a href="([^"]*)" hx-get="([^"]*)" hx-target="#results"( aria-current="true")?>([^<]*?)(?: <span class="count">(\d+)</span>)?</a>'


def links(html, label):
    """The addresses of the filter links with this label (one per row of filters that has it)."""
    return [a.replace("&amp;", "&") for a, _, _, text, _ in re.findall(LINK, html) if text == label]


def current(html):
    """The labels of the filter links that are marked as chosen."""
    return [text for _, _, chosen, text, _ in re.findall(LINK, html) if chosen]


def counts(html, row):
    """The links of a row of filters that are shown, with their counts: {"Все": 5, …}."""
    nav = re.search(r'<nav class="filters" aria-label="%s">(.*?)</nav>' % row, html, re.S).group(1)
    return {text: int(count) for _, _, _, text, count in re.findall(LINK, nav)}


def chips(html):
    """The chips of the line of the chosen: (label, address, the address HTMX asks for)."""
    line = re.search(r'<div id="list-picked" class="picked"[^>]*>(.*?)</div>', html, re.S).group(1)
    found = re.findall(r'<a href="([^"]*)" hx-get="([^"]*)" hx-target="#results"><span>([^<]*)<span', line)
    return [(label, a.replace("&amp;", "&"), b.replace("&amp;", "&")) for a, b, label in found]


def icon(html):
    """The filter icon: (the words for a screen reader, the badge or None, filled)."""
    label = re.search(r'<label id="list-filter-icon" class="filter-icon( chosen)?" for="list-filters-open"[^>]*>(.*?)</label>', html, re.S)
    words = re.search(r'<span class="visually-hidden">([^<]*)</span>', label.group(2)).group(1)
    badge = re.search(r'<span class="filter-badge" aria-hidden="true">(\d+)</span>', label.group(2))
    return words, badge and int(badge.group(1)), bool(label.group(1))


def remaining(session_factory):
    with session_factory() as session:
        return sorted(session.scalars(select(Title.name)))


@pytest.fixture
def mixed(session_factory):
    """A film, a series, a dropped series, an anime and a watched film, added in this order."""
    return {
        "dune": put(session_factory, "Дюна", minutes=0, year=2021, poster="/dune.jpg"),
        "boys": put(session_factory, "Пацаны", TitleKind.SERIES, TitleStatus.IN_PROGRESS, minutes=1),
        "quit": put(session_factory, "Бросил сериал", TitleKind.SERIES, TitleStatus.DROPPED, minutes=2),
        "jjk": put(session_factory, "Магическая битва", TitleKind.ANIME, TitleStatus.WAITING, minutes=3),
        "seen": put(session_factory, "Аватар", TitleKind.MOVIE, TitleStatus.WATCHED, minutes=4),
    }


@pytest.fixture
def games_too(session_factory, mixed):
    """`mixed` and three games: Ведьмак 3 (want), Киберпанк (playing), Ведьмак 2 (completed, in the archive)."""
    put(session_factory, "Ведьмак 3", TitleKind.GAME, TitleStatus.WANT, minutes=5)
    put(session_factory, "Киберпанк", TitleKind.GAME, TitleStatus.IN_PROGRESS, minutes=6)
    put(session_factory, "Ведьмак 2", TitleKind.GAME, TitleStatus.COMPLETED, minutes=7)


# ---- the page ----------------------------------------------------------------------------------------------------

def test_the_list_opens_without_the_archive_newest_first(client, mixed):
    page = client.get("/list")

    assert page.status_code == 200 and '<h1 class="page-heading">Список</h1>' in page.text
    assert shown(page.text) == ["Магическая битва", "Пацаны", "Дюна"]
    assert current(page.text) == ["Все", "Все", "Все", "Сначала новые"]
    assert page.text.count('aria-current="page"') == 1  # the menu: the list


def test_the_heading_row_is_seen_on_the_pc_and_has_the_menu(client, mixed):
    html = client.get("/list?kind=series&status=all").text

    assert '<div class="page-top page-top-seen"><h1 class="page-heading">Список</h1>' in html
    assert '<button type="button" class="more-button list-more-button" popovertarget="list-menu" aria-label="Ещё">' in html
    menu = re.search(r'<div id="list-menu" class="card-menu list-menu" popover>(.*?)</div>', html, re.S).group(1)
    assert '<a class="card-menu-item" href="/list?kind=series&amp;status=all&amp;select=1">' in menu
    assert "<span>Выбрать и удалить несколько</span>" in menu


def test_the_other_pages_keep_their_heading_row_hidden_on_the_pc(client, mixed):
    html = client.get("/archive").text

    assert '<div class="page-top"><h1 class="page-heading">Архив</h1></div>' in html


def test_the_search_card_has_the_field_the_button_and_the_filter_icon(client, mixed):
    html = client.get("/list").text
    card = re.search(r'<section class="card search-card">(.*?)</section>', html, re.S).group(1)

    assert '<label class="visually-hidden" for="title-query">Название</label>' in card
    assert 'placeholder="Название"' in card and '<button type="submit">Найти</button>' in card
    # the box is outside every part HTMX replaces, and the icon is its label
    assert '<input class="filter-toggle visually-hidden" type="checkbox" id="list-filters-open" aria-controls="list-panel">' in card
    assert icon(html) == ("Фильтры", None, False)
    assert '<div id="list-panel" class="filter-panel">' in card and "Показано" not in html


def test_no_shown_line_anywhere(client, games_too):
    for address in ("/list", "/list?status=all", "/list?select=1", "/list?q=ведьм"):
        assert "Показано" not in client.get(address).text


# ---- the rows ----------------------------------------------------------------------------------------------------

def test_a_row_is_one_link_to_the_card_with_poster_name_and_year_with_status(client, mixed):
    html = client.get("/list").text

    row = re.search(r'<a class="list-link" href="/titles/%d">(.*?)</a>' % mixed["dune"], html, re.S).group(1)
    assert "https://image.tmdb.org/t/p/w92/dune.jpg" in row and 'loading="lazy"' in row
    assert 'class="poster-icon" aria-hidden="true">🎬' in row  # the kind's icon stays in the poster's frame …
    assert '<span class="list-name">Дюна</span>' in row  # … and goes from before the name
    assert '<span class="list-line">2021 · Хочу посмотреть</span>' in row
    assert "row-status" not in row and "list-side" not in row  # no score, no deal: nothing at the right


def test_a_title_without_a_year_has_the_status_alone(client, mixed):
    html = client.get("/list?kind=series").text

    assert '<span class="list-line">Смотрю</span>' in html


def test_a_row_shows_the_tag_the_score_and_the_deal(client, session_factory, monkeypatch):
    put(session_factory, "Кровь и вино", TitleKind.GAME, year=2016)
    real = Tracker.list_titles

    async def with_marks(self, *args, **kwargs):
        from dataclasses import replace as changed
        return [changed(t, tag="дополнение", score=9, score_by_seasons=True, mark="−45 %") for t in await real(self, *args, **kwargs)]

    monkeypatch.setattr(Tracker, "list_titles", with_marks)

    html = client.get("/list").text

    assert '<span class="list-name">Кровь и вино <span class="list-tag">дополнение</span></span>' in html
    assert '<span class="list-side"><span class="list-score">ср. %s</span><span class="deal">−45 %%</span></span>' % scores.label(9) in html
    assert shown(html) == ["Кровь и вино"]


def test_a_row_without_a_poster_has_the_icon_of_its_kind(client, mixed):
    html = client.get("/list?kind=anime").text

    assert 'class="poster-icon" aria-hidden="true">🎌' in html and "<img" not in html


def test_the_whole_list_shows_the_archive_too(client, mixed):
    page = client.get("/list?status=all")

    assert shown(page.text) == ["Аватар", "Магическая битва", "Бросил сериал", "Пацаны", "Дюна"]
    assert current(page.text) == ["Все", "Весь список", "Все", "Сначала новые"]


def test_by_name_is_alphabetical(client, mixed):
    page = client.get("/list?status=all&order=name")

    assert shown(page.text) == ["Аватар", "Бросил сериал", "Дюна", "Магическая битва", "Пацаны"]
    assert current(page.text) == ["Все", "Весь список", "Все", "По названию"]


@pytest.mark.parametrize(
    "query, expected",
    [
        ("kind=movie", ["Дюна"]),
        ("kind=series", ["Пацаны"]),
        ("kind=anime", ["Магическая битва"]),
        ("kind=series&status=all", ["Бросил сериал", "Пацаны"]),
        ("status=dropped", ["Бросил сериал"]),
        ("status=watched", ["Аватар"]),
        ("status=want", ["Дюна"]),
        ("status=in_progress", ["Пацаны"]),
        ("status=waiting", ["Магическая битва"]),
        ("status=to_finish", []),
    ],
)
def test_each_filter_shows_its_rows(client, mixed, query, expected):
    assert shown(client.get(f"/list?{query}").text) == expected


def test_the_core_is_asked_once_for_every_found_title(client, mixed, monkeypatch):
    asked = []
    real = Tracker.list_titles

    async def counting(self, *args, **kwargs):
        asked.append((args, kwargs))
        return await real(self, *args, **kwargs)

    monkeypatch.setattr(Tracker, "list_titles", counting)

    client.get("/list?kind=series&status=dropped&order=name&q=с")

    assert len(asked) == 1 and asked[0][1]["query"] == "с" and asked[0][1]["order"].value == "name"
    assert not asked[0][0] and set(asked[0][1]) == {"query", "order"}  # no kind, no statuses: all of them


@pytest.mark.parametrize("query", ["kind=book", "status=foo", "out=maybe", "order=sideways", "order=score", "kind=&status=&order=&out=", "select=maybe"])
def test_a_value_nobody_knows_counts_as_none(client, mixed, query):
    page = client.get(f"/list?{query}")

    assert page.status_code == 200 and shown(page.text) == ["Магическая битва", "Пацаны", "Дюна"]
    assert current(page.text) == ["Все", "Все", "Все", "Сначала новые"]


# ---- the links ---------------------------------------------------------------------------------------------------

def test_the_filter_links_change_one_thing_and_keep_the_others(client, mixed):
    html = client.get("/list?kind=series&status=all&order=name").text

    # «Все» of the kinds, then «Все» of the statuses, then «Все» of «Выход» (chosen: it stays)
    assert links(html, "Все") == [
        "/list?status=all&order=name", "/list?kind=series&order=name", "/list?kind=series&status=all&order=name",
    ]
    assert links(html, "Фильмы") == ["/list?kind=movie&status=all&order=name"]
    assert links(html, "Аниме") == ["/list?kind=anime&status=all&order=name"]
    assert links(html, "Бросил") == ["/list?kind=series&status=dropped&order=name"]
    assert links(html, "Сначала новые") == ["/list?kind=series&status=all"]
    assert current(html) == ["Сериалы", "Весь список", "Все", "По названию"]
    # a second press on a chosen link puts its row back: the kind to «Все», the status to «Все», the order to the first
    assert links(html, "Сериалы") == ["/list?status=all&order=name"]
    assert links(html, "Весь список") == ["/list?kind=series&order=name"]
    assert links(html, "По названию") == ["/list?kind=series&status=all"]


def test_a_link_is_an_htmx_request_of_the_results_with_the_same_parameters(client, mixed):
    html = client.get("/list?kind=series&q=пац").text

    found = {text: (a.replace("&amp;", "&"), b.replace("&amp;", "&")) for a, b, _, text, _ in re.findall(LINK, html)}
    assert found["Смотрю, играю"] == ("/list?kind=series&status=in_progress&q=%D0%BF%D0%B0%D1%86",
                                      "/list/results?kind=series&status=in_progress&q=%D0%BF%D0%B0%D1%86")


def test_the_default_list_has_clean_links_and_every_status_in_order(client, games_too, session_factory):
    put(session_factory, "Досмотреть бы", TitleKind.SERIES, TitleStatus.TO_FINISH, minutes=9)

    html = client.get("/list").text

    assert links(html, "Все") == ["/list", "/list", "/list"] and links(html, "Сначала новые") == ["/list"]
    assert links(html, "Посмотрел") == ["/list?status=watched"]
    assert list(counts(html, "Статус")) == [
        "Все", "Хочу", "Смотрю, играю", "Жду новый сезон", "Досмотреть", "Посмотрел", "Прошёл", "Бросил", "Весь список",
    ]


def test_the_links_do_not_carry_the_mode_of_choosing(client, mixed):
    html = client.get("/list?select=1").text

    assert "select" not in "".join(links(html, "Фильмы") + links(html, "По названию"))


# ---- the counts (3.3) and the hidden zeros (2.5) -----------------------------------------------------------------

def test_each_link_counts_what_its_press_would_show(client, games_too):
    html = client.get("/list").text

    assert counts(html, "Тип") == {"Все": 5, "Фильмы": 1, "Сериалы": 1, "Аниме": 1, "Игры": 2}
    assert counts(html, "Статус") == {
        "Все": 5, "Хочу": 2, "Смотрю, играю": 2, "Жду новый сезон": 1, "Посмотрел": 1, "Прошёл": 1, "Бросил": 1,
        "Весь список": 8,
    }  # «Досмотреть» has no title: hidden
    assert "Сначала новые</a>" in html and 'count">' not in re.search(r'aria-label="Порядок">(.*?)</nav>', html, re.S).group(1)


def test_a_chosen_kind_counts_the_statuses_and_hides_the_empty_ones(client, games_too):
    html = client.get("/list?kind=game").text

    assert counts(html, "Тип") == {"Все": 5, "Фильмы": 1, "Сериалы": 1, "Аниме": 1, "Игры": 2}
    assert counts(html, "Статус") == {"Все": 2, "Хочу": 1, "Смотрю, играю": 1, "Прошёл": 1, "Весь список": 3}
    assert shown(html) == ["Киберпанк", "Ведьмак 3"]


def test_a_chosen_status_counts_the_kinds(client, games_too):
    html = client.get("/list?status=all").text

    assert counts(html, "Тип") == {"Все": 8, "Фильмы": 2, "Сериалы": 2, "Аниме": 1, "Игры": 3}


def test_the_search_counts_in_every_link(client, games_too):
    html = client.get("/list?q=ведьм").text

    assert counts(html, "Тип") == {"Все": 1, "Игры": 1}
    assert counts(html, "Статус") == {"Все": 1, "Хочу": 1, "Прошёл": 1, "Весь список": 2}


def test_a_chosen_link_with_nothing_behind_it_stays_with_0(client, games_too):
    html = client.get("/list?q=ведьм&kind=movie&status=dropped").text

    assert counts(html, "Тип") == {"Все": 0, "Фильмы": 0}  # no dropped title is found: «Игры» is hidden
    assert counts(html, "Статус") == {"Все": 0, "Бросил": 0}


def test_a_search_that_finds_nothing_keeps_every_all_and_the_chosen(client, games_too):
    html = client.get("/list?q=никогда&kind=game").text

    assert counts(html, "Тип") == {"Все": 0, "Игры": 0} and counts(html, "Статус") == {"Все": 0}
    assert icon(html) == ("Фильтры, выбрано 1", 1, True)


# ---- the chips and the badge (2.4, 3.4) --------------------------------------------------------------------------

def test_nothing_chosen_has_no_chips_and_no_badge(client, mixed):
    html = client.get("/list?q=дюн").text

    assert chips(html) == [] and '<div id="list-picked" class="picked"></div>' in html
    assert icon(html) == ("Фильтры", None, False)


def test_a_chip_per_chosen_row_in_order_resets_its_row_and_keeps_the_search(client, games_too):
    html = client.get("/list?order=name&status=want&q=ведьм&kind=game").text
    q = "q=%D0%B2%D0%B5%D0%B4%D1%8C%D0%BC"

    assert chips(html) == [
        ("Игры", f"/list?status=want&order=name&{q}", f"/list/results?status=want&order=name&{q}"),
        ("Хочу", f"/list?kind=game&order=name&{q}", f"/list/results?kind=game&order=name&{q}"),
        ("По названию", f"/list?kind=game&status=want&{q}", f"/list/results?kind=game&status=want&{q}"),
    ]
    assert icon(html) == ("Фильтры, выбрано 3", 3, True)


@pytest.mark.parametrize(
    "query, labels",
    [
        ("kind=anime", ["Аниме"]),
        ("status=all", ["Весь список"]),
        ("status=to_finish", ["Досмотреть"]),
        ("order=name", ["По названию"]),
        ("kind=movie&status=watched", ["Фильмы", "Посмотрел"]),
        ("kind=series&order=name", ["Сериалы", "По названию"]),
    ],
)
def test_the_badge_counts_the_chosen_rows(client, mixed, query, labels):
    html = client.get(f"/list?{query}").text

    assert [label for label, _, _ in chips(html)] == labels
    count = len(labels)
    assert icon(html) == (f"Фильтры, выбрано {count}", count, True)


# ---- «Выход», «По выходу» and the date pill (ticket 10) -------------------------------------------------------------

def put_state(session_factory, title_id, source, state):
    with session_factory() as session:
        session.add(ExternalId(title_id=title_id, source=source, external_id=str(title_id), role="primary"))
        session.add(SourceSnapshot(title_id=title_id, source=source, state=state, observed_at=T0))
        session.commit()


@pytest.fixture
def dated(session_factory):
    """Today is 24 October 2026: a film tomorrow, a film next March, a game in January 2027, a film out on 20 October
    with nothing ahead, a series without any date."""
    tomorrow = put(session_factory, "Скоро", minutes=0)
    put_state(session_factory, tomorrow, "tmdb_movie", movie_events.MovieDates(date(2026, 10, 25), None).to_state())
    march = put(session_factory, "Потом", minutes=1)
    put_state(session_factory, march, "tmdb_movie", movie_events.MovieDates(date(2027, 3, 12), None).to_state())
    january = put(session_factory, "Игра", TitleKind.GAME, minutes=2)
    release = Release(platform=6, region=WORLD, type="full", date=ReleaseDate.parse("2027-01"))
    put_state(session_factory, january, "igdb", GameState(platforms=(6,), releases=(release,)).state())
    out = put(session_factory, "Вышел", minutes=3)
    put_state(session_factory, out, "tmdb_movie", movie_events.MovieDates(date(2026, 10, 1), date(2026, 10, 20)).to_state())
    put(session_factory, "Без дат", TitleKind.SERIES, minutes=4)


def pills(html):
    """The date pills of the rows, top to bottom: (name, words, grey)."""
    found = re.findall(r'<span class="list-name">([^<]*?)</span>.*?</a>', html, re.S)
    rows = re.findall(r'<li class="list-row">(.*?)</li>', html, re.S)
    result = []
    for name, row in zip(found, rows):
        pill = re.search(r'<span class="pill when( rough)?">([^<]*)</span>', row)
        result.append((name, pill.group(2), bool(pill.group(1))) if pill else (name, "", False))
    return result


@pytest.mark.parametrize("query", ["", "?order=name", "?order=release", "?status=all"])
def test_every_row_with_a_next_release_has_the_date_pill_in_every_order(client, dated, query):
    found = dict((name, (words, grey)) for name, words, grey in pills(client.get(f"/list{query}").text))

    assert found == {
        "Скоро": ("завтра", False), "Потом": ("12 мар 2027", False), "Игра": ("янв 2027", True),
        "Вышел": ("", False), "Без дат": ("", False),
    }


def test_the_row_out_counts_and_filters(client, dated):
    html = client.get("/list").text

    assert counts(html, "Выход") == {"Все": 5, "Вышло": 1, "Не вышло": 4}
    assert links(html, "Вышло") == ["/list?out=yes"] and links(html, "Не вышло") == ["/list?out=no"]
    assert shown(client.get("/list?out=yes").text) == ["Вышел"]
    assert shown(client.get("/list?out=no").text) == ["Без дат", "Игра", "Потом", "Скоро"]


def test_the_out_row_counts_with_the_other_rows_chosen_and_they_count_with_it(client, dated):
    html = client.get("/list?kind=movie&out=no").text

    assert counts(html, "Выход") == {"Все": 3, "Вышло": 1, "Не вышло": 2}
    assert counts(html, "Тип") == {"Все": 4, "Фильмы": 2, "Сериалы": 1, "Игры": 1}
    assert current(html) == ["Фильмы", "Все", "Не вышло", "Сначала новые"]
    assert links(html, "Не вышло") == ["/list?kind=movie"]  # a second press: «Все»


def test_a_chosen_out_is_a_chip_that_resets_it(client, dated):
    html = client.get("/list?kind=movie&out=yes&order=release").text

    assert [(label, address) for label, address, _ in chips(html)] == [
        ("Фильмы", "/list?out=yes&order=release"), ("Вышло", "/list?kind=movie&order=release"),
        ("По выходу", "/list?kind=movie&out=yes"),
    ]
    assert icon(html) == ("Фильтры, выбрано 3", 3, True)


def test_by_release_is_in_the_order_row_and_orders_the_rows(client, dated):
    html = client.get("/list?order=release").text

    nav = re.search(r'aria-label="Порядок">(.*?)</nav>', html, re.S).group(1)
    assert [text for _, _, _, text, _ in re.findall(LINK, nav)] == ["Сначала новые", "По названию", "По выходу"]
    assert current(html) == ["Все", "Все", "Все", "По выходу"]
    assert shown(html) == ["Скоро", "Игра", "Потом", "Вышел", "Без дат"]


def test_the_search_keeps_the_out_filter_and_the_results_carry_it(client, dated):
    html = client.get("/list/results?out=yes&q=в", headers=HTMX).text

    assert shown(html) == ["Вышел"]
    assert '<input type="hidden" name="out" value="yes">' in html


# ---- the empty states --------------------------------------------------------------------------------------------

def test_an_empty_list_says_so_and_points_to_the_search(client):
    html = client.get("/list").text

    assert '<p class="card list-empty">В списке пока ничего нет. <a href="/search">Найдите тайтл в Поиске</a></p>' in html
    assert "Показано" not in html and 'class="list-rows' not in html


def test_a_filter_nothing_fits_says_so_and_resets_to_all(client, mixed):
    html = client.get("/list?kind=movie&status=dropped&order=name").text

    assert '<p class="card list-empty">Под этот фильтр ничего не подходит. <a href="/list?order=name">Сбросить фильтры</a></p>' in html


def test_the_reset_of_the_filters_keeps_the_search(client, games_too):
    html = client.get("/list?q=ведьм&kind=movie").text

    assert '<a href="/list?q=%D0%B2%D0%B5%D0%B4%D1%8C%D0%BC">Сбросить фильтры</a>' in html


def test_a_search_that_finds_nothing_says_so_and_resets_the_search(client, mixed):
    html = client.get("/list?q=никогда&kind=series").text

    assert '<p class="card list-empty">Ничего не нашлось по запросу «никогда». <a href="/list?kind=series">Сбросить поиск</a></p>' in html
    assert '<section class="card search-card">' in html  # the search card stays above it


def test_a_list_with_only_archive_titles_does_not_say_it_is_empty_and_resets_to_the_whole_list(client, session_factory):
    put(session_factory, "Аватар", status=TitleStatus.WATCHED)

    html = client.get("/list").text

    assert "Под этот фильтр ничего не подходит" in html and "пока ничего нет" not in html
    assert '<a href="/list?status=all">Сбросить фильтры</a>' in html  # «Все» would show nothing again


def test_a_filter_on_an_empty_list_says_the_list_is_empty(client):
    assert "В списке пока ничего нет." in client.get("/list?kind=anime").text


# ---- the answers of the results (3.5) ----------------------------------------------------------------------------

def test_the_results_carry_the_pieces_of_the_search_card_out_of_band(client, games_too):
    answer = client.get("/list/results", params={"kind": "game", "q": "ведьм"}, headers=HTMX)
    html = answer.text

    assert "<html" not in html and answer.headers["HX-Push-Url"] == "/list?kind=game&q=%D0%B2%D0%B5%D0%B4%D1%8C%D0%BC"
    for piece in ('<div id="list-more" class="list-more" hx-swap-oob="true">',
                  '<label id="list-filter-icon" class="filter-icon chosen" for="list-filters-open" hx-swap-oob="true">',
                  '<div id="list-picked" class="picked" hx-swap-oob="true">',
                  '<div id="list-panel" class="filter-panel" hx-swap-oob="true">',
                  '<div id="list-form-hidden" class="form-hidden" hx-swap-oob="true"><input type="hidden" name="kind" value="game"></div>'):
        assert piece in html
    assert counts(html, "Статус") == {"Все": 1, "Хочу": 1, "Прошёл": 1, "Весь список": 2}
    assert chips(html) == [("Игры", "/list?q=%D0%B2%D0%B5%D0%B4%D1%8C%D0%BC", "/list/results?q=%D0%B2%D0%B5%D0%B4%D1%8C%D0%BC")]
    assert 'id="list-filters-open"' not in html  # the box is never replaced: the panel stays as it was
    assert shown(html) == ["Ведьмак 3"]


def test_the_page_draws_the_pieces_in_place(client, mixed):
    assert "hx-swap-oob" not in client.get("/list?kind=series").text


def test_without_htmx_the_results_are_the_page(client, mixed):
    answer = client.get("/list/results", params={"kind": "series", "status": "all"})

    assert answer.status_code == 303 and answer.headers["location"] == "/list?kind=series&status=all"


# ---- the text is text --------------------------------------------------------------------------------------------

def test_a_name_with_markup_is_text_in_the_list_and_in_the_question(client, session_factory):
    evil = put(session_factory, '<script>alert("x")</script> & "кавычки"')

    page = client.get("/list").text
    selecting = client.get("/list?select=1").text
    question = client.get("/list/confirm", params={"id": evil}, headers=HTMX).text

    for html in (page, selecting, question):
        assert "<script>alert" not in html and "&lt;script&gt;alert" in html


# ---- the mode of choosing ----------------------------------------------------------------------------------------

def test_in_the_mode_of_choosing_a_row_is_a_check_mark_and_not_a_link(client, mixed):
    html = client.get("/list?select=1").text

    assert html.count('<input class="box" type="checkbox" name="id"') == 3 and 'class="list-link"' not in html
    assert f'name="id" value="{mixed["dune"]}"' in html and '<label class="list-pick">' in html
    assert '<p class="list-hint">Отметьте тайтлы, которые удалить</p>' in html
    assert 'hx-get="/list/selection"' in html and 'hx-trigger="change"' in html
    assert "Выбрать и удалить несколько" not in html and 'popovertarget="list-menu"' not in html  # no «⋯» in the mode
    assert '<div id="delete-bar" class="card delete-bar">' in html
    assert '<button type="button" class="danger" hx-get="/list/confirm"' in html and "disabled>Удалить выбранные (0)" in html
    assert '<a class="button-link" href="/list">Отмена</a>' in html


def test_the_mode_of_choosing_keeps_the_filters_in_the_form_and_the_cancel_link(client, mixed):
    html = client.get("/list?kind=series&status=all&order=name&select=1").text

    assert '<input type="hidden" name="kind" value="series">' in html
    assert '<input type="hidden" name="status" value="all">' in html and '<input type="hidden" name="order" value="name">' in html
    assert '<a class="button-link" href="/list?kind=series&amp;status=all&amp;order=name">Отмена</a>' in html


def test_the_link_into_the_mode_keeps_the_filters(client, mixed):
    html = client.get("/list?kind=series&status=all").text

    assert '<a class="card-menu-item" href="/list?kind=series&amp;status=all&amp;select=1">' in html


def test_the_button_without_a_script_is_in_noscript(client, mixed):
    html = client.get("/list?select=1").text

    assert '<noscript><button type="submit" form="selection-form">Удалить выбранные</button></noscript>' in html
    assert 'action="/list/confirm"' in html and 'id="selection-form"' in html


def test_nothing_to_choose_from_is_no_mode(client):
    html = client.get("/list?select=1").text

    assert "Удалить выбранные" not in html and "Отметьте тайтлы" not in html


def test_the_strip_says_how_many_are_ticked(client, mixed):
    one = client.get("/list/selection", params=[("id", mixed["dune"])], headers=HTMX)
    two = client.get("/list/selection", params=[("id", mixed["dune"]), ("id", mixed["boys"]), ("id", mixed["dune"])], headers=HTMX)
    none = client.get("/list/selection", headers=HTMX)

    assert "Удалить выбранные (1)" in one.text and " disabled" not in one.text
    assert "Удалить выбранные (2)" in two.text  # the same number twice is one title
    assert "Удалить выбранные (0)" in none.text and re.search(r"<button[^>]* disabled>", none.text)
    assert "<html" not in one.text and '<div id="delete-bar"' in one.text


def test_the_strip_ignores_what_is_not_a_number(client):
    answer = client.get("/list/selection", params=[("id", "abc"), ("id", "-1"), ("id", "1.5"), ("id", "9" * 40), ("id", "7")])

    assert "Удалить выбранные (1)" in answer.text


# ---- the search in the mode of choosing (KI-31) ------------------------------------------------------------------

@pytest.fixture
def three(session_factory):
    """Дюна 1, Дюна: часть вторая 2, Аватар 3 (want, newest last)."""
    return [
        put(session_factory, "Дюна", minutes=0),
        put(session_factory, "Дюна: часть вторая", minutes=1),
        put(session_factory, "Аватар", minutes=2),
    ]


def ticked(html):
    """The numbers of the rows that stand ticked."""
    return [int(n) for n in re.findall(r'<input class="box" type="checkbox" name="id" value="(\d+)" checked>', html)]


def rows_of(html):
    return [int(n) for n in re.findall(r'<input class="box" type="checkbox" name="id" value="(\d+)"', html)]


def search(client, q, *ids, **filters):
    params = [("select", "1"), ("q", q), *[(name, value) for name, value in filters.items()], *[("id", i) for i in ids]]
    return client.get("/list/results", params=params, headers=HTMX)


def test_the_search_keeps_the_tick_of_a_row_it_still_finds_and_drops_the_one_it_took_away(client, three):
    first, second, third = three

    answer = search(client, "дюн", first, second)  # ticked: 1 and 2; the search keeps 1 and 2 …
    narrowed = search(client, "часть", first, second)  # … and now only 2
    other = search(client, "а", first, third)  # ticked 1 and 3: all three rows have «а», 1 and 3 stay ticked

    assert rows_of(answer.text) == [second, first] and ticked(answer.text) == [second, first]
    assert rows_of(narrowed.text) == [second] and ticked(narrowed.text) == [second]
    assert ticked(other.text) == [third, first] and "Удалить выбранные (2)" in other.text


def test_the_ticked_one_the_search_left_and_the_one_it_added_are_told_apart(client, three):
    first, second, third = three

    answer = search(client, "ава", first, second)  # ticked 1 and 2, the search finds only 3

    assert rows_of(answer.text) == [third] and ticked(answer.text) == []
    assert "Удалить выбранные (0)" in answer.text and re.search(r"<button[^>]* disabled>", answer.text)


def test_the_strip_counts_the_ticked_among_the_shown_rows(client, three):
    first, second, third = three

    answer = search(client, "дюн", first, third)  # 1 is found, 3 is not

    assert "Удалить выбранные (1)" in answer.text and ticked(answer.text) == [first]


def test_the_search_request_carries_the_ticked_rows_and_one_query(client, three):
    html = client.get("/list?select=1&q=дюн&kind=movie").text
    search_form = re.search(r'<form class="find-form".*?</form>', html, re.S).group(0)

    assert 'hx-include="#selection-form input[name=id]"' in search_form and 'hx-get="/list/results"' in search_form
    # the form of the search holds its own field «q» and the filters, not the ticked rows and not a second «q»
    assert search_form.count('name="q"') == 1 and 'name="id"' not in search_form
    assert '<input type="hidden" name="kind" value="movie">' in search_form
    assert '<input type="hidden" name="select" value="1">' in search_form
    assert 'type="hidden" name="q"' not in search_form
    assert 'id="selection-form"' in html  # the ticked rows are in the form the selector points at


def test_the_search_outside_the_mode_has_no_ticks_and_ignores_the_numbers(client, three):
    answer = client.get("/list/results", params=[("q", "дюн"), ("id", three[0])], headers=HTMX)

    assert 'name="id"' not in answer.text and "Удалить выбранные" not in answer.text
    assert "Выбрать и удалить несколько" in answer.text  # «⋯» comes back out of band


def test_the_search_keeps_the_filters_and_the_mode_in_the_address_it_pushes(client, three):
    answer = search(client, "дюн", three[0], kind="movie", status="all", order="name")

    assert answer.headers["HX-Push-Url"] == "/list?kind=movie&status=all&order=name&q=%D0%B4%D1%8E%D0%BD&select=1"
    assert ticked(answer.text) == [three[0]]


def test_a_search_that_finds_nothing_in_the_mode_keeps_the_mode_in_the_address(client, three):
    answer = search(client, "ничего такого", three[0])

    assert "Ничего не нашлось по запросу" in answer.text and 'name="id"' not in answer.text
    assert answer.headers["HX-Push-Url"].endswith("&select=1") or "select=1" in answer.headers["HX-Push-Url"]


def test_after_a_search_the_question_and_the_deleting_touch_only_what_is_shown_and_ticked(client, session_factory, three):
    first, second, third = three
    found = search(client, "дюн", first, third)  # the rows 1 and 2 are shown; 1 is ticked, 3 is not shown any more
    shown_rows = rows_of(found.text)

    asked = client.get("/list/confirm", params=[("id", n) for n in ticked(found.text)], headers=HTMX)  # the form of the rows sends these
    client.post("/list/delete", data={"id": [str(n) for n in ticked(found.text)]})

    assert shown_rows == [second, first] and ticked(found.text) == [first]
    assert "Удалить 1 тайтл" in asked.text and "«Дюна»" in asked.text and "Аватар" not in asked.text
    assert remaining(session_factory) == ["Аватар", "Дюна: часть вторая"]


def test_without_htmx_the_search_in_the_mode_is_the_plain_form_and_the_ticks_are_gone(client, three):
    answer = client.get("/list/results", params=[("select", "1"), ("q", "дюн"), ("id", three[0])])

    assert answer.status_code == 303 and answer.headers["location"] == "/list?q=%D0%B4%D1%8E%D0%BD&select=1"
    assert ticked(client.get(answer.headers["location"]).text) == []


def test_the_numbers_of_the_search_are_read_like_those_of_the_strip(client, three):
    answer = search(client, "дюн", "abc", "-1", "9" * 40, three[0], three[0])

    assert ticked(answer.text) == [three[0]] and "Удалить выбранные (1)" in answer.text


# ---- the question ------------------------------------------------------------------------------------------------

def test_the_question_names_the_titles_and_holds_exactly_those_numbers(client, mixed):
    ids = [mixed["dune"], mixed["boys"], mixed["jjk"]]

    html = client.get("/list/confirm", params=[("id", i) for i in ids] + [("kind", "series"), ("order", "name")], headers=HTMX).text

    assert "Удалить 3 тайтла со всеми сезонами и событиями? «Дюна», «Пацаны», «Магическая битва»" in html
    assert re.findall(r'name="id" value="(\d+)"', html) == [str(i) for i in ids]
    assert '<input type="hidden" name="kind" value="series">' in html and '<input type="hidden" name="order" value="name">' in html
    assert 'action="/list/delete"' in html and "Да, удалить" in html and "Отмена" in html
    assert 'hx-get="/list/selection"' in html  # «Отмена» brings the strip back
    assert "<html" not in html


def test_the_page_delete_keeps_its_heading_in_its_card_and_has_no_page_heading(client, mixed):
    html = client.get("/list/confirm", params=[("id", mixed["dune"])]).text

    assert "<h1>Удалить</h1>" in html and "page-heading" not in html
    assert menu_item(html, "/list") == ("Список", True)


def test_the_question_for_one_title_says_one(client, mixed):
    html = client.get("/list/confirm", params={"id": mixed["dune"]}, headers=HTMX).text

    assert "Удалить 1 тайтл со всеми" in html


def test_the_question_names_ten_titles_and_counts_the_rest(client, session_factory):
    ids = [put(session_factory, f"Тайтл {n:02d}", minutes=n) for n in range(1, 14)]

    html = client.get("/list/confirm", params=[("id", i) for i in ids], headers=HTMX).text

    assert "Удалить 13 тайтлов" in html and "«Тайтл 10» и ещё 3" in html and "Тайтл 11" not in html
    assert len(re.findall(r'name="id" value=', html)) == 13  # all of them are deleted, ten are named


def test_a_title_that_is_gone_is_not_asked_about(client, mixed):
    html = client.get("/list/confirm", params=[("id", mixed["dune"]), ("id", 9999)], headers=HTMX).text

    assert "Удалить 1 тайтл" in html and 'value="9999"' not in html


def test_a_question_about_nothing_gives_the_strip_back(client, mixed):
    html = client.get("/list/confirm", params={"id": 9999}, headers=HTMX).text

    assert "Удалить выбранные (0)" in html and "Да, удалить" not in html


def test_without_htmx_the_question_is_a_page_of_its_own(client, mixed):
    page = client.get("/list/confirm", params=[("id", mixed["dune"]), ("kind", "movie")])

    assert page.status_code == 200 and "<html" in page.text and "Удалить 1 тайтл" in page.text
    assert 'href="/list?kind=movie&amp;select=1"' in page.text  # «Отмена» leads back to the rows


def test_without_htmx_a_question_about_nothing_goes_back_to_the_list(client, mixed):
    answer = client.get("/list/confirm", params={"kind": "movie"})

    assert answer.status_code == 303 and answer.headers["location"] == "/list?kind=movie"


# ---- deleting ----------------------------------------------------------------------------------------------------

def test_the_titles_asked_about_are_deleted_and_the_list_opens_with_the_same_filters(client, session_factory, mixed):
    answer = client.post(
        "/list/delete",
        data={"id": [str(mixed["dune"]), str(mixed["boys"])], "kind": "series", "status": "all", "order": "name"},
    )

    assert answer.status_code == 303 and answer.headers["location"] == "/list?kind=series&status=all&order=name"
    assert remaining(session_factory) == ["Аватар", "Бросил сериал", "Магическая битва"]
    page = client.get(answer.headers["location"])
    assert "Удалено: «Дюна», «Пацаны»" in page.text and 'class="notice"' in page.text
    assert "Удалено" not in client.get(answer.headers["location"]).text  # shown once


def test_through_htmx_the_answer_is_a_redirect_header(client, session_factory, mixed):
    answer = client.post("/list/delete", data={"id": str(mixed["dune"])}, headers=HTMX)

    assert answer.status_code == 200 and answer.headers["HX-Redirect"] == "/list"
    assert "Дюна" not in remaining(session_factory)


def test_a_title_already_gone_is_skipped_and_the_others_go(client, session_factory, mixed):
    answer = client.post("/list/delete", data={"id": ["9999", str(mixed["dune"])]})

    html = client.get("/list").text
    assert answer.status_code == 303 and "Удалено: «Дюна»" in html and "9999" not in html
    assert "Дюна" not in remaining(session_factory)


def test_when_all_were_gone_already_the_line_says_so(client, mixed):
    client.post("/list/delete", data={"id": str(mixed["dune"])})
    client.get("/list")  # the line of that deleting is seen

    answer = client.post("/list/delete", data={"id": str(mixed["dune"])})

    assert answer.status_code == 303
    assert "Этих тайтлов уже нет в списке" in client.get("/list").text


def test_an_empty_request_goes_to_the_list_without_a_line(client, mixed):
    answer = client.post("/list/delete", data={"kind": "movie"})

    assert answer.status_code == 303 and answer.headers["location"] == "/list?kind=movie"
    assert 'class="notice"' not in client.get("/list").text


def test_one_failure_does_not_stop_the_others(client, session_factory, mixed, monkeypatch, caplog):
    real = Tracker.delete_title

    async def flaky(self, title_id):
        if title_id == mixed["boys"]:
            raise RuntimeError("the database is gone")
        return await real(self, title_id)

    monkeypatch.setattr(Tracker, "delete_title", flaky)

    with caplog.at_level(logging.ERROR):
        answer = client.post("/list/delete", data={"id": [str(mixed["dune"]), str(mixed["boys"]), str(mixed["jjk"])]})

    assert answer.status_code == 303
    assert remaining(session_factory) == ["Аватар", "Бросил сериал", "Пацаны"]
    html = client.get("/list").text
    assert "Удалено: «Дюна», «Магическая битва»" in html
    assert "Не удалось удалить: «Пацаны». Попробуйте ещё раз" in html
    assert any(r.exc_info for r in caplog.records if "was not deleted" in r.getMessage())


def test_a_long_line_about_the_deleting_fits_the_notice(client, session_factory):
    ids = [put(session_factory, f"Очень длинное название тайтла номер {n:02d} " + "я" * 60, minutes=n) for n in range(12)]

    client.post("/list/delete", data={"id": [str(i) for i in ids]})
    html = client.get("/list").text

    line = notice_text(html)
    assert line.startswith("Удалено: «Очень длинное") and re.search(r" и ещё \d+$", line)
    assert len(line) <= 300


# ---- the guards --------------------------------------------------------------------------------------------------

def test_a_delete_from_a_foreign_page_is_refused(client, session_factory, mixed):
    answer = client.post("/list/delete", data={"id": str(mixed["dune"])}, headers={"Origin": "http://evil.example"})

    assert answer.status_code == 403 and "Дюна" in remaining(session_factory)


@pytest.mark.parametrize(
    "method, address", [("GET", "/list"), ("GET", "/list/selection"), ("GET", "/list/confirm"), ("POST", "/list/delete")]
)
def test_the_addresses_of_the_list_need_a_sign_in(client, session_factory, mixed, method, address):
    anonymous = TestClient(client.app, follow_redirects=False)

    answer = anonymous.request(method, address, data={"id": str(mixed["dune"])} if method == "POST" else None)

    assert answer.status_code in (303, 401) and "Дюна" not in answer.text
    assert "Дюна" in remaining(session_factory)


def test_a_failure_of_the_core_is_a_sentence_and_not_a_blank_page(client, monkeypatch, caplog):
    async def broken(self, *args, **kwargs):
        raise RuntimeError("the database is gone")

    monkeypatch.setattr(Tracker, "list_titles", broken)

    with caplog.at_level(logging.ERROR):
        answer = client.get("/list")

    assert answer.status_code == 500 and "Попробуйте ещё раз. Если ошибка повторяется" in answer.text


def test_the_card_leads_on_to_the_real_list_with_the_line(client, mixed):
    answer = client.post(f"/titles/{mixed['dune']}/delete")

    assert answer.headers["location"] == "/list"
    assert "Удалено: «Дюна»" in client.get("/list").text
