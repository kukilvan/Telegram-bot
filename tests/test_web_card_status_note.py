"""The statuses in their new words on the web and in the bot (spec 9.2c · 3, 4.1, 4.3 and 5): the card's pill and the
status note under it, the rows of the Список and the rows of statuses of the Список and the Архив, the first line of
the bot's card and the hint of a game in another status. On the real core with fake sources; the pages go through the
web app."""

import asyncio
import re
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.runtime import Health
from app.tracker.actions import card_actions
from app.tracker.cards import TitleCard, format_card
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import Title, TitleKind, TitleStatus
from app.tracker.pollers.game_russian import HINT_OTHER_STATUS
from app.tracker.seasons import Episode, Season
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.tracker.sources.tmdb_series import SeriesSnapshot
from app.web import create_web_app
from web_helpers import card_status

PASSWORD = "correct horse battery"
T0 = datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc)

SOON = MovieSnapshot(
    external_id="1", name="Одиссея", original_name="The Odyssey", year=2027, genres=[],
    theatrical_date=date(2027, 7, 17),
)
HOME = MovieSnapshot(
    external_id="2", name="Дюна", original_name="Dune", year=2021, genres=[],
    theatrical_date=date(2021, 9, 15), digital_date=date(2021, 10, 22),
)
SHOW = SeriesSnapshot(
    external_id="10", name="Укрытие", original_name="Silo", year=2023, genres=[],
    seasons=[
        Season(1, "Сезон 1", 4, tuple(Episode(n + 1, datetime(2026, 3, 2) + timedelta(weeks=n)) for n in range(4))),
        Season(2, "Сезон 2", 4, (Episode(1, datetime(2027, 7, 8)),)),
    ],
)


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
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory):
    return Tracker(
        session_factory, clock=lambda: T0, sender=FakeSender(),
        sources={"movie": FakeSource("tmdb_movie", SOON, HOME), "series": FakeSource("tmdb_tv", SHOW)},
    )


@pytest.fixture
def client(tracker, tmp_path):
    health = Health()
    health.bot_running = health.scheduler_running = True
    health.scheduler_mark = health.clock()
    app = create_web_app(health=health.report, password=PASSWORD, secret_file=tmp_path / "web_secret", tracker=tracker)
    client = TestClient(app, follow_redirects=False)
    assert client.post("/login", data={"password": PASSWORD}).status_code == 303
    return client


def add(tracker, kind, external_id):
    return run(tracker.add_title(kind, external_id)).title_id


def note(html):
    found = re.search(r'<p class="status-note">([^<]*)</p>', html)
    return found.group(1) if found else None


def list_statuses(html):
    """The statuses of the rows of the Список: the line under the name is «год · статус» (spec 9.2c · 4, 2.6)."""
    return re.findall(r'<span class="list-line">(?:\d{4} · )?([^<]*)</span>', html)


def filter_row(html, first, last):
    """The labels of the row of filters from `first` to `last` (the count of a link of the Список left out)."""
    labels = re.findall(r'<a href="[^"]*"(?: hx-get="[^"]*" hx-target="#results")?(?: aria-current="true")?>([^<]*?)(?: <span class="count">\d+</span>)?</a>', html)
    start = labels.index(first)
    return labels[start:labels.index(last, start) + 1]


# ---- the card ------------------------------------------------------------------------------------------------------

def test_a_film_not_out_says_when_it_comes_to_the_cinema(tracker, client):
    html = client.get(f"/titles/{add(tracker, 'movie', '1')}").text

    assert card_status(html) == "Хочу посмотреть"
    assert note(html) == "Выйдет в кино 17 июля 2027"


def test_a_film_out_at_home_and_then_watched(tracker, client):
    film = add(tracker, "movie", "2")
    assert note(client.get(f"/titles/{film}").text) == "Можно смотреть дома с 22 октября 2021"

    run(tracker.mark_watched(film))
    html = client.get(f"/titles/{film}").text

    assert card_status(html) == "Посмотрел"
    assert note(html) == "Посмотрел 24 октября 2026"


def test_the_day_of_the_status_is_on_the_owners_clock(tracker, client, session_factory):
    film = add(tracker, "movie", "2")
    run(tracker.mark_watched(film))
    with session_factory() as session:
        session.execute(update(Title).where(Title.id == film).values(status_changed_at=datetime(2026, 3, 11, 22, 30)))
        session.commit()
    run(tracker.set_delivery_rules(tz_name="Europe/Moscow"))

    assert note(client.get(f"/titles/{film}").text) == "Посмотрел 12 марта 2026"


def test_a_series_waiting_says_all_is_seen_and_the_next_season(tracker, client):
    show = add(tracker, "series", "10")
    assert note(client.get(f"/titles/{show}").text) == "Вышел 1 сезон · 2 сезон — 8 июля 2027"

    run(tracker.mark_all_released(show))
    html = client.get(f"/titles/{show}").text

    assert card_status(html) == "Жду новый сезон"
    assert note(html) == "Все вышедшие посмотрены · 2 сезон — 8 июля 2027"


