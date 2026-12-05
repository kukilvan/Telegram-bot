"""The groups of «Позже» (9.2c.05, `feed_rows.later_groups`, spec 3.3 of 9.2c · 2): a month, a quarter or a year, their
order, the order of the rows in a group and the words of the date lines."""

from datetime import date

from app.tracker import feed_rows
from app.tracker.feed_rows import FeedTitle, Piece
from app.tracker.models import TitleKind
from app.tracker.release_dates import ReleaseDate

TODAY = date(2026, 12, 5)


def piece(name, rough_or_day, number=None):
    """A piece of a title: an approximate date as its stored text («2027-Q1»), or an exact day."""
    title = FeedTitle(number or sum(map(ord, name)), TitleKind.GAME, name)
    if isinstance(rough_or_day, date):
        return Piece(title, rough_or_day, None, (0,), "Выход")
    rough = ReleaseDate.parse(rough_or_day)
    return Piece(title, rough.end, None, (0,), "Выход", rough)


def groups(*pieces):
    """«Позже» of the pieces as (label, year, the names of the rows)."""
    _, later = feed_rows.upcoming(pieces, TODAY)
    return [(g.label, g.year, [r.title.name for r in g.rows]) for g in later]


def test_a_month_a_quarter_and_a_year_have_their_words_and_the_current_year_is_written():
    assert groups(piece("Месяц", "2026-12"), piece("Квартал", "2027-Q1"), piece("Год", "2027")) == [
        ("Декабрь", "2026", ["Месяц"]), ("1 квартал", "2027", ["Квартал"]), ("2027 год", "", ["Год"]),
    ]


def test_an_exact_day_and_a_month_share_the_group_of_the_month():
    assert groups(piece("Месяц", "2027-01"), piece("День", date(2027, 1, 9))) == [("Январь", "2027", ["День", "Месяц"])]


def test_the_groups_go_by_the_last_day_a_month_before_a_quarter_before_a_year():
    assert groups(
        piece("Год", "2027"), piece("Квартал 4", "2027-Q4"), piece("Декабрь", date(2027, 12, 3)),
        piece("Квартал 1", "2027-Q1"), piece("Март", "2027-03"), piece("Апрель", date(2027, 4, 2)),
        piece("Позапрошлый", date(2028, 1, 1)),
    ) == [
        ("Март", "2027", ["Март"]), ("1 квартал", "2027", ["Квартал 1"]), ("Апрель", "2027", ["Апрель"]),
        ("Декабрь", "2027", ["Декабрь"]), ("4 квартал", "2027", ["Квартал 4"]), ("2027 год", "", ["Год"]),
        ("Январь", "2028", ["Позапрошлый"]),
    ]


def test_in_a_group_by_day_then_the_exact_before_the_approximate_then_by_name_and_number():
    assert groups(
        piece("Арбуз без дня", "2027-01"), piece("Яблоко", date(2027, 1, 31)), piece("Банан", date(2027, 1, 31)),
        piece("Вишня", date(2027, 1, 9)), piece("Близнец", date(2027, 1, 20), 8), piece("Близнец", date(2027, 1, 20), 3),
    ) == [("Январь", "2027", ["Вишня", "Близнец", "Близнец", "Банан", "Яблоко", "Арбуз без дня"])]
    _, [january] = feed_rows.upcoming([piece("Б", date(2027, 1, 20), 8), piece("Б", date(2027, 1, 20), 3)], TODAY)
    assert [r.title.id for r in january.rows] == [3, 8]


def test_an_exact_day_of_the_current_month_and_a_month_begun_already_are_groups_of_it():
    assert groups(piece("Двадцатое", date(2026, 12, 20)), piece("Когда-то в декабре", "2026-12")) == [
        ("Декабрь", "2026", ["Двадцатое", "Когда-то в декабре"]),
    ]


def test_nothing_later_is_no_group():
    assert groups(piece("Скоро", date(2026, 12, 6))) == []
