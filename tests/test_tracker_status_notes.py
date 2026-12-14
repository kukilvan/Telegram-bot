"""The words of the statuses and the status note (spec 9.2c · 3, 4.1 and 4.3): `cards.status_word` for every pair of
the table and its fallback, `cards.FILTER_WORDS`, `status_notes.note` for every row of the table of 4.3 and the release
part of each kind word for word — the film (`film_release`), the seasonal (`seasonal_release`) and the game
(`game_rows.release_note`) lists — on a frozen today, and the plural forms. Pure: no database."""

import pathlib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.tracker import cards, game_rows, status_notes
from app.tracker.cards import PlatformRow, TitleCard
from app.tracker.games import GameState, Release
from app.tracker.models import EpisodeTiming, TitleKind, TitleStatus
from app.tracker.platforms import WORLD, Platform
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import AIRING, RELEASED, Episode, SeasonAnnouncement, SeasonProgress, SeasonRow, SeasonsView

APP = pathlib.Path(__file__).parent.parent / "app"
TODAY = date(2026, 12, 5)
MOSCOW = ZoneInfo("Europe/Moscow")
PC, PS5, SWITCH = 6, 167, 130
S = TitleStatus


# ---- the words (4.1) ------------------------------------------------------------------------------------------------

WORDS = [
    (TitleKind.MOVIE, S.WANT, "Хочу посмотреть"), (TitleKind.MOVIE, S.WATCHED, "Посмотрел"),
    (TitleKind.MOVIE, S.DROPPED, "Бросил"),
    *[
        (kind, status, word)
        for kind in (TitleKind.SERIES, TitleKind.ANIME)
        for status, word in [
            (S.WANT, "Хочу посмотреть"), (S.IN_PROGRESS, "Смотрю"), (S.WAITING, "Жду новый сезон"),
            (S.TO_FINISH, "Досмотреть"), (S.WATCHED, "Посмотрел"), (S.DROPPED, "Бросил"),
        ]
    ],
    (TitleKind.GAME, S.WANT, "Хочу поиграть"), (TitleKind.GAME, S.IN_PROGRESS, "Играю"),
    (TitleKind.GAME, S.COMPLETED, "Прошёл"), (TitleKind.GAME, S.DROPPED, "Бросил"),
]


@pytest.mark.parametrize("kind, status, word", WORDS)
def test_every_pair_of_the_table_has_its_word(kind, status, word):
    assert cards.status_word(kind, status) == word


@pytest.mark.parametrize("kind, status", [
    (kind, status) for kind in TitleKind for status in TitleStatus
    if (kind, status) not in {(k, s) for k, s, _ in WORDS}
])
def test_a_pair_the_table_lacks_reads_the_filter_word(kind, status):
    assert cards.status_word(kind, status) == cards.FILTER_WORDS[status]


def test_a_film_in_progress_and_a_series_completed_fall_back():
    assert cards.status_word(TitleKind.MOVIE, S.IN_PROGRESS) == "Смотрю, играю"
    assert cards.status_word(TitleKind.SERIES, S.COMPLETED) == "Прошёл"
    assert cards.status_word(TitleKind.GAME, S.WAITING) == "Жду новый сезон"


def test_the_filter_words():
    assert cards.FILTER_WORDS == {
        S.WANT: "Хочу", S.IN_PROGRESS: "Смотрю, играю", S.WAITING: "Жду новый сезон", S.TO_FINISH: "Досмотреть",
        S.WATCHED: "Посмотрел", S.COMPLETED: "Прошёл", S.DROPPED: "Бросил",
    }


def test_no_status_labels_are_left_in_the_app():
    found = [p for p in APP.rglob("*.py") if "STATUS_LABELS" in p.read_text(encoding="utf-8")]
    assert found == []


# ---- the note (4.3): the progress part ------------------------------------------------------------------------------


def season(number, watched=False, out=True):
    return SeasonRow(number, number, f"Сезон {number}", watched, out, None, None)


def card(kind, status, *, rows=(), since=None, release=""):
    return TitleCard(
        id=1, kind=kind, name="Тайтл", original_name="", year=None, genres=[], status=status, season_rows=tuple(rows),
        status_since=since, release_note=release,
    )


