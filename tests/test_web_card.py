"""The card of a title in the browser: what it shows for a film, a series and an anime, the buttons of each state, and
the presses (a mark of a season, «Отметить все вышедшие», «Посмотрел», «Удалить») on the real core with fake sources."""

import ast
import asyncio
import logging
import re
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anime_fakes import FakeAniList, FakeShikimori
from app import language
from app.runtime import Health
from app.tracker.core import Tracker, UnknownSeason, UnknownTitle
from app.tracker.db import create_session_factory
from app.tracker.seasons import Episode, Season
from app.tracker.sources.shikimori_anime import ShikimoriAnimeSource
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.tracker.sources.tmdb_series import SeriesSnapshot
from app.web import create_web_app
from app.web.posters import image_sources
from season_helpers import season_id
from web_helpers import without_icons, card_status, menu_buttons, menu_item, notice_text

WEB = Path(__file__).resolve().parent.parent / "app" / "web"
PASSWORD = "correct horse battery"
T0 = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)
HTMX = {"HX-Request": "true"}
GONE = "Этого тайтла больше нет в списке"


def weekly(first_day, count):
    start = datetime.fromisoformat(first_day)
    return tuple(Episode(n + 1, start + timedelta(weeks=n)) for n in range(count))


FILM = MovieSnapshot(
    external_id="1", name="Дюна", original_name="Dune", year=2021, genres=["фантастика", "драма"],
    poster_path="/dune.jpg", overview="Пол Атрейдес едет на Арракис.",
    theatrical_date=date(2027, 3, 12), digital_date=None,
)
OUT = replace(FILM, external_id="5", theatrical_date=date(2021, 9, 15))  # the same film once it is out: it takes the marks
NASTY = MovieSnapshot(
    external_id="2", name='<script>alert("x")</script> & «Q»', original_name='"><img src=x onerror=y>', year=2000,
    genres=["<b>жанр</b>"], overview="<i>описание</i>",
)
SHOW = SeriesSnapshot(
    external_id="10", name="Идущий", original_name="Running", year=2026, genres=["драма"],
    poster_path="/run.jpg", overview="Сериал про бег.",
    seasons=[
        Season(1, "Сезон 1", 8, weekly("2026-03-02", 8)),
        Season(2, "Магическая битва", 8, weekly("2026-09-07", 8)),
        Season(3, "Сезон 3", 8, ()),
    ],
)
ENDED = SeriesSnapshot(
    external_id="11", name="Закрытый", original_name="Closed", year=2020, genres=[],
    seasons=[Season(1, "Сезон 1", 6, weekly("2020-01-06", 6))], status="Ended",
)
EMPTY = SeriesSnapshot(external_id="12", name="Пустой", original_name="Empty", year=2027, genres=[], seasons=[])
LONG = MovieSnapshot(external_id="3", name="Длинный", original_name="Long", year=2020, genres=[], overview="а" * 241)
EXACT = MovieSnapshot(external_id="4", name="Ровный", original_name="Even", year=2020, genres=[], overview="б" * 240)
# the name with quotes, «&» and an emoji, and an original name of its own: what a press copies
MARKED = MovieSnapshot(
    external_id="6", name='Кот «Ё» & "Ко" 🐈', original_name="Cat & Co", year=2020, genres=[],
)
SAME = MovieSnapshot(external_id="7", name="Один", original_name="Один", year=2020, genres=[])
ABYSS = "34599"


class FakeSender:
    async def send(self, message, actions=()):
        pass


class FakeSource:
    def __init__(self, key, *snapshots):
        self.source_key = key
        self.by_id = {s.external_id: s for s in snapshots}

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        return self.by_id.get(external_id)


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def tracker():
    return Tracker(
        create_session_factory("sqlite://"), clock=lambda: T0, sender=FakeSender(),
        sources={
            "movie": FakeSource("tmdb_movie", FILM, OUT, NASTY, LONG, EXACT, MARKED, SAME),
            "series": FakeSource("tmdb_tv", SHOW, ENDED, EMPTY),
            "anime": ShikimoriAnimeSource(FakeShikimori(), FakeAniList()),
        },
    )


def make_client(tracker, tmp_path, shikimori_base_url=""):
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(
        health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker,
        image_sources=image_sources("https://shikimori.io"), shikimori_base_url=shikimori_base_url,
    )
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


@pytest.fixture
def client(tracker, tmp_path):
    return make_client(tracker, tmp_path)


def add(tracker, kind, external_id):
    return run(tracker.add_title(kind, external_id)).title_id


def buttons(html):
    """The captions of the buttons of a card: the pressed ones (form buttons) and the openers of a question."""
    return re.findall(r'<span class="idle">([^<]+)</span>', html) + menu_buttons(html)


def copy_names(html):
    """The names a press copies, as a browser reads the text of their spans; the markup of each is exactly the macro's."""
    found = re.findall(r'<span class="copy-name" data-copy-name role="button" tabindex="0" '
                       r'aria-describedby="copy-hint">(.*?)</span>', html, re.S)
    assert len(found) == html.count("data-copy-name")
    return [unescape(name) for name in found]


