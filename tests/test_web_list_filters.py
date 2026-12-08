"""The filters of the Список on their own (`app/web/list_filters.py`, pure): parsing the address, the addresses of the
links and the chips, the counts and the hidden zeros, the badge, the rows kept and «Сбросить фильтры»."""

from urllib.parse import urlencode

import pytest

from app.tracker.core import ListOrder, TitleSummary
from app.tracker.models import TitleKind, TitleStatus
from app.web.list_filters import ALL_STATUSES, Addresses, Filters, reset, view

ADDRESSES = Addresses(
    page=lambda f: "/list?" + urlencode(f.params()), results=lambda f: "/list/results?" + urlencode(f.params())
)


def title(number, kind, status, name=""):
    return TitleSummary(number, kind, name or f"Тайтл {number}", None, status)


FOUND = [
    title(1, TitleKind.MOVIE, TitleStatus.WANT),
    title(2, TitleKind.MOVIE, TitleStatus.WATCHED),
    title(3, TitleKind.SERIES, TitleStatus.IN_PROGRESS),
    title(4, TitleKind.GAME, TitleStatus.WANT),
    title(5, TitleKind.GAME, TitleStatus.COMPLETED),
    title(6, TitleKind.ANIME, TitleStatus.DROPPED),
]


def counted(links):
    return {link.label: link.count for link in links}


# ---- parsing -----------------------------------------------------------------------------------------------------

def test_parse_reads_known_values_and_drops_the_rest():
    assert Filters.parse("game", "want", "name", "  ведьм  ") == Filters(TitleKind.GAME, "want", ListOrder.NAME, "ведьм")
    assert Filters.parse("book", "foo", "sideways") == Filters()
    assert Filters.parse(status=ALL_STATUSES).status == ALL_STATUSES
    # the orders of the archive and «По выходу» (ticket 10) are no orders of the list yet
    assert Filters.parse(order="score").order == ListOrder.ADDED and Filters.parse(order="release").order == ListOrder.ADDED


def test_params_hold_only_what_differs_from_the_default():
    assert Filters().params() == {}
    assert Filters(TitleKind.ANIME, "all", ListOrder.NAME, "jjk").params() == {
        "kind": "anime", "status": "all", "order": "name", "q": "jjk",
    }
    assert Filters(query="jjk").params(with_query=False) == {}


@pytest.mark.parametrize(
    "filters, kept",
    [
        (Filters(), [1, 3, 4]),
        (Filters(status=ALL_STATUSES), [1, 2, 3, 4, 5, 6]),
        (Filters(TitleKind.GAME), [4]),
        (Filters(TitleKind.GAME, ALL_STATUSES), [4, 5]),
        (Filters(status="want"), [1, 4]),
        (Filters(TitleKind.SERIES, "want"), []),
    ],
)
def test_the_rows_kept_follow_the_kind_and_the_status(filters, kept):
    assert [t.id for t in view(filters, FOUND, ADDRESSES).rows] == kept


# ---- counts and hidden zeros -------------------------------------------------------------------------------------

def test_the_counts_with_nothing_chosen():
    shown = view(Filters(), FOUND, ADDRESSES)

    assert counted(shown.kinds) == {"Все": 3, "Фильмы": 1, "Сериалы": 1, "Игры": 1}  # the anime is dropped: hidden
    assert counted(shown.statuses) == {
        "Все": 3, "Хочу": 2, "Смотрю, играю": 1, "Посмотрел": 1, "Прошёл": 1, "Бросил": 1, "Весь список": 6,
    }
    assert counted(shown.orders) == {"Сначала новые": None, "По названию": None}


def test_each_row_counts_with_the_other_row_as_chosen():
    shown = view(Filters(TitleKind.GAME, ALL_STATUSES), FOUND, ADDRESSES)

    assert counted(shown.kinds) == {"Все": 6, "Фильмы": 2, "Сериалы": 1, "Аниме": 1, "Игры": 2}
    assert counted(shown.statuses) == {"Все": 1, "Хочу": 1, "Прошёл": 1, "Весь список": 2}


def test_the_chosen_and_the_all_stay_with_0():
    shown = view(Filters(TitleKind.SERIES, "want"), FOUND, ADDRESSES)

    assert counted(shown.kinds) == {"Все": 2, "Фильмы": 1, "Сериалы": 0, "Игры": 1}
    assert counted(shown.statuses) == {"Все": 1, "Хочу": 0, "Смотрю, играю": 1, "Весь список": 1}


def test_nothing_found_leaves_the_alls():
    shown = view(Filters(query="нет"), [], ADDRESSES)

    assert counted(shown.kinds) == {"Все": 0} and counted(shown.statuses) == {"Все": 0} and shown.rows == []


# ---- addresses, chips and the badge ------------------------------------------------------------------------------

def test_a_link_has_the_page_and_the_results_of_one_change_and_the_chosen_one_resets():
    shown = view(Filters(TitleKind.GAME, query="в"), FOUND, ADDRESSES)
    by_label = {link.label: link for link in shown.kinds}

    assert by_label["Фильмы"].address == "/list?kind=movie&q=%D0%B2"
    assert by_label["Фильмы"].fetch == "/list/results?kind=movie&q=%D0%B2"
    assert by_label["Игры"].current and by_label["Игры"].address == "/list?q=%D0%B2"


def test_no_chip_and_no_badge_when_nothing_is_chosen():
    shown = view(Filters(query="дюна"), FOUND, ADDRESSES)

    assert shown.chips == [] and shown.badge == 0 and shown.icon_label == "Фильтры"


def test_the_chips_in_order_each_resetting_its_row():
    shown = view(Filters(TitleKind.MOVIE, ALL_STATUSES, ListOrder.NAME, "д"), FOUND, ADDRESSES)

    assert [(c.label, c.address, c.fetch) for c in shown.chips] == [
        ("Фильмы", "/list?status=all&order=name&q=%D0%B4", "/list/results?status=all&order=name&q=%D0%B4"),
        ("Весь список", "/list?kind=movie&order=name&q=%D0%B4", "/list/results?kind=movie&order=name&q=%D0%B4"),
        ("По названию", "/list?kind=movie&status=all&q=%D0%B4", "/list/results?kind=movie&status=all&q=%D0%B4"),
    ]
    assert shown.badge == 3 and shown.icon_label == "Фильтры, выбрано 3"


def test_the_label_of_a_status_chip_is_the_word_of_the_link():
    assert [c.label for c in view(Filters(status="in_progress"), FOUND, ADDRESSES).chips] == ["Смотрю, играю"]


# ---- the reset ---------------------------------------------------------------------------------------------------

def test_the_reset_puts_every_row_at_all_and_keeps_the_search_and_the_order():
    assert reset(Filters(TitleKind.SERIES, "want", ListOrder.NAME, "т"), FOUND) == Filters(order=ListOrder.NAME, query="т")


def test_the_reset_of_a_search_that_found_only_archive_titles_is_the_whole_list():
    archived = [title(2, TitleKind.MOVIE, TitleStatus.WATCHED)]

    assert reset(Filters(TitleKind.SERIES), archived) == Filters(status=ALL_STATUSES)