@pytest.mark.parametrize("kind", [TitleKind.MOVIE, TitleKind.SERIES, TitleKind.GAME])
def test_want_has_only_the_release_part(kind):
    assert status_notes.note(card(kind, S.WANT, release="Выйдет в кино 17 июля 2026"), None) == "Выйдет в кино 17 июля 2026"
    assert status_notes.note(card(kind, S.WANT), None) == ""


@pytest.mark.parametrize("kind", [TitleKind.SERIES, TitleKind.ANIME])
def test_a_series_in_progress_counts_the_seasons_out(kind):
    rows = [season(1, True), season(2, True), season(3), season(4, out=False)]
    note = status_notes.note(card(kind, S.IN_PROGRESS, rows=rows, release="4 сезон анонсирован, дата не объявлена"), None)

    assert note == "Посмотрено 2 из 3 сезонов · 4 сезон анонсирован, дата не объявлена"


def test_a_series_in_progress_with_no_season_out_has_no_progress_part():
    assert status_notes.note(card(TitleKind.SERIES, S.IN_PROGRESS, rows=[season(1, out=False)]), None) == ""


def test_a_game_in_progress_says_when_it_was_started_and_where_it_is_played():
    started = datetime(2026, 11, 3, 10, 0)
    note = status_notes.note(card(TitleKind.GAME, S.IN_PROGRESS, since=started, release="играю на ПК"), MOSCOW)

    assert note == "Начал 3 ноября 2026 · играю на ПК"


def test_waiting_and_to_finish():
    rows = [season(1, True), season(2)]
    waiting = card(TitleKind.SERIES, S.WAITING, rows=rows, release="4 сезон — 8 июля 2027")

    assert status_notes.note(waiting, None) == "Все вышедшие посмотрены · 4 сезон — 8 июля 2027"
    assert status_notes.note(card(TitleKind.SERIES, S.TO_FINISH, rows=rows), None) == (
        "Сериал закончен · осталось посмотреть 1 из 2 сезонов"
    )


@pytest.mark.parametrize("kind, status, word", [
    (TitleKind.MOVIE, S.WATCHED, "Посмотрел"), (TitleKind.SERIES, S.WATCHED, "Посмотрел"),
    (TitleKind.GAME, S.COMPLETED, "Прошёл"), (TitleKind.ANIME, S.DROPPED, "Бросил"), (TitleKind.GAME, S.DROPPED, "Бросил"),
])
def test_the_archive_says_its_day_on_the_owners_clock(kind, status, word):
    late = datetime(2026, 3, 11, 22, 30)  # naive UTC: 12 March in Moscow
    assert status_notes.note(card(kind, status, since=late), MOSCOW) == f"{word} 12 марта 2026"
    assert status_notes.note(card(kind, status, since=late), None) == f"{word} 11 марта 2026"


def test_no_day_stored_leaves_the_dated_part_out():
    assert status_notes.note(card(TitleKind.MOVIE, S.WATCHED), MOSCOW) == ""
    assert status_notes.note(card(TitleKind.GAME, S.IN_PROGRESS, release="играю на ПК"), MOSCOW) == "играю на ПК"


def test_a_status_the_kind_lacks_keeps_only_the_day_of_the_archive():
    since = datetime(2026, 3, 12, 9, 0)
    assert status_notes.note(card(TitleKind.MOVIE, S.IN_PROGRESS, since=since), None) == ""
    assert status_notes.note(card(TitleKind.SERIES, S.COMPLETED, since=since), None) == "Прошёл 12 марта 2026"


@pytest.mark.parametrize("count, word", [(1, "сезона"), (2, "сезонов"), (5, "сезонов"), (11, "сезонов"), (21, "сезона")])
def test_the_genitive_after_the_number_of_seasons(count, word):
    assert status_notes.seasons_word(count) == word
    rows = [season(n, n == 1) for n in range(1, count + 1)]
    assert status_notes.note(card(TitleKind.SERIES, S.IN_PROGRESS, rows=rows), None) == f"Посмотрено 1 из {count} {word}"


