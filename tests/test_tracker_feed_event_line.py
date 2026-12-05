"""The event line of «Недавно» (spec 4.3 of 9.2c · 2, `feed_rows.event_line`): every row of the table of the spec word for
word, each message builder of today through its own function, the name the event was found under, a renamed title, a
name that is the start of a longer one, a text without an icon; and the row itself: `RecentRow` carries `event`, not the
lines of the message. Pure, no database."""

import dataclasses
from datetime import date, datetime

import pytest

from app.tracker import anime_events, delivery, feed_rows, follow_ups, game_events, movie_events, price_events
from app.tracker import russian_events, sequel_events, series_messages
from app.tracker.feed_rows import FeedEvent, FeedTitle, RecentRow, event_line
from app.tracker.models import TitleKind, TitleStatus
from app.tracker.platforms import Platform
from app.tracker.prices import SLOT, Bundle, Price
from app.tracker.release_dates import ReleaseDate
from app.tracker.russian import Support
from app.tracker.seasons import Episode, Part, Season

NOW = datetime(2026, 12, 5, 12, 0)


@pytest.mark.parametrize("text, names, line", [
    ("📺 Укрытие — вышла серия 5 из 10\nСезон 2", ["Укрытие"], "Вышла серия 5 из 10"),
    ("📺 Укрытие — вышли серии 5–6\nСезон 2", ["Укрытие"], "Вышли серии 5–6"),
    ("🎌 Фрирен — началась часть 2 сезона 2\nВышла серия 13", ["Фрирен"], "Началась часть 2 сезона 2"),
    ("🎬 Ловушка — вышел цифровой релиз", ["Ловушка"], "Вышел цифровой релиз"),
    ("🎮 Resident Evil Requiem: скидка −30 % в Steam — ₪279 → ₪195,30, до 3 ноября", ["Resident Evil Requiem"],
     "Скидка −30 % в Steam — ₪279 → ₪195,30, до 3 ноября"),
    ("🎮 Hades II продаётся в бандле «Hades + Hades II» (2 игры) — ₪250, цена набора целиком", ["Hades II"],
     "Продаётся в бандле «Hades + Hades II» (2 игры) — ₪250, цена набора целиком"),
    ("🎮 Hollow Knight: Silksong вышла на ПК, PS5", ["Hollow Knight: Silksong"], "Вышла на ПК, PS5"),
    ("🎮 В «Stray» появился русский текст (ПК)", ["Stray"], "Появился русский текст (ПК)"),
    ("🎮 Для «Lorelei and the Laser Eyes» вышла народная русская озвучка", ["Lorelei and the Laser Eyes"],
     "Вышла народная русская озвучка"),
    ("🎮 Анонсировано дополнение: Sea of Sorrow\nДополнение к игре «Elden Ring»", ["Elden Ring"],
     "Анонсировано дополнение: Sea of Sorrow"),
    ("🎬 Анонсировано продолжение: Пила XII\nПродолжение фильма «Пила»", ["Пила"], "Анонсировано продолжение: Пила XII"),
    ("🎌 Магическая битва — анонсирован фильм франшизы\n«Магическая битва 0»", ["Магическая битва"],
     "Анонсирован фильм франшизы"),
])
def test_every_row_of_the_table_of_the_spec(text, names, line):
    assert event_line(text, names) == line


def test_the_name_the_event_was_found_under_is_tried_first():
    text = price_events.steam_page_text("Ведьмак 4")

    assert event_line(text, ["Ведьмак 4", "The Witcher IV"]) == "Появилась страница в Steam"
    assert event_line(text, ["The Witcher IV"]) == "Ведьмак 4: появилась страница в Steam"  # no name fits


def test_an_anime_message_names_the_original_in_brackets_and_it_goes_with_the_name():
    text = "🎌 Монолог фармацевта (Kusuriya no Hitorigoto) — вышла серия 10\nСезон 2"

    assert event_line(text, ["Монолог фармацевта"]) == "Вышла серия 10"
    assert event_line("🎌 Фрирен (Sousou no Frieren) — объявлена дата части 2 сезона 3", ["Фрирен"]) == (
        "Объявлена дата части 2 сезона 3"
    )


def test_a_title_renamed_after_its_event_keeps_the_old_text_without_the_icon():
    assert event_line("📺 Укрытие — вышла серия 5 из 10", ["Бункер"]) == "Укрытие — вышла серия 5 из 10"


def test_a_name_that_is_the_start_of_a_longer_one_leaves_the_text_whole():
    assert event_line("🎮 Fable II вышла на ПК", ["Fable"]) == "Fable II вышла на ПК"
    assert event_line("🎮 Fable II вышла на ПК", ["Fable", "Fable II"]) == "Вышла на ПК"


def test_a_text_without_an_icon_and_an_empty_name():
    assert event_line("Укрытие — вышла серия 5", ["", "Укрытие"]) == "Вышла серия 5"
    assert event_line("сегодня днём", ["Укрытие"]) == "сегодня днём"


SEASON = Season(2, "Сезон 2", 10)
PART = Part(season=2, number=2, episodes=(Episode(13, NOW),), expected=12, split=True)
ANIME = anime_events.flavor(None)
FOUND_ON = ReleaseDate.of_day(date(2027, 3, 12))


