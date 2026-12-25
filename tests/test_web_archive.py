"""The Архив in the browser (spec 9.2c · 7), and the search by name in the Список: the seven groupings, the groups that
fold and the address that keeps them, the row, the filters with their counts, the search as a fragment with its pieces out
of band, the empty cards, the escaping. On the real core (rows put straight into the database)."""

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker import scores
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import SeasonRecord, Title, TitleKind, TitleStatus
from app.web import create_web_app
from app.web.posters import image_sources

PASSWORD = "correct horse battery"
T0 = datetime(2026, 10, 24, 12, 0)
HTMX = {"HX-Request": "true"}
WATCHED, DROPPED = TitleStatus.WATCHED, TitleStatus.DROPPED


class FakeSender:
    async def send(self, message, actions=()):
        pass


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def client(session_factory, tmp_path):
    return signed_in(session_factory, tmp_path)


def signed_in(session_factory, tmp_path, **core):
    """A signed-in browser of the app on this database; `core`: what else the core is made with."""
    tracker = Tracker(session_factory, clock=lambda: T0.replace(tzinfo=timezone.utc), sender=FakeSender(), **core)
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


def put(session_factory, name, kind=TitleKind.MOVIE, status=WATCHED, *, score=None, changed=0, genres=(), seasons=(),
        original=None, year=None, at=None):
    """A title whose status changed at `at` (naive UTC), or `changed` minutes after T0."""
    with session_factory() as session:
        title = Title(
            kind=kind, name=name, original_name=original or name, genres=list(genres), status=status,
            tracking_enabled=True, added_at=T0, status_changed_at=at or T0 + timedelta(minutes=changed), score=score, year=year,
        )
        session.add(title)
        session.flush()
        for number, (watched, season_score) in enumerate(seasons, 1):
            session.add(SeasonRecord(title_id=title.id, number=number, name=f"S{number}", watched=watched, score=season_score))
        session.commit()
        return title.id


def groups_of(html):
    """(heading, number, unfolded, names) of each group of the Архив, top to bottom."""
    found = []
    for group in re.findall(r'<section class="card archive-group">(.*?)</section>', html, re.S):
        name, count = re.search(r'<span class="group-name">([^<]*)</span> <span class="group-count">(\d+)<', group).groups()
        box = re.search(r'<input class="fold [^>]*>', group).group(0)
        found.append((name, int(count), " checked" in box, list_names(group)))
    return found


def shown(html):
    """The names of the rows of the Архив, top to bottom."""
    return [name for _, _, _, names in groups_of(html) for name in names]


def opened(html):
    return [name for name, _, unfolded, _ in groups_of(html) if unfolded]


def strip_of(html):
    return re.findall(r'<a id="group-\w+" [^>]*>([^<]*)</a>', html)


def grouping(html):
    """The chosen grouping: the marked link of the strip."""
    [word] = re.findall(r'<a id="group-\w+" [^>]* aria-current="true"[^>]*>([^<]*)</a>', html)
    return word


def filter_row(html, label):
    """(word, count) of each link of a row of the panel."""
    row = re.search(rf'<nav class="filters" aria-label="{label}">(.*?)</nav>', html, re.S).group(1)
    return [(word, int(count)) for word, count in re.findall(r'>([^<]+) <span class="count">(\d+)</span></a>', row)]


def chips(html):
    """(label, address) of each chip of the line of the chosen."""
    line = re.search(r'<div id="list-picked"[^>]*>(.*?)</div>', html, re.S).group(1)
    found = re.findall(r'<a href="([^"]*)"[^>]*><span>([^<]*)<', line)
    return [(label, address.replace("&amp;", "&")) for address, label in found]


def row_of(html, name):
    """The row of the Архив with this name: the line under the name, the score and the day at the right (None: not there)."""
    [row] = [r for r in re.findall(r'<li class="archive-row">(.*?)</li>', html, re.S) if list_names(r) == [name]]
    link, side = row.split("</a>")

    def words(pattern, part):
        found = re.search(pattern, part, re.S)
        return None if found is None else re.sub(r"<[^>]+>", "", found.group(1))

    return SimpleNamespace(
        line=words(r'<span class="list-line">(.*)</span>\s*</span>', link),
        score=words(r'<span class="list-score">([^<]*)<', side), day=words(r'<span class="archive-day">([^<]*)<', side),
    )


def links(html, label):
    pattern = r'<a href="([^"]*)"(?: aria-current="true")?>' + re.escape(label) + "</a>"
    return [a.replace("&amp;", "&") for a in re.findall(pattern, html)]


def list_names(html):
    """The names of the rows of the Список (its own row, spec 9.2c · 4, 2.6), top to bottom."""
    return re.findall(r'<span class="list-name">([^<]*?)(?: <span class="list-tag">|</span>)', html)