def season_rows(html):
    """The rows of «Сезоны»: (label, detail, pill, has a box, checked, has a score)."""
    found = []
    for row in re.findall(r'<li class="row season-row">(.*?)</li>', html, re.S):
        label = re.search(r'<span class="row-name">([^<]+)</span>', row).group(1)
        detail = re.search(r'<span class="row-detail">([^<]+)</span>', row)
        pill = re.search(r'<span class="pill">([^<]+)</span>', row)
        box = re.search(r'<input class="box" type="checkbox" name="watched" value="1"( checked)?>', row)
        found.append((
            label, detail.group(1) if detail else "", pill.group(1) if pill else "", box is not None,
            bool(box and box.group(1)), 'class="score score-quiet"' in row,
        ))
    return found


def seasons_of(html):
    """The labels of the seasons: the ones with a check box and the ones without."""
    rows = season_rows(html)
    return [r[0] for r in rows if r[3]], [r[0] for r in rows if not r[3]]


def block(html, heading_id):
    """The block card whose heading has this id."""
    found = re.search(rf'<section class="[^"]*" aria-labelledby="{heading_id}">.*?</section>', html, re.S)
    return found.group(0) if found else ""


def plain_rows(section):
    """The rows of «Выход» or «Фильмы франшизы»: (name, line under it, pill)."""
    found = []
    for row in re.findall(r'<li class="row">(.*?)</li>', section, re.S):
        detail = re.search(r'<span class="row-detail">([^<]+)</span>', row)
        pill = re.search(r'<span class="pill">([^<]+)</span>', row)
        name = re.search(r'<span class="row-name">([^<]+)</span>', row).group(1)
        found.append((name, detail.group(1) if detail else "", pill.group(1) if pill else ""))
    return found


def actions(html):
    """The buttons of the actions card: (caption, the main one)."""
    card = re.search(r'<section class="card actions-card".*?</section>', html, re.S)
    if card is None:
        return []
    return [(caption, not secondary) for secondary, caption in re.findall(
        r'<button type="submit"( class="secondary")?><span class="idle">([^<]+)</span>', card.group(0))]


# ---- what the card shows ------------------------------------------------------------------------------------

def test_both_names_of_a_card_are_pressed_to_be_copied_each_exactly(tracker, client):
    marked, same = add(tracker, "movie", "6"), add(tracker, "movie", "7")

    html = client.get(f"/titles/{marked}").text

    assert copy_names(html) == ['Кот «Ё» & "Ко" 🐈', "Cat & Co"]  # the year stands in the line of the kind
    assert re.search(r'<h1><span class="copy-name" [^>]*>[^<]*</span></h1>', html)
    assert copy_names(client.get(f"/titles/{same}").text) == ["Один"]  # equal names: one span


def test_the_notice_of_a_copy_is_in_the_page_hidden_and_outside_the_card(tracker, client):
    film = add(tracker, "movie", "5")

    html = client.get(f"/titles/{film}").text
    drawn_anew = client.post(f"/titles/{film}/watched", headers=HTMX).text

    notice = '<p id="copied" class="notice" role="status" hidden><span></span></p>'
    hint = '<span id="copy-hint" class="visually-hidden">Нажмите, чтобы скопировать</span>'
    assert notice in without_icons(html) and hint in html
    assert 'id="copied"' not in drawn_anew and 'id="copy-hint"' not in drawn_anew  # a card drawn anew keeps them
    assert html.index('id="card"') < html.index('id="copy-hint"') and copy_names(drawn_anew)


def test_the_poster_of_a_card_is_a_button_that_opens_it_on_the_whole_screen(tracker, client):
    film = add(tracker, "movie", "1")

    html = without_icons(client.get(f"/titles/{film}").text)

    assert '<button type="button" class="poster-open" popovertarget="full-poster" aria-label="Открыть постер">' in html
    window = re.search(r'<div id="full-poster" class="full-poster" popover aria-label="Постер">(.*?)</div>', html, re.S)
    assert re.findall(r"<button[^>]*>", window.group(1)) == [
        '<button type="button" class="full-close" popovertarget="full-poster" popovertargetaction="hide" '
        'aria-label="Закрыть">',
    ]
    assert re.findall(r"<img[^>]*>", window.group(1)) == [
        '<img src="https://image.tmdb.org/t/p/w342/dune.jpg" alt="">',  # the poster of the page, loaded already
        '<img src="https://image.tmdb.org/t/p/original/dune.jpg" alt="" loading="lazy">',  # asked for at the opening
    ]
    assert html.count("/t/p/original/") == 1
    ids = re.findall(r' id="([^"]+)"', html)
    assert len(ids) == len(set(ids))


def test_a_card_without_a_poster_has_no_button_and_no_window(tracker, client):
    bare = add(tracker, "movie", "6")

    html = client.get(f"/titles/{bare}").text

    assert "poster-open" not in html and "full-poster" not in html and 'class="poster poster-large"' in html