@pytest.mark.parametrize("text, line", [
    (series_messages.message_episode("Укрытие", SEASON, 5, "следующая: пт, 12 дек"), "Вышла серия 5 из 10"),
    (series_messages.message_started("Укрытие", SEASON, 1, None), "Начался сезон 2"),
    (series_messages.message_ended("Укрытие", SEASON, 10), "Сезон 2 закончился"),
    (series_messages.message_episode("Фрирен", SEASON, 5, None, ANIME), "Вышла серия 5 из 10"),
    (series_messages.message_part_started("Фрирен", PART, 13, None, ANIME), "Началась часть 2 сезона 2"),
    (movie_events.message_released("Ловушка"), "Вышел в кино"),
    (movie_events.message_digital("Ловушка"), "Вышел цифровой релиз"),
    (sequel_events.message_sequel("Пила", "Пила XII", None), "Анонсировано продолжение: Пила XII"),
    (anime_events.message_movie_announced("Магическая битва", "Магическая битва 0", FOUND_ON), "Анонсирован фильм франшизы"),
    (anime_events.message_movie_released("Магическая битва", "Магическая битва 0"), "Вышел фильм франшизы"),
    (game_events.message(game_events.RELEASED, "Hollow Knight: Silksong", [(Platform.PC, "")], {}), "Вышла на ПК"),
    (game_events.message(game_events.EARLY_ACCESS, "Hades II", [(Platform.PC, "")], {}), "Вышла в раннем доступе на ПК"),
    (game_events.message(game_events.DATE_ANNOUNCED, "Hades II", [(Platform.PS5, "")], {"date": "2027-03-12"}),
     "На PS5 объявлена дата — 12 марта 2027"),
    (game_events.message(game_events.DATE_MOVED, "Hades II", [(Platform.PS5, "")], {"old": "2027-03-12", "new": "2027"}),
     "На PS5 дата перенесена — 12 марта 2027 → 2027"),
    (game_events.folded_text(game_events.RELEASED, [{"name": "Hollow Knight: Silksong", "platform": "pc"},
                                                     {"name": "Hollow Knight: Silksong", "platform": "ps5"}]),
     "Вышла на ПК и PS5"),
    (price_events.bundle_text("Hades II", Bundle("bundle:1", "Hades + Hades II", 2, 25000), f"₪{SLOT}"),
     "Продаётся в бандле «Hades + Hades II» (2 игры) — ₪250, цена набора целиком"),
    (price_events.steam_page_text("Hades II"), "Появилась страница в Steam"),
    (russian_events.official_text("Stray", Support(text=True, voice=False), True), "Появился русский текст (ПК)"),
    (russian_events.fan_text("Lorelei and the Laser Eyes", Support(text=False, voice=True), False),
     "Вышла народная русская озвучка"),
    (follow_ups.expansion_text("Sea of Sorrow", "Elden Ring", follow_ups.FollowUpDate()),
     "Анонсировано дополнение: Sea of Sorrow"),
    (follow_ups.sequel_text("Elden Ring Nightreign", "Elden Ring", follow_ups.FollowUpDate()),
     "Анонсирована новая игра серии: Elden Ring Nightreign"),
])
def test_each_message_builder_of_today_gives_a_clean_line(text, line):
    names = [name for name in ("Укрытие", "Фрирен", "Ловушка", "Пила", "Магическая битва", "Hollow Knight: Silksong",
                               "Hades II", "Resident Evil Requiem", "Stray", "Lorelei and the Laser Eyes", "Elden Ring")
             if name in text]
    assert event_line(text, names[:1]) == line


def test_a_discount_keeps_its_words_after_the_name_and_drops_the_lowest_line():
    text = price_events.discount_text("Resident Evil Requiem", Price(19530, 27900, 30), f"₪{SLOT}", date(2026, 11, 3), True)
    head = text.splitlines()[0].removeprefix("🎮 Resident Evil Requiem: ")

    assert event_line(text, ["Resident Evil Requiem"]) == "С" + head[1:] and head.startswith("скидка")


def test_folded_episodes_read_as_the_summary_folds_them():
    def pending(number):
        text = series_messages.message_episode("Укрытие", SEASON, number, None)
        return delivery.Pending(number, number, "series_episode_out", 1, text, {"season": 2, "episode": number}, NOW)

    [unit] = delivery.fold([pending(5), pending(6)], episodes=True)

    assert event_line(unit.text, ["Укрытие"]) == "Вышли серии 5–6"


def test_a_row_carries_the_event_line_and_not_the_lines_of_the_message():
    title = FeedTitle(1, TitleKind.GAME, "Ведьмак 4")
    text = price_events.steam_page_text("The Witcher IV")
    event = FeedEvent(1, price_events.STEAM_PAGE, title, TitleStatus.WANT, text, {"name": "The Witcher IV"}, NOW)

    [day] = feed_rows.recent([event], NOW.date(), {})

    assert [row.event for row in day.rows] == ["Появилась страница в Steam"]  # the payload's name first
    assert {field.name for field in dataclasses.fields(RecentRow)} == {"title", "event", "at", "watched", "follow"}
