"""A moment in words (spec 2.1 of stage 7.1): today, yesterday, this year, another year; around midnight; the owner's
clock decides which day «now» is, the time of the copy is read as written. The words of the date lines of the Лента
(spec 3.1 and 3.2 of 9.2c · 2). The short words of the date pill of the Список (spec 4.5 of 9.2c · 4) and «выйдет …» of a
suggestion of the Поиск (spec 3.3 of 9.2c · 5)."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.tracker.delivery import DeliveryRules
from app.tracker.moment_words import (
    format_near_day, format_short_day, format_short_month, format_short_quarter, format_weekday_day, moment_in_words,
    past_day_words, release_ahead, weekday_name,
)
from app.tracker.release_dates import NOT_ANNOUNCED, ReleaseDate

NOW = datetime(2026, 11, 7, 16, 20)


def test_today_and_yesterday_are_named():
    assert moment_in_words(datetime(2026, 11, 7, 7, 58), NOW) == "сегодня в 07:58"
    assert moment_in_words(datetime(2026, 11, 6, 18, 32), NOW) == "вчера в 18:32"


def test_another_day_of_this_year_has_its_date_without_the_year():
    assert moment_in_words(datetime(2026, 11, 4, 7, 58), NOW) == "4 ноября в 07:58"
    assert moment_in_words(datetime(2026, 1, 31, 23, 5), NOW) == "31 января в 23:05"


def test_another_year_has_the_year():
    assert moment_in_words(datetime(2025, 11, 4, 7, 58), NOW) == "4 ноября 2025 в 07:58"
    assert moment_in_words(datetime(2025, 12, 31, 12, 0), datetime(2026, 1, 1, 0, 5)) == "вчера в 12:00"
    assert moment_in_words(datetime(2025, 12, 30, 12, 0), datetime(2026, 1, 1, 0, 5)) == "30 декабря 2025 в 12:00"


def test_around_midnight_the_day_decides_not_the_hours_between():
    just_after = datetime(2026, 11, 7, 0, 1)
    assert moment_in_words(datetime(2026, 11, 6, 23, 59), just_after) == "вчера в 23:59"
    assert moment_in_words(datetime(2026, 11, 7, 0, 0), datetime(2026, 11, 7, 23, 59)) == "сегодня в 00:00"


def test_the_day_is_counted_on_the_owners_clock_not_on_utc():
    moment_utc = datetime(2026, 11, 7, 22, 30, tzinfo=timezone.utc)  # 8 November, 01:30 in Moscow
    for zone, expected in (("Europe/Moscow", "вчера в 07:58"), ("UTC", "сегодня в 07:58")):
        rules = DeliveryRules(tz=ZoneInfo(zone))
        owner_now = rules.local(moment_utc.replace(tzinfo=None))
        assert moment_in_words(datetime(2026, 11, 7, 7, 58), owner_now) == expected


def test_the_words_of_a_date_line_of_the_feed():
    assert format_weekday_day(date(2026, 12, 5)) == "сб, 5 декабря"
    assert format_weekday_day(date(2027, 1, 1)) == "пт, 1 января"
    assert [weekday_name(date(2026, 12, 7 + n)) for n in range(7)] == [
        "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье",
    ]


def test_the_day_in_a_pill_of_later_has_no_year_and_may_reads_as_the_others():
    assert format_short_day(date(2027, 1, 9)) == "9 янв"
    assert format_short_day(date(2027, 5, 20)) == "20 мая"
    assert format_short_day(date(2026, 12, 20)) == "20 дек"


def test_the_exact_day_of_a_pill_of_the_list_against_today():
    today = date(2026, 12, 31)
    assert format_near_day(today, today) == "сегодня"
    assert format_near_day(date(2027, 1, 1), today) == "завтра"
    assert format_near_day(date(2027, 1, 2), today) == "2 янв 2027"
    assert format_near_day(date(2026, 12, 5), date(2026, 12, 1)) == "5 дек"
    assert format_near_day(date(2026, 5, 18), date(2026, 1, 1)) == "18 мая"


def test_a_month_and_a_quarter_of_a_pill_of_the_list():
    assert format_short_month(1, 2027) == "янв 2027"
    assert format_short_month(5, 2027) == "май 2027"  # a month alone, not «мая»
    assert format_short_quarter(1, 2027) == "1 кв. 2027"


# --- «выйдет …» of a suggestion of the Поиск (spec 9.2c · 5, 3.3) ---------------------------------------------------

TODAY = date(2026, 12, 11)


def test_an_exact_day_after_today_is_its_short_day_this_year_and_its_short_date_another_year():
    assert release_ahead(ReleaseDate(2026, 12, 18), TODAY) == "выйдет 18 дек"
    assert release_ahead(ReleaseDate(2026, 12, 12), TODAY) == "выйдет 12 дек"
    assert release_ahead(ReleaseDate(2027, 3, 12), TODAY) == "выйдет 12 мар 2027"


def test_a_month_a_quarter_and_a_year_after_this_one():
    assert release_ahead(ReleaseDate(2027, 1), TODAY) == "выйдет в янв 2027"
    assert release_ahead(ReleaseDate(2027, quarter=1), TODAY) == "выйдет в 1 кв. 2027"
    assert release_ahead(ReleaseDate(2028), TODAY) == "выйдет в 2028"


def test_today_before_this_month_this_quarter_this_year_and_no_date_say_nothing():
    for released in (
        ReleaseDate(2026, 12, 11), ReleaseDate(2026, 12, 10), ReleaseDate(2021, 9, 16), ReleaseDate(2026, 12),
        ReleaseDate(2026, 11), ReleaseDate(2026, quarter=4), ReleaseDate(2026, quarter=1), ReleaseDate(2026),
        ReleaseDate(2025), NOT_ANNOUNCED,
    ):
        assert release_ahead(released, TODAY) == "", released


def test_the_turn_of_the_year():
    new_years_eve, new_year = date(2026, 12, 31), date(2027, 1, 1)
    assert release_ahead(ReleaseDate(2027, 1, 1), new_years_eve) == "выйдет 1 янв 2027"
    assert release_ahead(ReleaseDate(2027, 1), new_years_eve) == "выйдет в янв 2027"
    assert release_ahead(ReleaseDate(2027, quarter=1), new_years_eve) == "выйдет в 1 кв. 2027"
    assert release_ahead(ReleaseDate(2027), new_years_eve) == "выйдет в 2027"
    assert release_ahead(ReleaseDate(2027, 1, 1), new_year) == ""
    assert release_ahead(ReleaseDate(2027, 1, 2), new_year) == "выйдет 2 янв"
    assert release_ahead(ReleaseDate(2027, 1), new_year) == ""
    assert release_ahead(ReleaseDate(2027, quarter=1), new_year) == ""
    assert release_ahead(ReleaseDate(2027, quarter=2), new_year) == "выйдет в 2 кв. 2027"
    assert release_ahead(ReleaseDate(2027), new_year) == ""


@pytest.mark.parametrize(("day", "words"), [
    (date(2026, 12, 11), ("Сегодня", "пт, 11 декабря")), (date(2026, 12, 10), ("Вчера", "чт, 10 декабря")),
    (date(2026, 12, 9), ("Среда", "9 декабря")), (date(2026, 12, 5), ("Суббота", "5 декабря")),
    (date(2026, 12, 4), ("4 декабря", "пт")), (date(2026, 11, 3), ("3 ноября", "вт")),
    (date(2025, 11, 3), ("3 ноября 2025", "пн")),
])
def test_the_date_line_of_a_day_that_came(day, words):
    assert past_day_words(day, date(2026, 12, 11)) == words