def test_only_the_card_and_the_look_have_names_that_copy():
    templates = Path(__file__).resolve().parent.parent / "app" / "web" / "templates"
    users = {path.name for path in templates.glob("*.html") if "copy_name" in path.read_text(encoding="utf-8")}

    # none of the five lists (Лента, Список, Архив, Поиск, «Входящие») draws a name that copies
    assert users == {"macros.html", "card_body.html", "search_preview.html"}



def test_the_card_of_a_film_has_its_facts_its_dates_and_its_buttons(tracker, client):
    film = add(tracker, "movie", "1")

    page = client.get(f"/titles/{film}")

    assert page.status_code == 200
    html = page.text
    assert copy_names(html) == ["Дюна", "Dune"]
    assert "🎬 Фильм · 2021 · фантастика, драма" in html
    assert card_status(html) == "Хочу посмотреть"
    assert '<p class="overview">Пол Атрейдес едет на Арракис.</p>' in html  # a short one is not folded
    assert plain_rows(block(html, "release-heading")) == [("В кино", "", "12 марта 2027"), ("Цифровой релиз", "не объявлен", "")]
    assert 'src="https://image.tmdb.org/t/p/w342/dune.jpg"' in html and "poster-large" in html
    assert buttons(html) == ["Да, удалить", "Удалить"]  # out in March 2027: only «Удалить» until then
    assert "Сезоны" not in html and "Отметить все вышедшие" not in html and "Продолжения" not in html


def test_the_card_is_a_page_with_the_menu_the_list_marked_and_the_title_in_the_tab(tracker, client):
    film = add(tracker, "movie", "1")

    html = client.get(f"/titles/{film}").text

    assert 'aria-label="Разделы"' in html and 'id="telegram-note"' in html and "<title>Дюна · Трекер релизов</title>" in html
    assert menu_item(html, "/list") == ("Список", True) and "page-heading" not in html  # its name is the heading of the card


def test_the_card_of_a_series_lists_the_seasons_with_marks_the_names_and_an_announced_one_without_a_mark(tracker, client):
    series = add(tracker, "series", "10")

    html = client.get(f"/titles/{series}").text

    rows = season_rows(html)
    assert rows[0] == ("Сезон 1", "вышло 8 из 8", "", True, False, False)
    assert rows[1][0] == "Сезон 2" and rows[1][1].startswith("Магическая битва · вышло 7 из 8, следующая — ") and rows[1][3]
    assert rows[2] == ("Сезон 3", "анонсирован, дата не объявлена", "", False, False, False)
    assert '<h2 class="block-title" id="seasons-heading">Сезоны<span class="block-aside">посмотрено 0 из 2</span></h2>' in html
    assert buttons(html) == ["Отметить все вышедшие", "Бросил", "Да, удалить", "Удалить"]
    assert "Посмотрел" not in html and "Премьера в кино" not in html
    assert 'src="https://image.tmdb.org/t/p/w342/run.jpg"' in html and "Сериал про бег." in html


def test_a_ticked_season_is_checked_and_each_box_sends_to_its_own_season(tracker, client):
    series = add(tracker, "series", "10")
    run(tracker.set_season_watched(series, season_id(tracker, series, 2), True))

    html = client.get(f"/titles/{series}").text

    boxes = re.findall(r'<form class="row-mark-form" method="post" action="([^"]+)" hx-post="[^"]+" hx-trigger="change"[^>]*>\s*<label class="row-check"><input class="box" type="checkbox" name="watched" value="1"( checked)?>', html)
    assert boxes == [(f"/titles/{series}/seasons/{season_id(tracker, series, 1)}", ""), (f"/titles/{series}/seasons/{season_id(tracker, series, 2)}", " checked")]


def test_the_mark_all_button_goes_when_every_released_season_is_marked(tracker, client):
    series = add(tracker, "series", "10")
    run(tracker.mark_all_released(series))

    html = client.get(f"/titles/{series}").text

    assert "Отметить все вышедшие" not in html


def test_a_series_without_seasons_says_so(tracker, client):
    empty = add(tracker, "series", "12")

    html = client.get(f"/titles/{empty}").text

    assert "Сезонов пока нет" in html and seasons_of(html) == ([], [])
    assert buttons(html) == ["Да, удалить", "Удалить"]  # nothing out: only «Удалить»


def test_the_card_of_an_anime_lists_the_seasons_and_all_the_films_of_the_franchise(tracker, client):
    anime = add(tracker, "anime", ABYSS)

    html = client.get(f"/titles/{anime}").text

    assert "🎌 Аниме" in html and "Фильмы франшизы" in html
    films = plain_rows(block(html, "films-heading"))
    assert len(films) == 5 and films[0] == ("Созданный в Бездне: Начало путешествия", "2019", "")
    assert films[-1][1].endswith("анонсирован")
    marked, _ = seasons_of(html)
    assert any(line.startswith("Сезон 2") for line in marked) and "Отметить все вышедшие" in html
    assert buttons(html)[-2:] == ["Да, удалить", "Удалить"] and "Посмотрел" not in buttons(html)


