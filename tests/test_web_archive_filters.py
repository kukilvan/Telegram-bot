"""The filters of the Архив on their own (`app/web/archive_filters.py`, pure): parsing the address, the genre through the
table, the counts and the hidden zeros, the chips and the badge, the strip of groupings (spec 9.2c · 7, sections 3 and 4.1)."""

from urllib.parse import urlencode

import pytest

from app.tracker.core import TitleSummary
from app.tracker.models import TitleKind, TitleStatus
from app.web.archive_filters import Filters, reset, strip, view
from app.web.archive_groups import Grouping
from app.web.filters import Addresses

ADDRESSES = Addresses(
    page=lambda f: "/archive?" + urlencode(f.params()), results=lambda f: "/archive/results?" + urlencode(f.params())
)
WATCHED, COMPLETED, DROPPED = TitleStatus.WATCHED, TitleStatus.COMPLETED, TitleStatus.DROPPED


def title(number, kind, status, *genres):
    return TitleSummary(number, kind, f"Тайтл {number}", None, status, genres=genres)


FOUND = [
    title(1, TitleKind.MOVIE, WATCHED, "Фантастика", "Драма"),
    title(2, TitleKind.MOVIE, DROPPED, "Драма"),
    title(3, TitleKind.SERIES, WATCHED, "Боевик", "Фантастика"),
    title(4, TitleKind.GAME, COMPLETED),
]


def counted(links):
    return {link.label: link.count for link in links}


def chosen(links):
    return [link.label for link in links if link.current]


# ---- the address -------------------------------------------------------------------------------------------------

def test_parse_reads_known_values_and_drops_the_rest():
    assert Filters.parse("genre", "game", " Драма ", "dropped", "  дюна ") == Filters(
        Grouping.GENRE, TitleKind.GAME, "Драма", DROPPED, "дюна"
    )
    assert Filters.parse("sideways", "book", "  ", "want") == Filters()  # «Хочу» is no status of the archive
    assert Filters.parse("date") == Filters.parse("") == Filters()


def test_params_hold_only_what_differs_from_the_default():
    assert Filters().params() == {}
    full = Filters(Grouping.YEAR, TitleKind.ANIME, "Драма", WATCHED, "jjk")
    assert full.params() == {"group": "year", "kind": "anime", "genre": "Драма", "status": "watched", "q": "jjk"}
    assert "q" not in full.params(with_query=False)


@pytest.mark.parametrize("asked, named", [
    ("фантастика", "Фантастика"), ("Экшен", "Боевик"), ("НФ и Фэнтези", "Фантастика"), ("Вестерн", None),
])
def test_the_genre_of_the_address_is_read_through_the_table(asked, named):
    assert Filters(genre=asked).settled(FOUND).genre == named


def test_a_genre_the_search_left_out_stays_chosen():
    """Without a search a genre nobody has is no filter; a search may only have hidden its titles."""
    filters = Filters(genre="экшен", query="тайтл 1").settled(FOUND[:1])

    assert filters.genre == "Боевик"
    shown = view(filters, FOUND[:1], ADDRESSES)
    assert shown.rows == [] and counted(shown.genres) == {"Все": 1, "Боевик": 0, "Драма": 1, "Фантастика": 1}


# ---- the counts --------------------------------------------------------------------------------------------------

def test_without_a_choice_every_row_counts_all_and_hides_its_zeros():
    shown = view(Filters(), FOUND, ADDRESSES)

    assert counted(shown.kinds) == {"Все": 4, "Фильмы": 2, "Сериалы": 1, "Игры": 1}  # no «Аниме»
    assert list(counted(shown.genres).items()) == [("Все", 4), ("Боевик", 1), ("Драма", 2), ("Фантастика", 2)]
    assert counted(shown.statuses) == {"Все": 4, "Посмотрел": 2, "Прошёл": 1, "Бросил": 1}
    assert chosen(shown.kinds) == chosen(shown.genres) == chosen(shown.statuses) == ["Все"]
    assert shown.rows == FOUND and shown.chips == [] and shown.badge == 0 and shown.icon_label == "Фильтры"