def score_list(html, name):
    """The list of the score in the row of this name: (the captions of the choices, the selected one, its accessible
    name)."""
    [row] = [r for r in re.findall(r'<li class="archive-row">(.*?)</li>', html, re.S) if list_names(r) == [name]]
    options = re.findall(r'<option value="[^"]*"( selected)?>([^<]*)</option>', row)
    named = re.search(r'<select name="score" aria-label="([^"]*)"', row).group(1)
    return [text for _, text in options], [text for chosen, text in options if chosen], named


def said(html):
    """The notice of a press that came out of band."""
    return re.sub(r"<[^>]+>", "", re.search(r'<div id="archive-notice" hx-swap-oob="true">(.*?)</div>', html, re.S).group(1)).strip()


def press(client, title_id, score, query="", opened=(), headers=HTMX):
    data = {"score": score, "open": list(opened)}
    return client.post(f"/archive/score/{title_id}{query}", data=data, headers=headers)


def list_links(html, label):
    """The addresses of the filter links of the Список with this label (they carry a count and an HTMX address)."""
    pattern = r'<a href="([^"]*)" hx-get="[^"]*" hx-target="#results"(?: aria-current="true")?>' + re.escape(label) + " <span"
    return [a.replace("&amp;", "&") for a in re.findall(pattern, html)]


def list_scores(html):
    """The score of each row of the Список, top to bottom; an empty string for a row without one."""
    rows = re.findall(r'<a class="list-link" href="[^"]*">(.*?)</a>', html, re.S)
    return [(re.search(r'list-score">([^<]*)<', row) or [None, ""])[1] for row in rows]


@pytest.fixture
def archive(session_factory):
    """Four titles in the archive (three of October, one of November), a film and a series on the way, and a film that waits."""
    return {
        "dune": put(session_factory, "Дюна", score=28, changed=1, genres=["драма", "Фантастика"], year=2021),
        "avatar": put(session_factory, "Аватар", score=30, changed=0, genres=["Фантастика"]),
        "boys": put(
            session_factory, "Пацаны", TitleKind.SERIES, WATCHED, changed=2, genres=["Драма"],
            seasons=[(True, 27), (True, 25)],
        ),
        "quit": put(
            session_factory, "Бросил сериал", TitleKind.SERIES, DROPPED, at=datetime(2026, 11, 2, 12, 0), genres=["Боевик"],
        ),
        "going": put(session_factory, "Идёт", TitleKind.SERIES, TitleStatus.IN_PROGRESS, genres=["Драма"]),
        "want": put(session_factory, "Хочу", status=TitleStatus.WANT, genres=["Ужасы"]),
    }


# ---- the page ----------------------------------------------------------------------------------------------------

def test_the_archive_opens_by_date_with_the_first_group_unfolded(client, archive):
    page = client.get("/archive")

    assert page.status_code == 200
    assert '<div class="page-top page-top-seen"><h1 class="page-heading">Архив</h1></div>' in page.text  # seen on the PC too
    assert groups_of(page.text) == [
        ("Ноябрь 2026", 1, True, ["Бросил сериал"]), ("Октябрь 2026", 3, False, ["Пацаны", "Дюна", "Аватар"]),
    ]
    assert grouping(page.text) == "По дате" and "Показано" not in page.text and 'id="list-more"' not in page.text
    assert page.text.count('aria-current="page"') == 1  # the menu: the archive


def test_nothing_outside_the_archive_is_shown(client, archive):
    html = client.get("/archive").text

    assert "Идёт" not in html and ">Хочу<" not in html and "Ужасы" not in html


def test_each_grouping_lays_the_titles_out(client, archive):
    def by(value):
        return [(name, names) for name, _, _, names in groups_of(client.get(f"/archive?group={value}").text)]

    assert by("score") == [("Оценка 10", ["Аватар"]), ("Оценка 9", ["Дюна", "Пацаны"]), ("Без оценки", ["Бросил сериал"])]
    assert by("genre") == [
        ("Боевик", ["Бросил сериал"]), ("Драма", ["Дюна", "Пацаны"]), ("Фантастика", ["Аватар", "Дюна"]),
    ]
    assert by("kind") == [("Фильмы", ["Аватар", "Дюна"]), ("Сериалы", ["Пацаны", "Бросил сериал"])]
    assert by("status") == [("Посмотрел", ["Аватар", "Дюна", "Пацаны"]), ("Бросил", ["Бросил сериал"])]
    assert by("year") == [("2021", ["Дюна"]), ("Год неизвестен", ["Аватар", "Пацаны", "Бросил сериал"])]
    assert by("name") == [("А", ["Аватар"]), ("Б", ["Бросил сериал"]), ("Д", ["Дюна"]), ("П", ["Пацаны"])]


def test_the_chosen_grouping_is_marked_and_the_strip_has_all_seven(client, archive):
    html = client.get("/archive?group=year").text

    assert grouping(html) == "По году"
    assert strip_of(html) == ["По году", "По дате", "По оценке", "По жанру", "По типу", "По статусу", "По алфавиту"]
    assert html.index('class="groupings"') < html.index('id="results"')  # outside what HTMX replaces