def test_a_watched_film_without_a_sequel_check_has_restore_and_delete_and_no_sequels_block(tracker, client):
    film = add(tracker, "movie", "5")
    run(tracker.mark_watched(film))  # this core has no sequel source: there is no check to show

    html = client.get(f"/titles/{film}").text

    assert card_status(html) == "Посмотрел" and buttons(html) == ["Вернуть в список", "Да, удалить", "Удалить"]
    assert "Продолжения" not in html


def test_a_closed_series_with_every_season_marked_says_how_to_bring_it_back(tracker, client):
    ended = add(tracker, "series", "11")
    run(tracker.set_season_watched(ended, season_id(tracker, ended, 1), True))

    html = client.get(f"/titles/{ended}").text

    assert card_status(html) == "Посмотрел"
    assert "Все вышедшие сезоны просмотрены, сериал закрыт. Чтобы вернуть его в список, снимите галочку сезона" in html
    assert buttons(html) == ["Да, удалить", "Удалить"] and "Отметить все вышедшие" not in html
    assert " checked>" in html  # the mark can be taken off


def test_an_open_series_has_no_closed_line(tracker, client):
    series = add(tracker, "series", "10")

    assert "сериал закрыт" not in client.get(f"/titles/{series}").text


def test_the_delete_row_of_the_menu_opens_a_question_with_the_name_and_a_way_out(tracker, client):
    film = add(tracker, "movie", "1")

    html = client.get(f"/titles/{film}").text

    menu = re.search(r'<div id="card-menu" class="card-menu" popover>(.*?)</div>', html, re.S).group(1)
    assert re.search(r'<button type="button" class="card-menu-item menu-delete" popovertarget="delete-question"><svg [^>]*>.*?</svg><span>Удалить</span></button>', menu, re.S)
    question = re.search(r'<div id="delete-question" class="delete-question" popover>(.*?)\n  </div>', html, re.S).group(1)
    assert '<p class="question-text">Удалить «Дюна» со всеми сезонами и событиями?</p>' in question
    assert f'<form method="post" action="/titles/{film}/delete" hx-post="/titles/{film}/delete"' in question
    assert '<button type="submit" class="danger"><span class="idle">Да, удалить</span><span class="busy">Удаляю…</span></button>' in question
    assert '<button type="button" class="secondary" popovertarget="card-menu" popovertargetaction="hide">Отмена</button>' in question
    assert "hx-confirm" not in html and "<details" not in html  # the old «Удалить» at the bottom is gone


def test_a_title_that_is_not_there_is_the_404_page_with_the_link_to_the_list(client):
    page = client.get("/titles/99999")

    assert page.status_code == 404 and "Этого тайтла нет в списке" in page.text
    assert '<a class="button-link secondary" href="/list">Открыть Список</a>' in page.text and "<html" in page.text
    assert '<a class="button-link main" href="/">На Ленту</a>' in page.text


@pytest.mark.parametrize("path", ["/titles/abc", "/titles/1.5", "/titles/-"])
def test_an_address_that_is_not_a_number_is_a_404(client, path):
    assert client.get(path).status_code == 404


def test_the_card_needs_a_sign_in(tracker, tmp_path):
    film = add(tracker, "movie", "1")
    anonymous = TestClient(make_client(tracker, tmp_path).app, follow_redirects=False)

    assert anonymous.get(f"/titles/{film}").status_code == 303
    assert anonymous.post(f"/titles/{film}/delete").status_code == 303
    assert run(tracker.title_card(film)) is not None


def test_a_name_with_markup_is_text_in_every_place_of_the_card(tracker, client):
    nasty = add(tracker, "movie", "2")

    html = client.get(f"/titles/{nasty}").text

    assert "<script>alert" not in html and "&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt;" in html
    assert "<img src=x" not in html and "&lt;b&gt;жанр&lt;/b&gt;" in html and "&lt;i&gt;описание&lt;/i&gt;" in html
    assert html.count("Удалить «&lt;script&gt;") == 1


# ---- the presses --------------------------------------------------------------------------------------------

def test_a_tick_marks_the_season_and_answers_with_the_fresh_card(tracker, client):
    series = add(tracker, "series", "10")

    answer = client.post(f"/titles/{series}/seasons/{season_id(tracker, series, 1)}", data={"watched": "1"}, headers=HTMX)

    assert answer.status_code == 200 and "<html" not in answer.text and 'id="card"' in answer.text
    assert run(tracker.title_card(series)).seasons.watched == (1,)
    assert re.search(r'name="watched" value="1" checked>', answer.text)
    assert card_status(answer.text) == "Смотрю"  # the status was recounted without a reload


