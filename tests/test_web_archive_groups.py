"""The groupings of the Архив on their own (`app/web/archive_groups.py`, pure): the groups of each of the seven, their
keys, names and order, the titles in several genres, and which groups are unfolded (spec 9.2c · 7, 4.2 and 4.3)."""

from datetime import date

import pytest

from app.tracker.core import ListOrder, TitleSummary
from app.tracker.models import TitleKind, TitleStatus
from app.web.archive_groups import Grouping, groups, open_values, order_of, unfolded

WATCHED, COMPLETED, DROPPED = TitleStatus.WATCHED, TitleStatus.COMPLETED, TitleStatus.DROPPED


def title(name, *, kind=TitleKind.MOVIE, status=WATCHED, year=None, score=None, genres=(), since=date(2026, 12, 5)):
    return TitleSummary(0, kind, name, year, status, score=score, genres=tuple(genres), since=since)


def laid(titles, grouping, genre=None):
    """(key, heading, names) of each group, top to bottom."""
    return [(g.key, g.name, [t.name for t in g.titles]) for g in groups(titles, grouping, genre)]


def test_each_grouping_asks_the_core_for_its_order():
    assert order_of(Grouping.DATE) == ListOrder.ARCHIVED and order_of(Grouping.NAME) == ListOrder.NAME
    others = set(Grouping) - {Grouping.DATE, Grouping.NAME}
    assert {order_of(grouping) for grouping in others} == {ListOrder.SCORE}


@pytest.mark.parametrize("grouping", list(Grouping))
def test_no_titles_are_no_groups(grouping):
    assert groups([], grouping) == []


def test_by_date_a_group_is_a_month_of_a_year():
    titles = [title("А", since=date(2027, 1, 1)), title("Б", since=date(2026, 12, 31)), title("В", since=date(2026, 12, 1)),
              title("Г", since=date(2025, 12, 31))]

    assert laid(titles, Grouping.DATE) == [
        ("2027-01", "Январь 2027", ["А"]), ("2026-12", "Декабрь 2026", ["Б", "В"]), ("2025-12", "Декабрь 2025", ["Г"]),
    ]


def test_by_score_a_group_is_the_point_the_label_shows_and_no_score_is_last():
    titles = [title("10", score=30), title("10−", score=29), title("9+", score=28), title("9", score=27),
              title("9−", score=26), title("8+", score=25), title("4", score=12), title("нет")]

    assert laid(titles, Grouping.SCORE) == [
        ("10", "Оценка 10", ["10", "10−"]), ("9", "Оценка 9", ["9+", "9", "9−"]), ("8", "Оценка 8", ["8+"]),
        ("4", "Оценка 4", ["4"]), ("none", "Без оценки", ["нет"]),
    ]


def test_by_genre_a_title_stands_in_every_one_of_its_genres():
    titles = [title("Дюна", genres=["Фантастика", "Боевик"]), title("Пустой"), title("Пацаны", genres=["Боевик"])]

    assert laid(titles, Grouping.GENRE) == [
        ("боевик", "Боевик", ["Дюна", "Пацаны"]), ("фантастика", "Фантастика", ["Дюна"]), ("none", "Без жанра", ["Пустой"]),
    ]
    assert laid(titles, Grouping.GENRE, "Боевик") == [("боевик", "Боевик", ["Дюна", "Пацаны"])]  # the one of the filter


def test_by_genre_the_writings_of_one_genre_are_one_group():
    titles = [title("А", genres=["Чёрная комедия"]), title("Б", genres=["Черная комедия"])]

    assert laid(titles, Grouping.GENRE) == [("черная комедия", "Черная комедия", ["А", "Б"])]


def test_by_kind_and_by_status_the_order_is_fixed_and_not_that_of_the_titles():
    titles = [title("Игра", kind=TitleKind.GAME, status=DROPPED), title("Аниме", kind=TitleKind.ANIME),
              title("Ведьмак", kind=TitleKind.GAME, status=COMPLETED), title("Фильм")]

    assert laid(titles, Grouping.KIND) == [
        ("movie", "Фильмы", ["Фильм"]), ("anime", "Аниме", ["Аниме"]), ("game", "Игры", ["Игра", "Ведьмак"]),
    ]
    assert laid(titles, Grouping.STATUS) == [
        ("watched", "Посмотрел", ["Аниме", "Фильм"]), ("completed", "Прошёл", ["Ведьмак"]), ("dropped", "Бросил", ["Игра"]),
    ]


def test_by_year_the_years_before_2020_are_decades_and_no_year_is_last():
    titles = [title("нет"), title("1979", year=1979), title("2019", year=2019), title("2010", year=2010),
              title("2020", year=2020), title("2026", year=2026)]

    assert laid(titles, Grouping.YEAR) == [
        ("2026", "2026", ["2026"]), ("2020", "2020", ["2020"]), ("2010s", "2010-е", ["2019", "2010"]),
        ("1970s", "1970-е", ["1979"]), ("none", "Год неизвестен", ["нет"]),
    ]


def test_by_alphabet_digits_latin_cyrillic_then_names_without_a_letter():
    titles = [title(name) for name in ("300", "dota", "Starfield", "Ёлки", "Ель", "ель", "…И правосудие", "?!", "Ярость")]

    assert laid(titles, Grouping.NAME) == [
        ("0-9", "0–9", ["300"]), ("D", "D", ["dota"]), ("S", "S", ["Starfield"]), ("Е", "Е", ["Ёлки", "Ель", "ель"]),
        ("И", "И", ["…И правосудие"]), ("Я", "Я", ["Ярость"]), ("none", "#", ["?!"]),
    ]


# ---- the fold ----------------------------------------------------------------------------------------------------

KINDS = groups([title("Ф"), title("С", kind=TitleKind.SERIES), title("И", kind=TitleKind.GAME)], Grouping.KIND)


@pytest.mark.parametrize("asked, searching, keys", [
    ([], False, {"movie"}),  # the rule: the first
    ([], True, {"movie", "series", "game"}),  # a search: every one
    (["game", "series"], False, {"game", "series"}),
    (["game", "anime", "x"], False, {"game"}),  # what is no group now is dropped
    (["anime", "x"], False, {"movie"}),  # nothing left: the rule again
    (["-"], False, set()), (["-"], True, set()),
    (["-", "game"], False, {"game"}),
])
def test_which_groups_are_unfolded(asked, searching, keys):
    assert unfolded(KINDS, asked, searching=searching) == keys


def test_nothing_is_unfolded_where_there_is_no_group():
    assert unfolded([], ["movie"]) == unfolded([]) == frozenset()


@pytest.mark.parametrize("ticked, searching, values", [
    (["movie"], False, []),  # as the rule has it
    (["game", "movie"], False, ["movie", "game"]),  # in the order of the page
    (["series", "anime"], False, ["series"]),
    ([], False, ["-"]), ([], True, ["-"]),
    (["movie", "series", "game"], True, []),
    (["movie"], True, ["movie"]),
])
def test_what_the_address_says_of_the_unfolded_groups(ticked, searching, values):
    assert open_values(KINDS, ticked, searching=searching) == values
    if values:
        assert unfolded(KINDS, values, searching=searching) == set(ticked) & {"movie", "series", "game"}