@pytest.mark.parametrize("query", [
    "kind=book", "status=want", "status=foo", "order=name", "order=score", "genre=Вестерн", "group=sideways",
    "kind=&genre=&status=&group=&q=", "open=2020-01", "open=",
])
def test_a_value_nobody_knows_and_an_old_order_count_as_none(client, archive, query):
    page = client.get(f"/archive?{query}")

    assert page.status_code == 200 and opened(page.text) == ["Ноябрь 2026"] and len(shown(page.text)) == 4
    assert grouping(page.text) == "По дате" and 'class="filter-badge"' not in page.text


def test_the_month_and_the_day_are_those_of_the_owners_clock(session_factory, tmp_path):
    """23:30 UTC of 31 December is the New Year in Moscow."""
    put(session_factory, "Ночной", at=datetime(2026, 12, 31, 23, 30))
    put(session_factory, "Вечерний", at=datetime(2026, 12, 31, 12, 0))

    html = signed_in(session_factory, tmp_path, default_tz=ZoneInfo("Europe/Moscow")).get("/archive").text

    assert [(name, names) for name, _, _, names in groups_of(html)] == [
        ("Январь 2027", ["Ночной"]), ("Декабрь 2026", ["Вечерний"]),
    ]
    assert row_of(html, "Ночной").day == "1 янв" and row_of(html, "Вечерний").day == "31 дек"


# ---- which groups are unfolded ------------------------------------------------------------------------------------

@pytest.mark.parametrize("query, unfolded", [
    ("open=2026-10", ["Октябрь 2026"]),
    ("open=2026-10&open=2026-11", ["Ноябрь 2026", "Октябрь 2026"]),
    ("open=2026-10&open=garbage", ["Октябрь 2026"]),
    ("open=-", []),
    ("group=score&open=none", ["Без оценки"]),
    ("group=genre&open=драма", ["Драма"]),
    ("q=а", ["Ноябрь 2026", "Октябрь 2026"]),  # a search: what was found is seen at once
    ("q=а&open=2026-10", ["Октябрь 2026"]),
])
def test_the_address_says_which_groups_are_unfolded(client, archive, query, unfolded):
    assert opened(client.get(f"/archive?{query}").text) == unfolded


@pytest.mark.parametrize("ticked, address", [
    (["2026-11"], "/archive"),  # as the rule has it
    (["2026-10"], "/archive?open=2026-10"),
    (["2026-10", "2026-11"], "/archive?open=2026-11&open=2026-10"),
    ([], "/archive?open=-"),
    (["garbage"], "/archive?open=-"),
])
def test_a_fold_answers_with_the_address_and_nothing_else(client, archive, ticked, address):
    answer = client.post("/archive/fold", data={"open": ticked}, headers=HTMX)

    assert answer.status_code == 200 and answer.content == b""
    assert answer.headers["HX-Replace-Url"] == address
    assert opened(client.get(address).text) == ([] if address.endswith("-") else sorted(
        ["Ноябрь 2026" if key == "2026-11" else "Октябрь 2026" for key in ticked]
    ))


def test_a_fold_keeps_the_filters_and_the_search_of_its_address(client, archive):
    html = client.get("/archive?group=genre&kind=movie&q=а").text
    fold = re.search(r'hx-post="([^"]*)"', html).group(1).replace("&amp;", "&")
    assert fold == f"/archive/fold?group=genre&kind=movie&q={quote('а')}"

    both = client.post(fold, data={"open": ["драма", "фантастика"]}, headers=HTMX)

    assert both.headers["HX-Replace-Url"] == "/archive?group=genre&kind=movie&q=" + quote("а")  # every group: the rule
    none = client.post(fold, data={}, headers=HTMX)
    assert none.headers["HX-Replace-Url"] == f"/archive?group=genre&kind=movie&q={quote('а')}&open=-"


def test_a_fold_is_sent_with_every_ticked_box_and_waits_for_the_one_before(client, archive):
    box = re.search(r'<input class="fold visually-hidden"[^>]*>', client.get("/archive").text).group(0)

    assert 'type="checkbox"' in box and 'name="open"' in box and 'value="2026-11"' in box and " checked" in box
    assert 'hx-trigger="change"' in box and 'hx-swap="none"' in box
    assert 'hx-include="#results .fold"' in box and 'hx-sync="#results:queue last"' in box


def test_the_back_link_of_a_card_keeps_the_grouping_and_the_unfolded_groups(client, archive):
    origin = str(client.base_url).rstrip("/")
    came_from = f"{origin}/archive?group=genre&open={quote('фантастика')}"
    card = client.get(f"/titles/{archive['dune']}", headers={"Referer": came_from}).text

    back = re.search(r'<a class="back-link" href="([^"]*)"', card).group(1).replace("&amp;", "&")
    assert back == "/archive?group=genre&open=" + quote("фантастика")
    assert opened(client.get(back).text) == ["Фантастика"] and grouping(client.get(back).text) == "По жанру"


def test_back_of_the_browser_asks_the_server(client, archive):
    # the copy HTMX keeps would have the boxes as they were drawn, not as the owner left them
    assert '<div id="results" hx-history="false">' in client.get("/archive").text