def test_taking_the_tick_off_asks_for_the_state_without_the_box(tracker, client):
    series = add(tracker, "series", "10")
    run(tracker.set_season_watched(series, season_id(tracker, series, 1), True))

    answer = client.post(f"/titles/{series}/seasons/{season_id(tracker, series, 1)}", headers=HTMX)  # an unchecked box sends nothing

    assert answer.status_code == 200 and run(tracker.title_card(series)).seasons.watched == ()


def test_a_double_press_gives_what_the_screen_shows(tracker, client):
    series = add(tracker, "series", "10")

    for _ in range(2):
        client.post(f"/titles/{series}/seasons/{season_id(tracker, series, 1)}", data={"watched": "1"}, headers=HTMX)

    assert run(tracker.title_card(series)).seasons.watched == (1,)


def test_the_same_press_without_htmx_is_a_303_to_the_card(tracker, client):
    series = add(tracker, "series", "10")

    answer = client.post(f"/titles/{series}/seasons/{season_id(tracker, series, 1)}", data={"watched": "1"})

    assert answer.status_code == 303 and answer.headers["location"] == f"/titles/{series}"
    assert run(tracker.title_card(series)).seasons.watched == (1,)


def test_a_season_that_is_gone_is_the_fresh_card_with_a_line(tracker, client):
    series = add(tracker, "series", "10")

    answer = client.post(f"/titles/{series}/seasons/{season_id(tracker, series, 3)}", data={"watched": "1"}, headers=HTMX)  # season 3 has nothing out
    unknown = client.post(f"/titles/{series}/seasons/9", data={"watched": "1"}, headers=HTMX)

    for response in (answer, unknown):
        assert response.status_code == 200 and "Этого сезона больше нет — карточка обновлена" in response.text
        assert 'id="card"' in response.text and "<html" not in response.text
    assert run(tracker.title_card(series)).seasons.watched == ()


def test_a_box_with_a_season_of_another_title_changes_nothing(tracker, client):
    first, series = add(tracker, "series", "10"), add(tracker, "series", "11")

    answer = client.post(f"/titles/{series}/seasons/{season_id(tracker, first, 1)}", data={"watched": "1"}, headers=HTMX)

    assert answer.status_code == 200 and "Этого сезона больше нет — карточка обновлена" in answer.text
    assert run(tracker.title_card(first)).seasons.watched == () and run(tracker.title_card(series)).seasons.watched == ()


def test_a_season_that_is_gone_without_htmx_shows_the_line_once_on_the_card(tracker, client):
    series = add(tracker, "series", "10")

    answer = client.post(f"/titles/{series}/seasons/9", data={"watched": "1"})
    first = client.get(answer.headers["location"])
    second = client.get(answer.headers["location"])

    assert answer.status_code == 303
    assert "Этого сезона больше нет — карточка обновлена" in first.text
    assert "Этого сезона больше нет" not in second.text


def test_mark_all_released_marks_the_seasons_and_answers_with_the_card(tracker, client):
    series = add(tracker, "series", "10")

    answer = client.post(f"/titles/{series}/released-watched", headers=HTMX)

    assert answer.status_code == 200 and "Отметить все вышедшие" not in answer.text
    assert run(tracker.title_card(series)).seasons.watched == (1, 2)
    assert client.post(f"/titles/{series}/released-watched").status_code == 303


