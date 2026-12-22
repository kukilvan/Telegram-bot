"""The feed in the browser (ticket 05 of part 5.3, ticket 04 of 9.2c): the three blocks with their fold boxes, counts and
what is open at the first opening, the date lines of «Скоро» and «Недавно», the row of «Позже», the rows as cards
with the name, one line and the pill of the hour, the poster or the icon, the empty blocks, «Посмотрел» and «Следить»
under the pill and their errors, the escaping.
On the real core (titles, seasons and events put straight into the database) with fake sources; the presses go through
the web app."""

import ast
import asyncio
import logging
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.runtime import Health
from app.tracker import movie_events, sequel_events
from app.tracker.moment_words import format_day_month, format_short_day, weekday_name
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.models import (
    EpisodeRecord, Event, ExternalId, PartRecord, SeasonRecord, SourceSnapshot, Title, TitleKind, TitleStatus,
)
from app.tracker.series_events import EPISODE_OUT
from app.tracker.sources.tmdb_movies import MovieSnapshot
from app.tracker.sources.tmdb_sequels import SequelSnapshot
from app.web import create_web_app
from app.web.posters import image_sources
from web_helpers import menu_item, notice_text

PASSWORD = "correct horse battery"
NOW = datetime(2026, 10, 30, 12, 0)  # a Friday, naive UTC like everything stored
TODAY = NOW.date()
MSK = timezone(timedelta(hours=3))
HTMX = {"HX-Request": "true"}
GONE = "Этого тайтла больше нет в списке"
SEQUEL_THREE = MovieSnapshot(external_id="3", name="Дюна: Часть третья", original_name="Dune 3", year=2028, genres=[])
ROOT = Path(__file__).resolve().parent.parent


class FakeSender:
    async def send(self, message, actions=()):
        pass


class FakeSource:
    source_key = "tmdb_movie"

    def __init__(self, *snapshots):
        self.by_id = {s.external_id: s for s in snapshots}
        self.failing = False

    async def suggest(self, query):
        return []

    async def snapshot(self, external_id):
        if self.failing:
            raise ConnectionError("TMDb is down")
        return self.by_id.get(external_id)


class FakeSequelSource:
    source_key = "tmdb_sequels"

    async def snapshot(self, external_id):
        return SequelSnapshot(own_date=date(2021, 9, 15), parts=[])


def run(coro):
    return asyncio.run(coro)


def at(days, hour=12):
    return datetime.combine(TODAY + timedelta(days=days), time(hour))


def day(days):
    return TODAY + timedelta(days=days)


@pytest.fixture
def movies():
    return FakeSource(SEQUEL_THREE)


@pytest.fixture
def session_factory():
    return create_session_factory("sqlite://")


@pytest.fixture
def tracker(session_factory, movies):
    return Tracker(
        session_factory, clock=lambda: NOW.replace(tzinfo=timezone.utc), sender=FakeSender(),
        sources={"movie": movies}, sequel_sources={"movie": FakeSequelSource()}, default_tz=MSK,
    )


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


def put_title(session_factory, name, kind=TitleKind.SERIES, status=TitleStatus.WANT, poster=None, year=2021):
    """`year`: a film without dates is out by a past one («Вышло»)."""
    with session_factory() as session:
        title = Title(
            kind=kind, name=name, original_name=name, year=year, genres=[], poster_path=poster,
            status=status, tracking_enabled=True, added_at=NOW, status_changed_at=NOW,
        )
        session.add(title)
        session.commit()
        return title.id


def put_season(session_factory, title_id, number, episodes, parts=()):
    with session_factory() as session:
        record = SeasonRecord(title_id=title_id, number=number, name=f"Сезон {number}", episode_count=None, watched=False)
        session.add(record)
        session.flush()
        session.add_all(EpisodeRecord(season_id=record.id, number=n, air_at=moment) for n, moment in episodes.items())
        session.add_all(
            PartRecord(title_id=title_id, season_id=record.id, number=index, first_episode=first, episode_count=count,
                       shikimori_id=f"{title_id}-{number}-{index}")
            for index, (first, count) in enumerate(parts, 1)
        )
        session.commit()