# ---- a row -------------------------------------------------------------------------------------------------------

def test_a_row_has_the_year_and_the_genres_under_the_name(client, session_factory):
    put(session_factory, "Пять жанров", year=2024, genres=["Экшен", "НФ и Фэнтези", "Драма", "боевик", "Ужасы"])
    put(session_factory, "Игра", TitleKind.GAME, TitleStatus.COMPLETED, year=2013, genres=["MOBA", "Ролевая"])
    put(session_factory, "Без года", genres=["Драма"])
    put(session_factory, "Без жанров", year=2001)
    put(session_factory, "Пустой")

    html = client.get("/archive").text

    assert row_of(html, "Пять жанров").line == "2024 · боевик, фантастика, фэнтези"  # at most three, merged, its own order
    assert row_of(html, "Игра").line == "2013 · MOBA, ролевая"
    assert row_of(html, "Без года").line == "драма" and row_of(html, "Без жанров").line == "2001"
    assert row_of(html, "Пустой").line is None


def test_only_a_dropped_title_has_its_status_named(client, session_factory):
    put(session_factory, "Starfield", TitleKind.GAME, DROPPED, year=2023, genres=["Ролевая"])
    put(session_factory, "Пустой", status=DROPPED)
    put(session_factory, "Дюна", year=2021)

    html = client.get("/archive").text

    assert row_of(html, "Starfield").line == "Бросил · 2023 · ролевая" and row_of(html, "Пустой").line == "Бросил"
    assert html.count('<span class="dropped-word">Бросил</span>') == 2
    assert row_of(html, "Дюна").line == "2021"


def test_the_score_and_the_day_stand_at_the_right_outside_the_link(client, archive):
    by_date, by_score = client.get("/archive").text, client.get("/archive?group=score").text

    assert [row_of(by_date, name).score for name in ("Аватар", "Дюна", "Пацаны", "Бросил сериал")] == ["10", "9+", "ср. 9−", None]
    assert row_of(by_date, "Дюна").day == "24 окт"  # the heading says the year
    assert row_of(by_score, "Дюна").day == "24 окт 2026"
    link = re.search(r'<a class="list-link" href="/titles/%d">(.*?)</a>' % archive["dune"], by_date, re.S).group(1)
    assert "🎬" in link and "Дюна" in link and "9+" not in link and "24 окт" not in link


def test_a_title_of_two_genres_is_drawn_in_both_groups(client, archive):
    html = client.get("/archive?group=genre").text

    assert html.count(f'href="/titles/{archive["dune"]}"') == 2


# ---- the filters -------------------------------------------------------------------------------------------------

def test_the_panel_has_three_rows_with_counts_and_without_zeros(client, archive):
    html = client.get("/archive").text

    assert re.findall(r'<p class="filters-heading">([^<]*)</p>', html) == ["Тип", "Жанр", "Статус"]
    assert filter_row(html, "Тип") == [("Все", 4), ("Фильмы", 2), ("Сериалы", 2)]
    assert filter_row(html, "Жанр") == [("Все", 4), ("Боевик", 1), ("Драма", 2), ("Фантастика", 2)]
    assert filter_row(html, "Статус") == [("Все", 4), ("Посмотрел", 3), ("Бросил", 1)]


def test_the_filters_choose_the_rows_and_show_in_the_line_of_the_chosen(client, archive):
    html = client.get("/archive?kind=series&status=watched").text

    assert shown(html) == ["Пацаны"]
    assert chips(html) == [("Сериалы", "/archive?status=watched"), ("Посмотрел", "/archive?kind=series")]
    assert '<span class="filter-badge" aria-hidden="true">2</span>' in html
    assert filter_row(html, "Жанр") == [("Все", 1), ("Драма", 1)]


def test_the_grouping_is_no_filter(client, archive):
    html = client.get("/archive?group=year").text

    assert chips(html) == [] and 'class="filter-badge"' not in html


def test_the_genre_row_names_each_genre_once_whatever_the_source_wrote_and_the_address_reads_the_table(
    client, session_factory
):
    put(session_factory, "Один", TitleKind.ANIME, genres=["Экшен", "Тайна"])
    put(session_factory, "Два", TitleKind.MOVIE, genres=["боевик", "детектив"])
    put(session_factory, "Три", TitleKind.SERIES, genres=["НФ и Фэнтези"])
    put(session_factory, "Четыре", TitleKind.ANIME, genres=["Фэнтези"])

    assert [label for label, _ in filter_row(client.get("/archive").text, "Жанр")] == [
        "Все", "Боевик", "Детектив", "Фантастика", "Фэнтези",
    ]
    assert sorted(shown(client.get("/archive?genre=Фэнтези").text)) == ["Три", "Четыре"]
    for old in ("Экшен", "экшен", "Боевик"):  # a bookmark of the old name marks the merged genre
        page = client.get("/archive", params={"genre": old}).text
        assert sorted(shown(page)) == ["Два", "Один"] and [label for label, _ in chips(page)] == ["Боевик"]
    page = client.get("/archive", params={"genre": "НФ и Фэнтези"}).text
    assert shown(page) == ["Три"] and [label for label, _ in chips(page)] == ["Фантастика"]