@pytest.mark.parametrize("count, words", [
    (1, "Вышел 1 сезон"), (2, "Вышло 2 сезона"), (5, "Вышло 5 сезонов"), (11, "Вышло 11 сезонов"), (21, "Вышел 21 сезон"),
])
def test_the_seasons_out(count, words):
    assert status_notes.out_words(count) == words


# ---- the release part of a film -------------------------------------------------------------------------------------

AHEAD, PAST = TODAY + timedelta(days=30), TODAY - timedelta(days=30)


@pytest.mark.parametrize("theatrical, digital, note", [
    (date(2027, 7, 17), None, "Выйдет в кино 17 июля 2027"),
    (date(2027, 7, 17), date(2027, 10, 1), "Выйдет в кино 17 июля 2027"),
    (date(2026, 11, 16), date(2027, 3, 3), "В кино с 16 ноября 2026 · цифровой релиз 3 марта 2027"),
    (None, date(2027, 3, 3), "Цифровой релиз 3 марта 2027"),
    (date(2026, 10, 1), date(2026, 11, 3), "Можно смотреть дома с 3 ноября 2026"),
    (None, TODAY, "Можно смотреть дома с 5 декабря 2026"),
    (date(2026, 11, 16), None, "В кино с 16 ноября 2026 · цифровой релиз не объявлен"),
    (TODAY, None, "В кино с 5 декабря 2026 · цифровой релиз не объявлен"),
    (None, None, "Дата выхода не объявлена"),
])
def test_the_release_part_of_a_film(theatrical, digital, note):
    assert status_notes.film_release(theatrical, digital, TODAY) == note


# ---- the release part of a series and an anime ----------------------------------------------------------------------


def progress(number, released, total, status=RELEASED, part=None, next_part=None, next_part_start=None):
    return SeasonProgress(number, released, total, status, None, part, next_part, next_part_start)


def dated(day):
    return Episode(1, datetime(day.year, day.month, day.day, 12, 0))


def rough(text):
    found = ReleaseDate.parse(text)
    return Episode(1, None, EpisodeTiming.MONTH if found.month else EpisodeTiming.YEAR, found)


SEASONAL = [
    # want: the seasons out first
    (S.WANT, SeasonsView(progress(3, 8, 8), SeasonAnnouncement(4, dated(date(2027, 7, 8)))), 3,
     "Вышло 3 сезона · 4 сезон — 8 июля 2027"),
    (S.WANT, SeasonsView(progress(1, 8, 8), None), 1, "Вышел 1 сезон"),
    (S.WANT, SeasonsView(None, SeasonAnnouncement(1, rough("2027-01"))), 0, "1 сезон — в январе 2027"),
    (S.WANT, SeasonsView(None, None), 0, "Сезонов пока нет"),
    # on air
    (S.IN_PROGRESS, SeasonsView(progress(2, 5, 8, AIRING), None), 2, "2 сезон выходит: вышло 5 из 8"),
    (S.IN_PROGRESS, SeasonsView(progress(2, 5, None, AIRING, part=2), None), 2, "2 сезон, часть 2 выходит: вышло 5 из ?"),
    (S.WANT, SeasonsView(progress(2, 5, 12, AIRING), SeasonAnnouncement(3, None)), 2,
     "Вышло 2 сезона · 2 сезон выходит: вышло 5 из 12"),
    # announced
    (S.IN_PROGRESS, SeasonsView(progress(3, 12, 12), SeasonAnnouncement(4, None)), 3,
     "4 сезон анонсирован, дата не объявлена"),
    (S.WAITING, SeasonsView(progress(3, 12, 12), SeasonAnnouncement(4, rough("2027"))), 3, "4 сезон — в 2027"),
    # a complete part, the next one dated
    (S.WAITING, SeasonsView(progress(3, 12, 12, part=1, next_part=2, next_part_start=dated(date(2027, 1, 9))), None), 3,
     "3 сезон, часть 2 — 9 января 2027"),
    # out, nothing announced
    (S.WAITING, SeasonsView(progress(3, 12, 12), None), 3, "следующий сезон не анонсирован"),
    (S.IN_PROGRESS, SeasonsView(progress(3, 12, 12), None), 3, ""),
    (S.WANT, SeasonsView(progress(5, 10, 10), None), 5, "Вышло 5 сезонов"),
    # none for the other statuses
    (S.TO_FINISH, SeasonsView(progress(3, 12, 12), SeasonAnnouncement(4, None)), 3, ""),
    (S.WATCHED, SeasonsView(progress(3, 12, 12), SeasonAnnouncement(4, None)), 3, ""),
    (S.DROPPED, SeasonsView(progress(2, 5, 8, AIRING), None), 2, ""),
]