def put_movie_dates(session_factory, title_id, external_id):
    with session_factory() as session:
        session.add(ExternalId(title_id=title_id, source="tmdb_movie", external_id=external_id, role="primary"))
        state = movie_events.MovieDates(None, None).to_state()
        session.add(SourceSnapshot(title_id=title_id, source="tmdb_movie", state=state, observed_at=NOW))
        session.commit()


def put_event(session_factory, title_id, type_, text, found, data=None):
    with session_factory() as session:
        session.add(Event(type=type_, title_id=title_id, payload={"text": text, **(data or {})},
                          dedup_key=f"{type_}:{title_id}:{found.isoformat()}:{text}", detected_at=found))
        session.commit()


def block_of(html, block):
    """The markup of one block of the feed (`recent`, `soon`, `later`)."""
    section = re.search(rf'<section class="feed-block feed-{block}" aria-labelledby="block-{block}-name">(.*?)</section>',
                        html, re.S)
    assert section, block
    return section.group(1)


def words(markup):
    """The text of a piece of markup, tags and the icon of the poster dropped."""
    return " ".join(re.sub(r"<[^>]+>", " ", re.sub(r'<span class="poster-icon".*?</span>', "", markup)).split())


def rows_of(html, block):
    """The rows of one block of the feed as the text of each."""
    return [words(row) for row in re.findall(r'<li class="feed-row">(.*?)</li>', block_of(html, block), re.S)]


def days_of(html, block):
    """The date lines of one block: «Сегодня пт, 30 октября»."""
    return [words(line) for line in re.findall(r'<h3 class="feed-day">(.*?)</h3>', block_of(html, block), re.S)]


def empty_of(html, block):
    """The words of an empty block (with the markup of its link), or None."""
    found = re.search(r'<p class="feed-empty">(.*?)</p>', block_of(html, block), re.S)
    return found and found.group(1)


def head_of(html, block):
    """(open at the opening, the count) of a block."""
    box = re.search(rf'<input class="fold visually-hidden" type="checkbox" id="block-{block}"[^>]*>', html).group(0)
    count = re.search(r'<span class="block-count">([^<]*)</span>', block_of(html, block))
    return " checked" in box, count and count.group(1)


def titles_in_feed(client):
    return client.get("/").text


# ---- the page ----------------------------------------------------------------------------------------------------

def test_the_feed_is_the_main_page_and_the_stub_is_gone(client, session_factory):
    put_title(session_factory, "Укрытие")

    page = client.get("/")

    assert page.status_code == 200 and '<h1 class="page-heading">Лента</h1>' in page.text and "Скоро будет" not in page.text
    assert menu_item(page.text, "/") == ("Лента", True) and page.text.count('aria-current="page"') == 1
    assert '<section class="card">' not in page.text  # the blocks stand on the page colour (style Р3)


def test_the_days_of_soon_are_today_tomorrow_and_then_the_weekday_and_date(client, session_factory):
    show = put_title(session_factory, "Укрытие")
    put_season(session_factory, show, 2, {4: at(-1), 5: at(0), 6: at(1), 7: at(3)})

    html = client.get("/").text

    assert days_of(html, "soon") == ["Сегодня пт, 30 октября", "Завтра сб, 31 октября", "Понедельник 2 ноября"]
    assert [r for r in rows_of(html, "soon")] == [
        "Укрытие Сезон 2, серия 5", "Укрытие Сезон 2, серия 6", "Укрытие Сезон 2, серия 7",
    ]
    assert '<span class="title-name">Укрытие</span>' in html and '<span class="feed-event">Сезон 2, серия 5</span>' in html
    assert empty_of(html, "later") == "Дальше 14 дней пока ничего не объявлено"  # nothing later: the empty block


def test_later_has_one_row_per_title_with_the_day_in_the_pill(client, session_factory):
    show = put_title(session_factory, "Пацаны")
    put_season(session_factory, show, 5, {1: at(20), 2: at(27)})

    html = client.get("/").text

    assert rows_of(html, "later") == [f"Пацаны Сезон 5 — премьера {format_short_day(day(20))}"]
    assert f'<span class="pill">{format_short_day(day(20))}</span>' in block_of(html, "later")
    assert days_of(html, "later") == ["Ноябрь 2026"]
    assert "ничего не выходит" in html and "Найдите тайтл в Поиске" not in html  # «Позже» has a row: no link