def test_watched_makes_the_film_watched_and_the_card_shows_it(tracker, client):
    film = add(tracker, "movie", "5")

    answer = client.post(f"/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and card_status(answer.text) == "Посмотрел"
    assert buttons(answer.text) == ["Вернуть в список", "Да, удалить", "Удалить"]
    assert run(tracker.title_card(film)).status == "watched"


@pytest.mark.parametrize("kind, external_id, path, words", [
    ("movie", "1", "watched", "Фильм ещё не вышел"),
    ("movie", "1", "dropped", "Фильм ещё не вышел"),
    ("series", "12", "dropped", "Сериал ещё не вышел"),
])
def test_a_mark_of_a_title_not_out_is_the_fresh_card_with_a_notice(tracker, client, kind, external_id, path, words):
    title_id = add(tracker, kind, external_id)

    answer = client.post(f"/titles/{title_id}/{path}", headers=HTMX)

    assert answer.status_code == 200 and answer.text.lstrip().startswith('<div id="card"')
    assert notice_text(answer.text) == f"{words} — отметить можно после выхода"
    assert card_status(answer.text) == "Хочу посмотреть" and buttons(answer.text) == ["Да, удалить", "Удалить"]

    plain = client.post(f"/titles/{title_id}/{path}")  # without HTMX the notice crosses to the card

    assert plain.status_code == 303 and plain.headers["location"] == f"/titles/{title_id}"
    assert notice_text(client.get(f"/titles/{title_id}").text) == f"{words} — отметить можно после выхода"
    assert run(tracker.title_card(title_id)).status == "want"


def test_watched_twice_is_just_the_fresh_card(tracker, client):
    film = add(tracker, "movie", "5")
    client.post(f"/titles/{film}/watched", headers=HTMX)

    answer = client.post(f"/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and card_status(answer.text) == "Посмотрел"


@pytest.mark.parametrize("path", ["/seasons/1", "/released-watched", "/watched"])
def test_a_press_on_a_card_whose_title_was_deleted_elsewhere_is_the_gone_fragment_with_200(tracker, client, path):
    film = add(tracker, "movie", "1")
    run(tracker.delete_title(film))

    answer = client.post(f"/titles/{film}{path}", headers=HTMX)

    assert answer.status_code == 200 and GONE in answer.text and '<a href="/list">Открыть Список</a>' in answer.text
    assert "<html" not in answer.text


def test_a_press_without_htmx_on_a_title_deleted_elsewhere_is_the_404_page(tracker, client):
    film = add(tracker, "movie", "1")
    run(tracker.delete_title(film))

    answer = client.post(f"/titles/{film}/watched")

    assert answer.status_code == 404 and GONE in answer.text


def test_a_title_deleted_between_the_press_and_the_fresh_card_is_the_gone_fragment(tracker, client, monkeypatch):
    film = add(tracker, "movie", "1")
    real = tracker.title_card

    async def vanished(title_id):
        await tracker.delete_title(title_id)
        return await real(title_id)

    monkeypatch.setattr(Tracker, "title_card", lambda self, title_id: vanished(title_id))

    answer = client.post(f"/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and GONE in answer.text


@pytest.mark.parametrize("path", ["/seasons/1", "/released-watched", "/watched", "/delete"])
def test_an_unexpected_error_is_logged_and_told_in_a_fragment(tracker, client, monkeypatch, caplog, path):
    film = add(tracker, "movie", "1")

    async def broken(self, *args, **kwargs):
        raise RuntimeError("the database is gone")

    for name in ("set_season_watched", "mark_all_released", "mark_watched", "delete_title"):
        monkeypatch.setattr(Tracker, name, broken)

    with caplog.at_level(logging.ERROR):
        answer = client.post(f"/titles/{film}{path}", headers=HTMX)

    assert answer.status_code == 200 and "Не получилось" in answer.text and "Скопировать сведения" in answer.text
    assert "<html" not in answer.text and "the database is gone" not in answer.text.split("<pre", 1)[0]  # only in the window
    assert any(r.exc_info for r in caplog.records if "unexpected error" in r.getMessage())


def test_a_card_page_the_core_cannot_read_is_the_500_page(tracker, client, monkeypatch, caplog):
    film = add(tracker, "movie", "1")

    async def broken(self, title_id):
        raise RuntimeError("no database")

    monkeypatch.setattr(Tracker, "title_card", broken)

    with caplog.at_level(logging.ERROR):
        page = client.get(f"/titles/{film}")

    assert page.status_code == 500 and "Не получилось" in page.text and "no database" not in page.text.split("<pre", 1)[0]


# ---- deleting -----------------------------------------------------------------------------------------------

def test_deleting_removes_the_title_and_goes_to_the_list_with_a_line(tracker, client):
    film = add(tracker, "movie", "1")

    answer = client.post(f"/titles/{film}/delete", headers=HTMX)

    assert answer.status_code == 200 and answer.headers["HX-Redirect"] == "/list"
    assert run(tracker.title_card(film)) is None
    shown = client.get("/list").text
    assert notice_text(shown) == "Удалено: «Дюна»"
    assert 'class="notice"' not in client.get("/list").text  # shown once


def test_deleting_without_htmx_is_a_303_to_the_list(tracker, client):
    film = add(tracker, "movie", "1")

    answer = client.post(f"/titles/{film}/delete")

    assert answer.status_code == 303 and answer.headers["location"] == "/list"
    assert "Удалено: «Дюна»" in client.get("/list").text


def test_deleting_a_title_that_is_already_gone_says_so_on_the_list(tracker, client):
    film = add(tracker, "movie", "1")
    client.post(f"/titles/{film}/delete", headers=HTMX)
    client.get("/list")

    answer = client.post(f"/titles/{film}/delete", headers=HTMX)

    assert answer.status_code == 200 and answer.headers["HX-Redirect"] == "/list"
    assert "Этого тайтла уже нет в списке" in client.get("/list").text


def test_a_name_with_markup_is_text_in_the_line_after_deleting(tracker, client):
    nasty = add(tracker, "movie", "2")

    client.post(f"/titles/{nasty}/delete", headers=HTMX)
    shown = client.get("/list").text

    assert "<script>alert" not in shown and "Удалено: «&lt;script&gt;" in shown


def test_a_press_from_a_foreign_page_is_refused_and_changes_nothing(tracker, client):
    film = add(tracker, "movie", "1")

    answer = client.post(f"/titles/{film}/delete", headers={"Origin": "http://evil.example"})

    assert answer.status_code == 403 and run(tracker.title_card(film)) is not None


# ---- the frame of the card (spec 9.2c · 3, section 8) ------------------------------------------------------------

def menu_link(html):
    """The link row of the menu «⋯»: (words, address); None — there is none."""
    found = re.search(r'<a class="card-menu-item" href="([^"]+)" target="_blank" rel="noopener" data-outside><svg [^>]*>.*?</svg><span>([^<]+)</span></a>', html, re.S)
    return None if found is None else (found.group(2), found.group(1))


def test_the_menu_opens_the_page_of_a_film_and_of_a_series_on_tmdb(tracker, client):
    film, series = add(tracker, "movie", "1"), add(tracker, "series", "10")

    assert menu_link(client.get(f"/titles/{film}").text) == ("Открыть в TMDb", "https://www.themoviedb.org/movie/1")
    assert menu_link(client.get(f"/titles/{series}").text) == ("Открыть в TMDb", "https://www.themoviedb.org/tv/10")


def test_the_menu_opens_an_anime_on_the_shikimori_site_of_the_settings(tracker, tmp_path):
    anime = add(tracker, "anime", ABYSS)
    own = run(tracker.title_card(anime)).source

    html = make_client(tracker, tmp_path, "https://shikimori.example/api").get(f"/titles/{anime}").text

    assert own.key == "shikimori"
    assert menu_link(html) == ("Открыть в Shikimori", f"https://shikimori.example/animes/{own.external_id}")


@pytest.mark.parametrize("site", ["https://shikimori.example/api", ""])
def test_in_english_the_menu_opens_an_anime_on_myanimelist_by_the_same_number(tracker, tmp_path, site):
    anime = add(tracker, "anime", ABYSS)
    own = run(tracker.title_card(anime)).source
    language.choose(language.Language.EN)

    html = make_client(tracker, tmp_path, site).get(f"/titles/{anime}").text

    assert menu_link(html) == ("Open on MyAnimeList", f"https://myanimelist.net/anime/{own.external_id}")


def test_a_title_without_its_id_or_without_a_shikimori_site_has_no_link_row_but_keeps_delete(tracker, client, monkeypatch):
    film, anime = add(tracker, "movie", "1"), add(tracker, "anime", ABYSS)
    real = Tracker.title_card

    async def without_id(self, title_id):
        card = await real(self, title_id)
        return replace(card, source=None) if card and title_id == film else card

    monkeypatch.setattr(Tracker, "title_card", without_id)

    for title_id in (film, anime):  # the client of the fixture has no SHIKIMORI_BASE_URL
        html = client.get(f"/titles/{title_id}").text
        assert menu_link(html) is None and 'class="card-menu-line"' not in html and menu_buttons(html) == ["Удалить"]


def test_the_head_has_the_cover_of_the_poster_and_the_pill_of_the_status(tracker, client):
    film, empty = add(tracker, "movie", "1"), add(tracker, "series", "12")

    html = client.get(f"/titles/{film}").text
    bare = client.get(f"/titles/{empty}").text

    assert '<div class="cover"><img src="https://image.tmdb.org/t/p/w342/dune.jpg" alt="" aria-hidden="true"' in html
    assert '<div class="cover"></div>' in bare  # no poster: the plain tint band
    pill = re.search(r'<p class="status-pill (status-\w+)"><svg [^>]*>(.*?)</svg><span>([^<]+)</span></p>', html, re.S)
    assert pill.groups() == ("status-want", '<path d="M7 4h10v16l-5-4-5 4z"/>', "Хочу посмотреть")
    assert "Статус:" not in html


@pytest.mark.parametrize("act, css, drawing", [
    ("mark_watched", "status-watched", '<path d="M20 6 9 17l-5-5"/>'),
    ("mark_dropped", "status-dropped", '<path d="M7 7l10 10M17 7L7 17"/>'),
])
def test_the_pill_takes_the_class_and_the_drawing_of_the_status(tracker, client, act, css, drawing):
    film = add(tracker, "movie", "5")
    run(getattr(tracker, act)(film))

    html = client.get(f"/titles/{film}").text

    assert re.search(rf'<p class="status-pill {css}"><svg [^>]*>{re.escape(drawing)}</svg>', html)


def test_a_description_over_240_characters_folds_and_one_of_240_does_not(tracker, client):
    long, exact = add(tracker, "movie", "3"), add(tracker, "movie", "4")

    folded = client.get(f"/titles/{long}").text
    plain = client.get(f"/titles/{exact}").text

    assert ('<details class="overview">\n  <summary><span class="overview-text">' + "а" * 241 + '</span>'
            '<span class="overview-more">Ещё</span><span class="overview-less">Свернуть</span></summary>') in folded
    assert f'<p class="overview">{"б" * 240}</p>' in plain and "<details" not in plain


def test_the_seen_count_counts_the_seasons_that_are_out_and_a_series_without_any_has_none(tracker, client):
    series, empty = add(tracker, "series", "10"), add(tracker, "series", "12")
    run(tracker.set_season_watched(series, season_id(tracker, series, 2), True))

    html = client.get(f"/titles/{series}").text

    assert '<span class="block-aside">посмотрено 1 из 2</span>' in html
    assert 'class="block-aside"' not in client.get(f"/titles/{empty}").text
    assert [row[5] for row in season_rows(html)] == [False, True, False]  # the score only with the mark


def test_mark_all_and_the_closed_note_stand_inside_the_block_of_the_seasons(tracker, client):
    series, ended = add(tracker, "series", "10"), add(tracker, "series", "11")
    run(tracker.set_season_watched(ended, season_id(tracker, ended, 1), True))

    seasons = block(client.get(f"/titles/{series}").text, "seasons-heading")
    closed = block(client.get(f"/titles/{ended}").text, "seasons-heading")

    assert '<button type="submit" class="secondary small"><span class="idle">Отметить все вышедшие</span>' in seasons
    assert '<p class="hint block-note">Все вышедшие сезоны просмотрены, сериал закрыт.' in closed


def test_each_block_carries_the_code_of_its_colour_mark(tracker, client):
    film, anime = add(tracker, "movie", "1"), add(tracker, "anime", ABYSS)

    html = client.get(f"/titles/{anime}").text

    assert '<section class="card block mark-seasons" aria-labelledby="seasons-heading">' in html
    assert '<section class="card block mark-films" aria-labelledby="films-heading">' in html
    assert '<section class="card block mark-seasons" aria-labelledby="release-heading">' in client.get(f"/titles/{film}").text


@pytest.mark.parametrize("kind, external_id, act, expected", [
    ("movie", "1", None, []),  # not out yet: no actions card
    ("movie", "3", None, [("Посмотрел", True), ("Бросил", False)]),  # no date, an earlier year: out
    ("movie", "5", "mark_watched", [("Вернуть в список", True)]),
    ("movie", "5", "mark_dropped", [("Вернуть в список", True)]),
    ("series", "10", None, [("Бросил", False)]),
    ("series", "10", "mark_dropped", [("Вернуть в список", True)]),
    ("anime", ABYSS, None, [("Бросил", False)]),
])
def test_the_main_button_of_the_actions_card_is_the_step_forward(tracker, client, kind, external_id, act, expected):
    title_id = add(tracker, kind, external_id)
    if act:
        run(getattr(tracker, act)(title_id))

    assert actions(client.get(f"/titles/{title_id}").text) == expected


def test_a_series_closed_by_its_marks_has_no_actions_card(tracker, client):
    ended = add(tracker, "series", "11")
    run(tracker.set_season_watched(ended, season_id(tracker, ended, 1), True))

    assert 'actions-card' not in client.get(f"/titles/{ended}").text


def test_a_press_answers_with_the_whole_card_with_the_menu_and_the_question_closed(tracker, client):
    film = add(tracker, "movie", "3")

    answer = client.post(f"/titles/{film}/dropped", headers=HTMX)

    assert answer.text.lstrip().startswith('<div id="card" class="card-page">')
    assert '<div id="card-menu" class="card-menu" popover>' in answer.text  # closed: no `open`, nothing remembers it
    assert '<div id="delete-question" class="delete-question" popover>' in answer.text
    assert '<details class="overview">' in answer.text  # folded again
    assert 'class="back-bar"' not in answer.text  # the bar is the page's, outside `#card`


# ---- the rules of the web ------------------------------------------------------------------------------------

def test_the_card_module_reaches_the_core_only_through_the_facade_and_the_pure_modules():
    for node in ast.walk(ast.parse((WEB / "card.py").read_text(encoding="utf-8"))):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = getattr(node, "module", None) or node.names[0].name
            assert module.split(".")[0] not in {"sqlalchemy", "alembic"}, module
            assert not module.startswith("app.tracker.") or module.split(".")[2] in {"core", "cards", "kinds", "models", "moment_words", "season_words"}, module


def test_the_card_is_a_module_with_a_router_of_its_own_and_the_app_only_assembles_it(tracker, tmp_path):
    from web_helpers import all_routes

    app = make_client(tracker, tmp_path).app

    mine = {route.path for route in all_routes(app) if route.endpoint.__module__ == "app.web.card"}
    assert mine == {
        "/titles/{title_id:int}", "/titles/{title_id:int}/seasons/{season_id:int}", "/titles/{title_id:int}/released-watched",
        "/titles/{title_id:int}/watched", "/titles/{title_id:int}/dropped", "/titles/{title_id:int}/restore",
        "/titles/{title_id:int}/follow", "/titles/{title_id:int}/delete", "/titles/{title_id:int}/score",
        "/titles/{title_id:int}/zog", "/titles/{title_id:int}/zog/reject",
        "/titles/{title_id:int}/seasons/{season_id:int}/score", "/titles/{title_id:int}/started",
        "/titles/{title_id:int}/platforms/{platform}", "/titles/{title_id:int}/playstation",
        "/titles/{title_id:int}/trailer",
    }
    assert app.url_path_for("card", title_id=5) == "/titles/5"


def test_the_core_raises_what_the_card_catches():
    assert issubclass(UnknownTitle, Exception) and issubclass(UnknownSeason, Exception)