@pytest.mark.parametrize("status, view, out, note", SEASONAL)
def test_the_release_part_of_a_series(status, view, out, note):
    assert status_notes.seasonal_release(status, view, out, None) == note


def test_the_premiere_of_an_anime_is_on_the_owners_day():
    late = Episode(1, datetime(2027, 7, 7, 22, 0))  # naive UTC: 8 July in Moscow
    view = SeasonsView(progress(3, 12, 12), SeasonAnnouncement(4, late))

    assert status_notes.seasonal_release(S.WAITING, view, 3, MOSCOW) == "4 сезон — 8 июля 2027"
    assert status_notes.seasonal_release(S.WAITING, view, 3, None) == "4 сезон — 7 июля 2027"


# ---- the release part of a game -------------------------------------------------------------------------------------


def game(*releases):
    records = tuple(Release(platform=p, region=WORLD, type="full", date=ReleaseDate.parse(d)) for p, d in releases)
    return GameState(platforms=tuple(sorted({r.platform for r in records})), releases=records)


def row(platform, playing=True):
    labels = {Platform.PC: "ПК", Platform.PS5: "PS5", Platform.SWITCH: "Switch"}
    return PlatformRow(platform.value, labels[platform], "", playing)


def release(state, rows, status=S.WANT):
    return game_rows.release_note(state, tuple(rows), "il", TODAY, status)


def test_a_game_in_progress_says_where_it_is_played():
    state = game((PC, "2022-02-25"), (PS5, "2022-02-25"), (SWITCH, "2023-01-01"))

    assert release(state, [row(Platform.PC)], S.IN_PROGRESS) == "играю на ПК"
    assert release(state, [row(Platform.PC), row(Platform.PS5)], S.IN_PROGRESS) == "играю на ПК и PS5"
    three = [row(Platform.PC), row(Platform.PS5), row(Platform.SWITCH)]
    assert release(state, three, S.IN_PROGRESS) == "играю на ПК, PS5 и Switch"
    assert release(state, [row(Platform.PC, False)], S.IN_PROGRESS) == ""


def test_a_wanted_game_names_every_marked_platform_by_its_date():
    state = game((PC, "2022-02-25"), (PS5, "2022-02-25"), (SWITCH, "2026-08-28"))
    rows = [row(Platform.PC), row(Platform.PS5), row(Platform.SWITCH)]

    assert release(state, rows) == "Вышла на ПК и PS5 25 февраля 2022, на Switch — 28 августа 2026"
    assert release(state, [row(Platform.PC), row(Platform.PS5, False)]) == "Вышла на ПК 25 февраля 2022"
    assert release(state, [row(Platform.PC), row(Platform.PS5, False), row(Platform.SWITCH)]) == (
        "Вышла на ПК 25 февраля 2022, на Switch — 28 августа 2026"
    )


def test_the_marked_rows_win_and_without_marks_every_row_counts():
    state = game((PC, "2027-02-26"), (PS5, "2022-02-25"))

    assert release(state, [row(Platform.PC), row(Platform.PS5, False)]) == "Выйдет на ПК 26 февраля 2027"
    assert release(state, [row(Platform.PC, False), row(Platform.PS5, False)]) == (
        "Вышла на PS5 25 февраля 2022 · выйдет на ПК 26 февраля 2027"
    )


def test_a_wanted_game_not_out_says_its_days_ahead_exact_first():
    both = [row(Platform.PC), row(Platform.PS5)]
    assert release(game((PC, "2027-02-26"), (PS5, "2027-01-15")), both) == (
        "Выйдет на PS5 15 января 2027, на ПК — 26 февраля 2027"
    )
    assert release(game((PC, "2027-02-26"), (PS5, "2027")), both) == "Выйдет на ПК 26 февраля 2027, на PS5 — в 2027"
    assert release(game((PC, "2027"), (PS5, "2027-Q2")), both) == "Выйдет на ПК в 2027, на PS5 — во 2 квартале 2027"
    assert release(game((PC, "2027-03"), (PS5, "2027-03")), both) == "Выйдет на ПК и PS5 в марте 2027"