def test_an_anime_row_has_the_hour_on_the_owners_clock(client, session_factory):
    anime = put_title(session_factory, "Магическая битва", TitleKind.ANIME)
    put_season(session_factory, anime, 1, {1: at(-7, 15), 4: at(0, 15)}, parts=[(1, None)])

    html = client.get("/").text

    assert rows_of(html, "soon") == ["Магическая битва Сезон 1, серия 4 18:00"]
    assert '<span class="pill">18:00</span>' in html  # no «в» in the pill


def test_the_days_of_recent_are_today_yesterday_and_then_the_weekday_and_date(client, session_factory):
    show = put_title(session_factory, "Укрытие")
    for days, number in ((0, 5), (-1, 4), (-3, 3)):
        put_event(session_factory, show, EPISODE_OUT, f"📺 Укрытие — вышла серия {number}\nСезон 2", at(days),
                  {"season": 2, "episode": number})

    html = client.get("/").text

    assert days_of(html, "recent") == ["Сегодня пт, 30 октября", "Вчера чт, 29 октября", "Вторник 27 октября"]
    assert rows_of(html, "recent") == [  # the name, the event line without it, the hour it was found (15:00 in Moscow)
        "Укрытие Вышла серия 5 15:00", "Укрытие Вышла серия 4 15:00", "Укрытие Вышла серия 3 15:00",
    ]
    assert "Сезон 2" not in block_of(html, "recent")  # the other lines of the message are in the card and in Telegram


def test_every_row_leads_to_the_card_and_has_the_poster_or_the_icon(client, session_factory):
    shown = put_title(session_factory, "С постером", poster="/abc.jpg")
    bare = put_title(session_factory, "Без постера")
    put_season(session_factory, shown, 1, {1: at(1)})  # tomorrow: today's would be out at adding, a row of «Недавно» too
    put_season(session_factory, bare, 1, {1: at(1)})

    html = client.get("/").text

    assert f'<a class="row-link" href="/titles/{shown}">' in html and f'<a class="row-link" href="/titles/{bare}">' in html
    assert html.count("https://image.tmdb.org/t/p/w92/abc.jpg") == 1
    assert html.count('<span class="poster-icon" aria-hidden="true">📺</span>') == 2  # the icon stays under any picture


def test_the_day_of_a_row_follows_the_owners_clock_not_utc(client, session_factory):
    anime = put_title(session_factory, "Ночное", TitleKind.ANIME)
    put_season(session_factory, anime, 1, {1: at(0, 23)}, parts=[(1, None)])  # 23:00 UTC is 02:00 tomorrow in Moscow

    html = client.get("/").text

    assert days_of(html, "soon") == ["Завтра сб, 31 октября"] and rows_of(html, "soon")[0].endswith(" 02:00")


# ---- the blocks --------------------------------------------------------------------------------------------------

def test_the_three_blocks_stand_in_order_each_with_its_box_heading_count_and_body(client, session_factory):
    put_title(session_factory, "Укрытие")

    html = client.get("/").text

    keys = re.findall(r'<section class="feed-block feed-(\w+)" aria-labelledby="block-\1-name">', html)
    assert keys == ["recent", "soon", "later"]
    for key, name in (("recent", "Недавно"), ("soon", "Скоро"), ("later", "Позже")):
        block = block_of(html, key)
        assert re.search(rf'^\s*<input class="fold visually-hidden" type="checkbox" id="block-{key}" name="open" value="1"'
                         rf'( checked)? aria-controls="block-{key}-body"\s[^>]*>\s*<h2 class="block-head"><label for="block-{key}">',
                         block), key  # the box first, then the heading: the style folds by siblings
        assert f'<span class="block-name" id="block-{key}-name">{name}</span>' in block
        assert '<svg class="icon chevron" ' in block and '<path d="m6 9 6 6 6-6"/>' in block
        assert f'<div class="block-body" id="block-{key}-body">' in block