def test_a_press_answers_with_the_pill_and_the_note_fresh(tracker, client):
    film = add(tracker, "movie", "1")

    html = client.post(f"/titles/{film}/dropped", headers={"HX-Request": "true"}).text

    assert card_status(html) == "Бросил"
    assert note(html) == "Бросил 24 октября 2026"


# ---- the list, the archive, the bot ---------------------------------------------------------------------------------

def test_the_list_says_the_kinds_words_and_its_filters_say_the_filter_words(tracker, client):
    add(tracker, "movie", "1")
    add(tracker, "series", "10")

    html = client.get("/list").text

    assert list_statuses(html) == ["Хочу посмотреть", "Хочу посмотреть"]
    # the links with no title behind them are not shown in the Список (spec 9.2c · 4, 2.5)
    assert filter_row(html, "Хочу", "Весь список") == ["Хочу", "Весь список"]
    assert filter_row(client.get("/list?status=dropped").text, "Хочу", "Весь список") == ["Хочу", "Бросил", "Весь список"]


def test_the_archive_filters_and_rows(tracker, client):
    run(tracker.mark_watched(add(tracker, "movie", "2")))
    run(tracker.mark_dropped(add(tracker, "series", "10")))

    html = client.get("/archive").text

    assert filter_row(html, "Посмотрел", "Бросил") == ["Посмотрел", "Бросил"]  # «Прошёл» has no title: it is not shown
    assert re.findall(r'<span class="dropped-word">([^<]*)</span>', html) == ["Бросил"]  # the only status a row names


@pytest.mark.parametrize("kind, status, line", [
    (TitleKind.MOVIE, TitleStatus.WANT, "🎬 Фильм · Хочу посмотреть"),
    (TitleKind.SERIES, TitleStatus.IN_PROGRESS, "📺 Сериал · Смотрю"),
    (TitleKind.GAME, TitleStatus.WANT, "🎮 Игра · Хочу поиграть"),
    (TitleKind.GAME, TitleStatus.COMPLETED, "🎮 Игра · Прошёл"),
])
def test_the_first_line_of_the_bots_card(kind, status, line):
    card = TitleCard(id=1, kind=kind, name="Тайтл", original_name="", year=None, genres=[], status=status, platform_note="—")
    assert format_card(card).splitlines()[0] == line


def test_the_bots_card_has_no_status_note(tracker):
    card = run(tracker.title_card(add(tracker, "movie", "1")))
    assert card.release_note == "Выйдет в кино 17 июля 2027"
    assert "Выйдет в кино" not in format_card(card)


def test_the_hint_of_a_game_in_another_status():
    assert HINT_OTHER_STATUS == "Игра не в «Хочу поиграть» и не в «Играю» — русский язык больше не проверяется"


# ---- the finish buttons wait for the release; the rows of filters (the owner's remarks to ticket 08) ----------------

def actions_of(html):
    return [a for a in re.findall(r"<span class=\"idle\">([^<]+)</span>", html) if a != "Да, удалить"]  # not the question


def test_a_film_not_out_can_only_be_deleted_and_one_out_has_its_buttons(tracker, client):
    soon = client.get(f"/titles/{add(tracker, 'movie', '1')}").text

    assert actions_of(soon) == [] and 'class="card actions-card"' not in soon and "Удалить" in soon
    assert actions_of(client.get(f"/titles/{add(tracker, 'movie', '2')}").text) == ["Посмотрел", "Бросил"]


def test_the_bots_card_of_a_film_not_out_has_no_watched_button(tracker):
    soon, home = (run(tracker.title_card(add(tracker, "movie", n))) for n in ("1", "2"))
    assert [a.label for a in card_actions(soon)] == ["🗑 Удалить"]
    assert [a.label for a in card_actions(home)][0] == "✅ Посмотрел"


def headings(html):
    return re.findall(r'<p class="filters-heading">([^<]*)</p>', html)


def test_the_rows_of_filters_stand_apart_under_their_headings(tracker, client):
    run(tracker.mark_watched(add(tracker, "movie", "2")))

    listed, archived = client.get("/list").text, client.get("/archive").text

    assert headings(listed) == ["Тип", "Статус", "Выход", "Сортировка"] and listed.count('<div class="filter-group">') == 4
    assert headings(archived) == ["Тип", "Жанр", "Статус"] and archived.count('<div class="filter-group">') == 3


def test_a_second_press_on_a_chosen_filter_puts_its_row_back(tracker, client):
    add(tracker, "movie", "1")

    html = client.get("/list?kind=movie&status=want&order=name").text

    chosen = r'" hx-get="[^"]*" hx-target="#results" aria-current="true">'
    assert re.search(r'<a href="/list\?status=want&amp;order=name' + chosen + 'Фильмы <span', html)
    assert re.search(r'<a href="/list\?kind=movie&amp;order=name' + chosen + 'Хочу <span', html)
    assert re.search(r'<a href="/list\?kind=movie&amp;status=want' + chosen + 'По названию</a>', html)