def test_a_link_counts_with_the_other_rows_as_they_are_chosen():
    shown = view(Filters(kind=TitleKind.MOVIE, status=DROPPED), FOUND, ADDRESSES)

    assert counted(shown.kinds) == {"Все": 1, "Фильмы": 1}
    assert counted(shown.genres) == {"Все": 1, "Драма": 1}
    assert counted(shown.statuses) == {"Все": 2, "Посмотрел": 1, "Бросил": 1}
    assert [t.id for t in shown.rows] == [2]


def test_a_chosen_link_with_nothing_behind_it_stays():
    shown = view(Filters(kind=TitleKind.ANIME), FOUND, ADDRESSES)

    assert counted(shown.kinds)["Аниме"] == 0 and counted(shown.statuses) == {"Все": 0}


# ---- the links, the chips ----------------------------------------------------------------------------------------

def test_a_chosen_link_and_its_chip_lead_back_to_all_and_keep_the_rest():
    shown = view(Filters(Grouping.KIND, TitleKind.MOVIE, "Драма", WATCHED, "т"), FOUND, ADDRESSES)
    no_genre = urlencode({"group": "kind", "kind": "movie", "status": "watched", "q": "т"})

    drama = next(link for link in shown.genres if link.label == "Драма")
    assert drama.current and (drama.address, drama.fetch) == (f"/archive?{no_genre}", f"/archive/results?{no_genre}")
    assert [chip.label for chip in shown.chips] == ["Фильмы", "Драма", "Посмотрел"]  # the grouping has none
    assert (shown.chips[1].address, shown.chips[1].fetch) == (drama.address, drama.fetch)
    assert shown.badge == 3 and shown.icon_label == "Фильтры, выбрано 3"


def test_the_grouping_is_no_filter():
    shown = view(Filters(Grouping.SCORE), FOUND, ADDRESSES)

    assert shown.badge == 0 and shown.rows == FOUND and "group=score" in shown.kinds[1].address


def test_the_panel_has_three_rows():
    assert [row.label for row in view(Filters(), FOUND, ADDRESSES).panel] == ["Тип", "Жанр", "Статус"]


def test_reset_keeps_the_search_and_the_grouping():
    assert reset(Filters(Grouping.YEAR, TitleKind.MOVIE, "Драма", WATCHED, "т")) == Filters(Grouping.YEAR, query="т")


# ---- the strip ---------------------------------------------------------------------------------------------------

WORDS = ["По дате", "По оценке", "По жанру", "По типу", "По статусу", "По году", "По алфавиту"]


def test_the_strip_has_the_seven_groupings_with_the_filters_and_the_search_kept():
    chips = strip(Filters(kind=TitleKind.MOVIE, query="т"), ADDRESSES)

    assert [chip.link.label for chip in chips] == WORDS
    assert [chip.value for chip in chips] == ["date", "score", "genre", "kind", "status", "year", "name"]
    assert chosen([chip.link for chip in chips]) == ["По дате"]
    kept = urlencode({"kind": "movie", "q": "т"})
    assert chips[0].link.address == f"/archive?{kept}" and chips[5].link.fetch == f"/archive/results?group=year&{kept}"


@pytest.mark.parametrize("grouping, first", [
    (Grouping.DATE, "По дате"), (Grouping.GENRE, "По дате"), (Grouping.KIND, "По типу"), (Grouping.NAME, "По алфавиту"),
])
def test_a_chosen_grouping_beyond_the_third_stands_first(grouping, first):
    labels = [chip.link.label for chip in strip(Filters(grouping), ADDRESSES)]

    assert labels[0] == first and labels[1:] == [word for word in WORDS if word != first]