def test_until_a_fold_soon_is_open_and_recent_and_later_are_folded_at_every_opening(client, session_factory):
    show = put_title(session_factory, "Укрытие")
    put_season(session_factory, show, 2, {5: at(1), 6: at(30)})
    put_event(session_factory, show, EPISODE_OUT, "📺 Укрытие — вышла серия 4", at(0, 9), {"season": 2, "episode": 4})

    for _ in range(2):
        html = client.get("/").text
        assert [head_of(html, b)[0] for b in ("recent", "soon", "later")] == [False, True, False]


def test_the_counts_say_how_many_rows_and_later_counts_titles(client, session_factory):
    for number in range(5):
        far = put_title(session_factory, f"Далёкий {number}")
        put_season(session_factory, far, 1, {1: at(20 + number)})
    near = put_title(session_factory, "Близкий")
    put_season(session_factory, near, 1, {1: at(1), 2: at(2)})
    put_event(session_factory, near, "x", "событие", at(0, 9))

    html = client.get("/").text

    assert head_of(html, "recent") == (False, "1 за неделю")
    assert head_of(html, "soon") == (True, "2 за 14 дней")  # a title on two days counts twice
    assert head_of(html, "later") == (False, "5 тайтлов")


@pytest.mark.parametrize("count, words", [(1, "1 тайтл"), (2, "2 тайтла")])
def test_the_count_of_later_follows_the_number(client, session_factory, count, words):
    for number in range(count):
        put_season(session_factory, put_title(session_factory, f"Далёкий {number}"), 1, {1: at(20)})

    assert head_of(client.get("/").text, "later") == (False, words)


def test_a_row_with_a_button_has_the_pill_above_it_at_the_side_and_a_row_without_has_no_side(client, session_factory):
    wanted = put_title(session_factory, "Дюна", TitleKind.MOVIE)
    show = put_title(session_factory, "Укрытие")
    put_event(session_factory, wanted, movie_events.RELEASED, "🎬 Дюна — вышел в кино", at(0, 7))
    put_event(session_factory, show, EPISODE_OUT, "📺 Укрытие — вышла серия 5", at(0, 6), {"season": 2, "episode": 5})

    rows = re.findall(r'<li class="feed-row">(.*?)</li>', block_of(client.get("/").text, "recent"), re.S)

    film, series = rows
    side = film.split('<div class="row-side">')[1]
    assert side.index('<span class="pill">10:00</span>') < side.index('<button type="submit" class="secondary">')
    assert '<span class="title-name">Дюна</span>' in film and '<span class="feed-event">Вышел в кино</span>' in film
    assert "row-side" not in series and '<span class="pill">09:00</span></a>' in " ".join(series.split()).replace("> <", "><")


# ---- the empty places --------------------------------------------------------------------------------------------

def test_an_empty_list_says_so_and_has_no_blocks(client):
    html = client.get("/").text

    assert '<p class="feed-empty">В списке пока ничего нет. <a href="/search">Найдите тайтл в Поиске</a></p>' in html
    assert "feed-block" not in html


def test_nothing_coming_and_nothing_later_says_so_with_a_link_to_the_search(client, session_factory):
    put_title(session_factory, "Тихий")

    html = client.get("/").text

    assert empty_of(html, "recent") == "За неделю ничего не случилось"
    assert empty_of(html, "soon") == "В ближайшие 14 дней ничего не выходит"
    assert empty_of(html, "later") == 'Дальше 14 дней пока ничего не объявлено. <a href="/search">Найдите тайтл в Поиске</a>'
    assert [head_of(html, block) for block in ("recent", "soon", "later")] == [(False, None), (True, None), (False, None)]


def test_nothing_coming_but_something_later_says_so_and_then_shows_later(client, session_factory):
    show = put_title(session_factory, "Пацаны")
    put_season(session_factory, show, 5, {1: at(30)})

    html = client.get("/").text

    assert empty_of(html, "soon") == "В ближайшие 14 дней ничего не выходит"
    assert html.index('id="block-recent"') < html.index("ничего не выходит") < html.index('id="block-later"')
    assert "Найдите тайтл в Поиске" not in html