def test_by_genre_with_a_genre_chosen_only_its_group_is_shown(client, archive):
    assert groups_of(client.get("/archive?group=genre&genre=Драма").text) == [("Драма", 2, True, ["Дюна", "Пацаны"])]


def test_the_links_change_one_thing_and_drop_the_unfolded_groups(client, archive):
    html = client.get("/archive?q=а&group=genre&kind=series&genre=Драма&open=драма").text

    q, genre = quote("а"), quote("Драма")
    assert list_links(html, "Сериалы") == [f"/archive?group=genre&genre={genre}&q={q}"]  # a second press: «Все»
    assert list_links(html, "Посмотрел") == [f"/archive?group=genre&kind=series&genre={genre}&status=watched&q={q}"]
    by_year = re.search(r'<a id="group-year" href="([^"]*)" hx-get="([^"]*)" hx-target="#results">', html)
    kept = f"?group=year&kind=series&genre={genre}&q={q}"
    assert [a.replace("&amp;", "&") for a in by_year.groups()] == [f"/archive{kept}", f"/archive/results{kept}"]


# ---- the search, the fragment ------------------------------------------------------------------------------------

def test_the_search_by_name_keeps_the_filters_and_the_field_holds_the_query(client, archive):
    page = client.get("/archive?q=ДЮН&kind=movie&group=score")

    assert shown(page.text) == ["Дюна"]
    assert 'name="q" type="search" value="ДЮН"' in page.text and 'maxlength="100"' in page.text
    hidden = re.search(r'<div id="list-form-hidden" class="form-hidden">(.*?)</div>', page.text).group(1)
    assert hidden == '<input type="hidden" name="group" value="score"><input type="hidden" name="kind" value="movie">'


def test_the_search_form_works_without_htmx_and_with_it(client, archive):
    form = re.search(r'<form class="find-form"([^>]*)>', client.get("/archive?kind=movie").text).group(1)

    assert 'method="get"' in form and 'action="/archive"' in form  # without HTMX the form sends the page itself
    assert 'hx-get="/archive/results"' in form and 'hx-trigger="input delay:300ms, submit"' in form
    assert 'hx-target="#results"' in form and 'hx-sync="this:replace"' in form and "hx-include" not in form


def test_the_fragment_is_the_groups_with_the_address_and_the_pieces_out_of_band(client, archive):
    response = client.get("/archive/results?q=дюн&kind=movie&group=name", headers=HTMX)
    html = response.text

    assert response.status_code == 200
    assert response.headers["HX-Push-Url"] == "/archive?group=name&kind=movie&q=%D0%B4%D1%8E%D0%BD"
    assert "<html" not in html and "<h1" not in html and 'type="search"' not in html
    assert groups_of(html) == [("Д", 1, True, ["Дюна"])]
    for piece in ("list-filter-icon", "list-picked", "list-panel", "list-form-hidden"):
        assert re.search(rf'id="{piece}"[^>]* hx-swap-oob="true"', html), piece
    assert 'id="list-filters-open"' not in html  # the `<details>` of the panel stays as it was


def test_the_fragment_brings_the_links_of_the_strip_and_never_the_strip(client, archive):
    """The strip keeps its scroll on a phone: an answer puts its seven links in their places one by one."""
    html = client.get("/archive/results?group=year", headers=HTMX).text

    strip = re.findall(r'<a id="group-(\w+)" [^>]* hx-swap-oob="true">', html)
    assert sorted(strip) == sorted(["date", "score", "genre", "kind", "status", "year", "name"])
    assert 'class="groupings"' not in html and grouping(html) == "По году"
    assert "hx-swap-oob" not in client.get("/archive?group=year").text


def test_the_fragment_without_a_query_pushes_the_clean_address(client, archive):
    response = client.get("/archive/results?q=&open=-", headers=HTMX)

    assert response.headers["HX-Push-Url"] == "/archive" and opened(response.text) == ["Ноябрь 2026"]


def test_the_fragment_of_a_plain_request_sends_the_page(client, archive):
    response = client.get("/archive/results?q=дюн&kind=movie")

    assert response.status_code == 303 and response.headers["location"] == "/archive?kind=movie&q=%D0%B4%D1%8E%D0%BD"


def test_the_query_is_cut_to_a_hundred_letters_and_spaces_at_the_ends_do_not_count(client, archive):
    html = client.get("/archive?q=%20%20дюна%20%20").text
    assert shown(html) == ["Дюна"] and 'value="дюна"' in html

    long = client.get("/archive?q=" + "я" * 300).text
    assert 'value="' + "я" * 100 + '"' in long


def test_the_search_finds_by_the_original_name_and_yo_is_ye(client, session_factory):
    put(session_factory, "Чёрное зеркало", TitleKind.SERIES, original="Black Mirror")

    assert shown(client.get("/archive?q=black").text) == ["Чёрное зеркало"]
    assert shown(client.get("/archive?q=черное").text) == ["Чёрное зеркало"]