def test_a_marked_platform_without_a_date_is_named_last():
    state = game((PC, "2022-02-25"), (PS5, "2027-05-20"), (SWITCH, None))
    rows = [row(Platform.PC), row(Platform.PS5), row(Platform.SWITCH)]

    assert release(state, rows) == (
        "Вышла на ПК 25 февраля 2022 · выйдет на PS5 20 мая 2027 · на Switch дата не объявлена"
    )


def test_a_wanted_game_without_a_date_or_without_rows():
    assert release(game((PC, None)), [row(Platform.PC)]) == "Дата выхода не объявлена"
    assert release(game((PC, "2022-02-25")), []) == "Нет на ваших платформах"


@pytest.mark.parametrize("status", [S.COMPLETED, S.DROPPED])
def test_a_game_in_the_archive_has_no_release_part(status):
    assert release(game((PC, "2022-02-25")), [row(Platform.PC)], status) == ""


def test_the_owners_today_is_the_line_between_out_and_ahead():
    state = game((PC, TODAY.isoformat()))
    assert release(state, [row(Platform.PC)]) == "Вышла на ПК 5 декабря 2026"
    assert game_rows.release_note(state, (row(Platform.PC),), "il", TODAY - timedelta(days=1), S.WANT) == (
        "Выйдет на ПК 5 декабря 2026"
    )



# ---- whether a game is out (the buttons «Начал играть», «Прошёл») ----------------------------------------------------


def test_a_game_is_out_once_any_platform_has_its_day():
    assert game_rows.is_out(game((PC, "2027-02-26"), (PS5, "2022-02-25")), "il", TODAY)
    assert game_rows.is_out(game((PC, TODAY.isoformat())), "il", TODAY)
    assert not game_rows.is_out(game((PC, "2027-02-26"), (PS5, "2026")), "il", TODAY)  # its period is not over
    assert not game_rows.is_out(game((PC, None)), "il", TODAY)


@pytest.mark.parametrize("text", ["1997", "1999-12", "2026-Q3", "2026-11"])
def test_an_approximate_date_whose_period_is_over_is_out(text):
    state = game((PC, text))

    assert game_rows.is_out(state, "il", TODAY)
    assert game_rows.last_day(state, "il", TODAY) == ReleaseDate.parse(text).end


@pytest.mark.parametrize("text", ["2026", "2026-12", "2026-Q4", "2027"])
def test_an_approximate_date_whose_period_goes_on_is_not_out(text):
    assert not game_rows.is_out(game((PC, text)), "il", TODAY, 2026)
    assert release(game((PC, text)), [row(Platform.PC)]).startswith("Выйдет на ПК ")


def test_the_note_of_an_old_game_known_by_its_year_says_it_came_out():
    assert release(game((PC, "1997")), [row(Platform.PC)]) == "Вышла на ПК в 1997"


def test_a_game_without_any_date_is_out_by_an_earlier_year_as_an_old_film_is():
    assert game_rows.is_out(game((PC, None)), "il", TODAY, 2009)
    assert not game_rows.is_out(game((PC, None)), "il", TODAY, TODAY.year)
    assert not game_rows.is_out(game((PC, None)), "il", TODAY, None)
    assert not game_rows.is_out(game((PC, "2027")), "il", TODAY, 2009)  # a date ahead says more than the year
    cancelled = GameState(
        platforms=(PC,), releases=(Release(platform=PC, region=WORLD, type="cancelled", date=ReleaseDate.parse(None)),)
    )
    assert not game_rows.is_out(cancelled, "il", TODAY, 2009)


def test_an_early_access_counts_as_out():
    records = (
        Release(platform=PC, region=WORLD, type="full", date=ReleaseDate.parse("2027-06-01")),
        Release(platform=PC, region=WORLD, type="early", date=ReleaseDate.parse("2026-05-06")),
    )
    assert game_rows.is_out(GameState(platforms=(PC,), releases=records), "il", TODAY)