def test_nothing_recent_says_so(client, session_factory):
    show = put_title(session_factory, "Укрытие")
    put_season(session_factory, show, 2, {5: at(1)})  # not out yet: nothing came out before adding either
    put_event(session_factory, show, EPISODE_OUT, "📺 Укрытие — вышла серия 1", at(-8), {"season": 1, "episode": 1})  # eight days ago

    html = client.get("/").text

    assert "За неделю ничего не случилось" in html and "вышла серия 1" not in html



def test_what_came_out_before_adding_is_a_row_of_recent_with_its_grey_line_no_hour_and_no_buttons(client, session_factory):
    show = put_title(session_factory, "Одни из нас")
    put_season(session_factory, show, 2, {2: at(-9, 0), 3: at(-2, 0)})  # KI-29

    html = client.get("/").text

    assert days_of(html, "recent") == [f"{weekday_name(day(-2))} {format_day_month(day(-2))}"]
    assert rows_of(html, "recent") == ["Одни из нас Сезон 2, серия 3 · вышла до добавления в список"]
    assert f'<a class="row-link" href="/titles/{show}">' in html
    assert "За неделю ничего не случилось" not in html and "row-side" not in html and 'class="pill"' not in html

# ---- the buttons -------------------------------------------------------------------------------------------------

def announce(session_factory, dune, sequel_id="3"):
    put_event(session_factory, dune, sequel_events.SEQUEL_ANNOUNCED, f"🎬 Анонсировано продолжение {sequel_id}", at(0, 6),
              {"kind": "movie", "sequel_id": sequel_id})


def test_the_buttons_are_where_the_core_gave_them(client, session_factory):
    wanted = put_title(session_factory, "Дюна", TitleKind.MOVIE)
    seen = put_title(session_factory, "Аватар", TitleKind.MOVIE, TitleStatus.WATCHED)
    put_event(session_factory, wanted, movie_events.RELEASED, "🎬 Дюна — вышел в кино", at(0, 6))
    put_event(session_factory, seen, movie_events.DIGITAL, "🎬 Аватар — цифровой релиз", at(0, 7))
    announce(session_factory, seen)

    html = client.get("/").text

    assert html.count(f'"/feed/titles/{wanted}/watched"') == 2  # the form and its htmx address
    assert f"/feed/titles/{seen}/watched" not in html
    assert html.count('<span class="idle">Посмотрел</span><span class="busy">Сохраняю…</span>') == 1
    assert '<input type="hidden" name="kind" value="movie">' in html and '<input type="hidden" name="external_id" value="3">' in html
    assert '<span class="idle">Следить</span><span class="busy">Добавляю…</span>' in html


def test_a_sequel_the_list_has_already_is_a_link_not_a_button(client, session_factory):
    dune = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    three = put_title(session_factory, "Дюна: Часть третья", TitleKind.MOVIE)
    put_movie_dates(session_factory, three, "3")
    announce(session_factory, dune)

    html = client.get("/").text

    assert f'<a class="in-list" href="/titles/{three}">В списке <svg class="icon" ' in html and "Следить" not in html
    assert '<path d="M20 6 9 17l-5-5"/>' in block_of(html, "recent")  # the check icon after the words