def test_the_page_asks_the_core_for_the_rows_once(client, archive, monkeypatch):
    asked = []
    real = Tracker.list_titles

    async def counted(self, *args, **kwargs):
        asked.append(kwargs)
        return await real(self, *args, **kwargs)

    monkeypatch.setattr(Tracker, "list_titles", counted)
    for address in ("/archive", "/archive?kind=anime", "/archive?group=genre&genre=Драма&q=а"):
        asked.clear()
        assert client.get(address).status_code == 200 and len(asked) == 1, address


# ---- the empty states --------------------------------------------------------------------------------------------

def empty_card(html):
    """The words of the empty card, and the groups are not there."""
    assert groups_of(html) == []
    return re.sub(r"<[^>]+>", "", re.search(r'<p class="card list-empty">(.*?)</p>', html, re.S).group(1))


def test_an_empty_archive_says_what_gets_there(client, session_factory):
    put(session_factory, "Хочу", status=TitleStatus.WANT)

    for address in ("/archive", "/archive?kind=movie", "/archive?genre=Драма&group=year"):
        assert empty_card(client.get(address).text) == (
            "В архиве пока ничего нет. Сюда попадает просмотренное, пройденное и брошенное."
        )


def test_a_filter_nothing_fits_says_so_and_the_reset_keeps_the_search_and_the_grouping(client, archive):
    html = client.get("/archive?kind=movie&status=dropped&group=year&q=а").text

    assert empty_card(html) == "Под этот фильтр ничего не подходит. Сбросить фильтры"
    assert links(html, "Сбросить фильтры") == ["/archive?group=year&q=%D0%B0"]


def test_nothing_found_names_the_query_and_resets_only_the_search(client, archive):
    html = client.get("/archive?q=нет+такого&kind=movie&group=name").text

    assert empty_card(html) == "Ничего не нашлось по запросу «нет такого». Сбросить поиск"
    assert links(html, "Сбросить поиск") == ["/archive?group=name&kind=movie"]


def test_a_genre_the_search_left_out_stays_chosen(client, archive):
    html = client.get("/archive?q=аватар&genre=Драма").text

    assert empty_card(html) == "Под этот фильтр ничего не подходит. Сбросить фильтры"
    assert [label for label, _ in chips(html)] == ["Драма"]


def test_the_style_hides_the_strip_above_an_empty_card(client, archive):
    """The strip stays in the page, so an answer finds the places of its links; the style follows the card."""
    html = client.get("/archive?q=нет+такого").text
    css = (Path(__file__).resolve().parent.parent / "app" / "web" / "static" / "style.css").read_text(encoding="utf-8")

    assert re.search(r'</nav>\s*<div id="results"[^>]*>\s*<p class="card list-empty">', html)
    assert ".groupings:has(+ #results > .list-empty) { display: none; }" in css


# ---- escaping ----------------------------------------------------------------------------------------------------

def test_a_name_and_a_query_with_markup_are_text_in_the_archive_and_the_list(client, session_factory):
    evil = '<script>alert("x")</script> \'q\''
    put(session_factory, evil, genres=['<b>жанр</b>'])

    for address in ("/archive", "/list?status=all", "/archive?genre=%3Cb%3E%D0%B6%D0%B0%D0%BD%D1%80%3C/b%3E"):
        html = client.get(address).text
        assert "<script>alert" not in html and "&lt;script&gt;alert" in html, address
    for address in ("/archive?q=", "/list?status=all&q="):
        html = client.get(address + "%3Cscript%3Eнет").text
        assert "<script>" not in html and "«&lt;script&gt;нет»" in html, address
        assert 'value="&lt;script&gt;нет"' in html
    assert "<b>жанр</b>" not in client.get("/archive").text


# ---- the list: the search and the score --------------------------------------------------------------------------

@pytest.fixture
def listed(session_factory):
    return {
        "dune": put(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WANT, changed=0),
        "boys": put(session_factory, "Пацаны", TitleKind.SERIES, TitleStatus.IN_PROGRESS, seasons=[(True, 27), (False, None)]),
        "seen": put(session_factory, "Дюна: часть вторая", TitleKind.MOVIE, WATCHED, score=28),
        "jjk": put(session_factory, "Магическая битва", TitleKind.ANIME, TitleStatus.WAITING),
    }


def test_the_list_searches_by_name_and_the_field_keeps_the_query(client, listed):
    page = client.get("/list?q=дюн")

    assert list_names(page.text) == ["Дюна"]  # the archive is not in the list by default
    assert 'name="q" type="search" value="дюн"' in page.text
    assert list_names(client.get("/list?q=дюн&status=all").text) == ["Дюна: часть вторая", "Дюна"]