def test_watched_marks_the_film_and_answers_with_the_fresh_feed(client, tracker, session_factory):
    film = put_title(session_factory, "Дюна", TitleKind.MOVIE)
    put_event(session_factory, film, movie_events.RELEASED, "🎬 Дюна — вышел в кино", at(0, 6))

    answer = client.post(f"/feed/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and "<html" not in answer.text and 'id="feed"' in answer.text
    assert "Вышел в кино" in answer.text and "Посмотрел" not in answer.text  # the line stays, the button goes
    assert head_of(answer.text, "recent") == (True, "1 за неделю")  # the press came from «Недавно»: it stays open
    assert run(tracker.title_card(film)).status == TitleStatus.WATCHED


def test_a_film_not_out_has_no_button_and_a_press_from_an_old_page_is_a_notice(client, tracker, session_factory):
    film = put_title(session_factory, "Дюна", TitleKind.MOVIE, year=2027)
    put_event(session_factory, film, movie_events.DATE_MOVED, "🎬 Дюна — премьера перенесена", at(0, 6))
    assert "Премьера перенесена" in client.get("/").text and "Посмотрел" not in client.get("/").text

    answer = client.post(f"/feed/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and 'id="feed"' in answer.text and head_of(answer.text, "recent")[0] is True
    assert notice_text(answer.text) == "Фильм ещё не вышел — отметить можно после выхода"

    plain = client.post(f"/feed/titles/{film}/watched")

    assert plain.status_code == 303 and plain.headers["location"] == "/"
    assert notice_text(client.get("/").text) == "Фильм ещё не вышел — отметить можно после выхода"
    assert run(tracker.title_card(film)).status == TitleStatus.WANT


def test_watched_without_htmx_goes_back_to_the_feed(client, tracker, session_factory):
    film = put_title(session_factory, "Дюна", TitleKind.MOVIE)

    answer = client.post(f"/feed/titles/{film}/watched")

    assert answer.status_code == 303 and answer.headers["location"] == "/"
    assert run(tracker.title_card(film)).status == TitleStatus.WATCHED


def test_watched_of_a_film_that_is_watched_already_changes_nothing(client, tracker, session_factory):
    film = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    changed = run(tracker.title_card(film)).status

    answer = client.post(f"/feed/titles/{film}/watched", headers=HTMX)

    assert answer.status_code == 200 and 'id="feed"' in answer.text and GONE not in answer.text
    assert run(tracker.title_card(film)).status == changed


def test_follow_adds_the_sequel_and_the_fresh_feed_says_it_is_in_the_list(client, tracker, session_factory):
    dune = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    announce(session_factory, dune)

    answer = client.post("/feed/follow", data={"kind": "movie", "external_id": "3"}, headers=HTMX)

    added = [t for t in run(tracker.list_titles()) if t.name == "Дюна: Часть третья"]
    assert answer.status_code == 200 and "<html" not in answer.text and len(added) == 1
    assert f'<a class="in-list" href="/titles/{added[0].id}">В списке ' in answer.text
    assert "Следить" not in answer.text


def test_follow_without_htmx_goes_back_to_the_feed(client, tracker, session_factory):
    dune = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    announce(session_factory, dune)

    answer = client.post("/feed/follow", data={"kind": "movie", "external_id": "3"})

    assert answer.status_code == 303 and answer.headers["location"] == "/"
    assert len(run(tracker.list_titles())) == 2


def test_follow_while_the_source_is_down_is_a_line_on_top_of_the_fresh_feed(client, tracker, session_factory, movies, caplog):
    dune = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    announce(session_factory, dune)
    movies.failing = True

    with caplog.at_level(logging.WARNING):
        answer = client.post("/feed/follow", data={"kind": "movie", "external_id": "3"}, headers=HTMX)

    assert answer.status_code == 200 and "Следить" in answer.text
    assert answer.text.index("Не удалось связаться с TMDb. Попробуйте чуть позже") < answer.text.index('class="feed-block')
    assert len(run(tracker.list_titles())) == 1 and "TMDb is down" in caplog.text


def test_follow_while_the_source_is_down_without_htmx_says_so_on_the_page(client, session_factory, movies):
    dune = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    announce(session_factory, dune)
    movies.failing = True

    answer = client.post("/feed/follow", data={"kind": "movie", "external_id": "3"})

    assert answer.status_code == 303
    assert "Не удалось связаться с TMDb. Попробуйте чуть позже" in client.get("/").text
    assert "Не удалось связаться" not in client.get("/").text  # said once


def test_follow_of_a_sequel_the_source_does_not_know_says_so(client, session_factory):
    dune = put_title(session_factory, "Дюна", TitleKind.MOVIE, TitleStatus.WATCHED)
    announce(session_factory, dune, "9")

    answer = client.post("/feed/follow", data={"kind": "movie", "external_id": "9"}, headers=HTMX)

    assert "TMDb больше не знает этот тайтл. Поищите заново" in answer.text


@pytest.mark.parametrize("kind", ["game", "series", ""])
def test_follow_of_a_kind_without_sequels_is_refused(client, tracker, kind):
    answer = client.post("/feed/follow", data={"kind": kind, "external_id": "3"}, headers=HTMX)

    assert answer.status_code == 200 and "Такого типа нет" in answer.text and len(run(tracker.list_titles())) == 0


# ---- errors ------------------------------------------------------------------------------------------------------

def test_watched_of_a_title_that_is_gone_is_the_fresh_feed_with_a_line(client, session_factory):
    other = put_title(session_factory, "Укрытие")
    put_season(session_factory, other, 1, {1: at(0)})

    answer = client.post("/feed/titles/999/watched", headers=HTMX)

    assert answer.status_code == 200 and answer.text.index(GONE) < answer.text.index('class="feed-block')
    assert "Укрытие" in answer.text


def test_a_number_too_long_for_a_title_is_gone_and_the_core_is_not_asked(client, monkeypatch):
    async def asked(self, *args):
        raise AssertionError("the core was asked")

    monkeypatch.setattr(Tracker, "mark_watched", asked)

    answer = client.post(f"/feed/titles/{10 ** 20}/watched", headers=HTMX)

    assert answer.status_code == 200 and GONE in answer.text


def test_gone_without_htmx_crosses_to_the_page_as_a_notice(client):
    answer = client.post("/feed/titles/999/watched")

    assert answer.status_code == 303 and GONE in client.get("/").text


def test_an_unexpected_error_in_a_press_is_told_in_a_fragment_with_a_refresh(client, monkeypatch, caplog):
    async def broken(self, *args):
        raise RuntimeError("the database is gone")

    monkeypatch.setattr(Tracker, "mark_watched", broken)

    with caplog.at_level(logging.ERROR):
        answer = client.post("/feed/titles/1/watched", headers=HTMX)

    assert answer.status_code == 200 and "Скопировать сведения" in answer.text
    assert '<a href="/">Обновить</a>' in answer.text
    assert any(r.exc_info for r in caplog.records if "unexpected error" in r.getMessage())


def test_an_unexpected_error_on_the_page_is_a_500_with_a_refresh(client, monkeypatch):
    async def broken(self):
        raise RuntimeError("the database is gone")

    monkeypatch.setattr(Tracker, "feed", broken)

    page = client.get("/")

    assert page.status_code == 500 and "Не получилось" in page.text and '<a class="button-link main" href="/">' in page.text


# ---- escaping, sign-in, rule 10 ----------------------------------------------------------------------------------

def test_a_name_and_a_text_with_markup_are_text(client, session_factory):
    show = put_title(session_factory, '<script>alert("x")</script>')
    put_season(session_factory, show, 1, {1: at(0)})
    put_event(session_factory, show, EPISODE_OUT, '📺 <b onclick="x()">вышла</b>\n<i>серия</i> "5"', at(0), {"season": 1, "episode": 1})

    html = client.get("/").text

    assert "<script>alert" not in html and "&lt;script&gt;alert" in html
    assert "<b onclick" not in html and "&lt;b onclick" in html and "<i>серия" not in html


def test_the_presses_need_a_sign_in_and_a_foreign_origin_is_refused(client, tracker, session_factory):
    film = put_title(session_factory, "Дюна", TitleKind.MOVIE)
    anonymous = TestClient(client.app, follow_redirects=False)

    assert anonymous.get("/").status_code == 303
    assert anonymous.post(f"/feed/titles/{film}/watched").status_code == 303
    assert anonymous.post("/feed/follow", data={"kind": "movie", "external_id": "3"}).status_code == 303
    foreign = {"Origin": "http://evil.example"}
    assert client.post(f"/feed/titles/{film}/watched", headers=foreign).status_code == 403
    assert client.post("/feed/follow", data={"kind": "movie", "external_id": "3"}, headers=foreign).status_code == 403
    assert run(tracker.title_card(film)).status == TitleStatus.WANT


def test_the_feed_module_reaches_the_core_only_through_the_facade_and_pure_modules():
    tree = ast.parse((ROOT / "app" / "web" / "feed.py").read_text(encoding="utf-8"))
    seen = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("app.tracker")]

    assert seen and set(seen) <= {"app.tracker.cards", "app.tracker.core", "app.tracker.kinds", "app.tracker.models",
                           "app.tracker.moment_words"}


def test_the_feed_templates_have_no_script_and_no_inline_style():
    for name in ("feed.html", "feed_body.html"):
        text = (ROOT / "app" / "web" / "templates" / name).read_text(encoding="utf-8")
        assert "<script" not in text and "style=" not in text, name