def test_the_list_search_is_in_every_link_and_in_the_mode_of_choosing(client, listed):
    html = client.get("/list?q=дюн&status=all&kind=movie").text

    assert list_links(html, "Хочу") == ["/list?kind=movie&status=want&q=%D0%B4%D1%8E%D0%BD"]
    assert links(html, "По названию") == []  # an order has no count: its own pattern
    assert re.search(r'<a href="([^"]*)"[^>]*>По названию</a>', html).group(1).replace("&amp;", "&") == (
        "/list?kind=movie&status=all&order=name&q=%D0%B4%D1%8E%D0%BD"
    )
    assert re.search(r'href="(/list\?[^"]*select=1[^"]*)"', html).group(1).replace("&amp;", "&") == (
        "/list?kind=movie&status=all&q=%D0%B4%D1%8E%D0%BD&select=1"
    )

    chosen = client.get("/list?q=дюн&status=all&select=1").text
    assert '<input type="hidden" name="q" value="дюн">' in chosen  # the ticks go on asking with the query
    assert "Удалить выбранные" in chosen and list_names(chosen) == ["Дюна: часть вторая", "Дюна"]


def test_the_search_form_of_the_list_keeps_the_filters_and_the_mode(client, listed):
    html = client.get("/list?status=all&order=name&select=1").text

    form = re.search(r'<form class="find-form"([^>]*)>(.*?)</form>', html, re.S)
    assert 'action="/list"' in form.group(1) and 'hx-get="/list/results"' in form.group(1)
    for name, value in (("status", "all"), ("order", "name"), ("select", "1")):
        assert f'<input type="hidden" name="{name}" value="{value}">' in form.group(2)


def test_the_list_fragment_has_the_address_and_keeps_the_mode(client, listed):
    response = client.get("/list/results?q=дюн&status=all&select=1", headers=HTMX)

    assert response.headers["HX-Push-Url"] == "/list?status=all&q=%D0%B4%D1%8E%D0%BD&select=1"
    assert "<html" not in response.text and 'type="search"' not in response.text
    assert 'id="selection-form"' in response.text and list_names(response.text) == ["Дюна: часть вторая", "Дюна"]
    assert client.get("/list/results?q=дюн").status_code == 303  # not HTMX: the page itself


def test_the_list_says_nothing_was_found_and_resets_only_the_search(client, listed):
    html = client.get("/list?q=нет+такого&kind=movie").text

    assert "Ничего не нашлось по запросу «нет такого»" in html
    assert links(html, "Сбросить поиск") == ["/list?kind=movie"]


def test_deleting_several_comes_back_to_the_list_with_the_query(client, session_factory, listed):
    question = client.get(f"/list/confirm?id={listed['dune']}&q=дюн&status=all").text
    assert '<input type="hidden" name="q" value="дюн">' in question

    response = client.post("/list/delete", data={"id": [str(listed["dune"])], "q": "дюн", "status": "all"})

    assert response.status_code == 303 and response.headers["location"] == "/list?status=all&q=%D0%B4%D1%8E%D0%BD"


def test_the_list_row_shows_the_score_when_it_is_visible(client, listed):
    html = client.get("/list?status=all").text

    by_name = dict(zip(list_names(html), list_scores(html)))
    assert by_name == {"Магическая битва": "", "Дюна: часть вторая": "9+", "Пацаны": "ср. 9", "Дюна": ""}


# ---- the score in a row (spec 9.2c · 7, 7.2) ------------------------------------------------------------------------

LABELS = [scores.label(step) for step in scores.SCALE]


def test_every_row_has_a_button_with_its_list(client, archive):
    html = client.get("/archive?group=score&open=none&open=9&open=10").text

    assert '<span class="score-button unscored" aria-hidden="true">Оценить</span>' in html
    assert f'hx-post="/archive/score/{archive["dune"]}?group=score"' in html
    assert score_list(html, "Дюна") == (["Без оценки"] + LABELS, ["9+"], "Оценка: «Дюна»")


def test_the_first_choice_says_what_taking_the_score_off_leaves(client, session_factory):
    put(session_factory, "Нет")
    put(session_factory, "Средняя", TitleKind.SERIES, seasons=[(True, 27), (True, 25)])
    put(session_factory, "Своя и средняя", TitleKind.SERIES, score=30, seasons=[(True, 27), (True, 25)])
    put(session_factory, "Своя", score=21)

    html = client.get("/archive").text

    assert score_list(html, "Нет")[:2] == (["Оценить"] + LABELS, ["Оценить"])
    assert score_list(html, "Средняя")[:2] == (["ср. 9−"] + LABELS, ["ср. 9−"])
    assert score_list(html, "Своя и средняя")[:2] == (["По сезонам: 9−"] + LABELS, ["10"])
    assert score_list(html, "Своя")[:2] == (["Без оценки"] + LABELS, ["7"])


def test_an_old_score_below_five_stands_in_its_group_and_last_in_its_list(client, session_factory):
    put(session_factory, "Старая", score=12)
    put(session_factory, "Старый сериал", TitleKind.SERIES, seasons=[(True, 12)])

    html = client.get("/archive?group=score").text

    assert [(name, names) for name, _, _, names in groups_of(html)] == [("Оценка 4", ["Старый сериал", "Старая"])]
    assert score_list(html, "Старая")[:2] == (["Без оценки"] + LABELS + ["4"], ["4"])
    assert score_list(html, "Старый сериал")[:2] == (["ср. 4"] + LABELS, ["ср. 4"])


def test_a_score_moves_the_row_to_its_group_and_keeps_the_folds(client, archive):
    answer = press(client, archive["quit"], "27", "?group=score", ["none"])

    assert answer.status_code == 200 and "<html" not in answer.text and 'class="groupings"' not in answer.text
    assert said(answer.text) == "Оценка 9: «Бросил сериал»"
    assert groups_of(answer.text) == [
        ("Оценка 10", 1, True, ["Аватар"]), ("Оценка 9", 3, False, ["Дюна", "Бросил сериал", "Пацаны"]),
    ]  # «Без оценки» went and nothing else was unfolded: the first group is
    assert answer.headers["HX-Replace-Url"] == "/archive?group=score"
    for piece in ("list-filter-icon", "list-picked", "list-panel", "list-form-hidden"):
        assert re.search(rf'id="{piece}"[^>]* hx-swap-oob="true"', answer.text), piece
    assert len(re.findall(r'<a id="group-\w+" [^>]* hx-swap-oob="true">', answer.text)) == 7


def test_the_unfolded_groups_stay_unfolded_after_a_score(client, archive):
    answer = press(client, archive["dune"], "25", "?group=score", ["9", "none"])

    assert opened(answer.text) == ["Оценка 9", "Без оценки"]  # «Оценка 8», where the row went, keeps its fold
    assert groups_of(answer.text)[2] == ("Оценка 8", 1, False, ["Дюна"])
    assert answer.headers["HX-Replace-Url"] == "/archive?group=score&open=9&open=none"


def test_under_a_search_every_group_comes_unfolded(client, archive):
    answer = press(client, archive["quit"], "27", f"?group=score&q={quote('а')}", ["10"])

    assert [unfolded for _, _, unfolded, _ in groups_of(answer.text)] == [True, True]
    assert answer.headers["HX-Replace-Url"] == f"/archive?group=score&q={quote('а')}"


def test_a_score_taken_off_says_so_and_the_average_comes_back(client, archive, session_factory):
    own = put(session_factory, "Свой", TitleKind.SERIES, score=30, seasons=[(True, 27)])

    off = press(client, archive["dune"], "", opened=["2026-10"])
    back = press(client, own, "", opened=["2026-10"])

    assert said(off.text) == "Оценка снята: «Дюна»" and row_of(off.text, "Дюна").score is None
    assert said(back.text) == "Средняя по сезонам: «Свой»" and row_of(back.text, "Свой").score == "ср. 9"


@pytest.mark.parametrize("raw", ["14", "31", "abc", "9.5"])
def test_a_value_that_is_no_step_is_a_notice_with_nothing_stored(client, archive, session_factory, raw):
    answer = press(client, archive["dune"], raw, opened=["2026-10"])

    assert answer.status_code == 200 and said(answer.text) == "Такой оценки нет" and opened(answer.text) == ["Октябрь 2026"]
    with session_factory() as session:
        assert session.get(Title, archive["dune"]).score == 28


def test_a_title_that_is_gone_or_cannot_be_scored_says_so_over_fresh_results(client, archive):
    gone = press(client, 999, "27", opened=["2026-11"])
    long = press(client, "9" * 20, "27", opened=["2026-11"])
    brought_back = press(client, archive["want"], "27", opened=["2026-11"])

    assert said(gone.text) == said(long.text) == "Этого тайтла уже нет в списке"
    assert said(brought_back.text) == "Оценку ставят только просмотренному"
    assert len(shown(brought_back.text)) == 4


@pytest.mark.parametrize("raw, notice", [("27", "Оценка 9: «Дюна»"), ("14", "Такой оценки нет")])
def test_a_score_without_htmx_goes_back_to_the_page_with_the_notice(client, archive, raw, notice):
    answer = press(client, archive["dune"], raw, "?group=score&kind=movie", headers={})

    assert answer.status_code == 303 and answer.headers["location"] == "/archive?group=score&kind=movie"
    assert notice in client.get(answer.headers["location"]).text


def test_the_list_of_a_row_sends_its_choice_with_the_ticked_boxes(client, archive):
    html = client.get("/archive").text
    form = re.search(r'<form class="row-score"[^>]*>', html).group(0)

    assert 'hx-trigger="change"' in form and 'hx-target="#results"' in form and 'hx-include="#results .fold"' in form
    assert 'hx-disabled-elt="find select"' in form
    assert html.index('id="archive-notice"') < html.index('class="groupings"')


def test_a_score_needs_a_sign_in(client, archive, session_factory):
    anonymous = TestClient(client.app, follow_redirects=False)

    assert anonymous.post(f"/archive/score/{archive['dune']}", data={"score": "27"}).status_code == 303
    with session_factory() as session:
        assert session.get(Title, archive["dune"]).score == 28
