"""The language of the instance (`app/language.py`, spec 2 and 3.2 of stage 8.1; ADR 0027): where it comes from and every
spoiled value, a block in another language, `say`, `Phrase` in each way a text is shown, `counted`; the dates, kinds and
statuses in both languages, the JSON export that stays as it is, and the start of the process."""

import asyncio
import copy
import json
import logging
import pickle
import sqlite3
from datetime import date, datetime, time, timezone

import pytest
from jinja2 import Environment

import app.main as app_main
from app import config, language
from app.bot.inbox_handlers import question_markup
from app.language import Language, Phrase, counted, current, say, using
from app.tracker import cards, feed_rows, moment_words, offer_cards
from app.tracker.core import Tracker
from app.tracker.db import create_session_factory
from app.tracker.kinds import KINDS, not_out_text
from app.tracker.models import EpisodeTiming, Title, TitleKind, TitleStatus
from app.tracker.release_dates import ReleaseDate
from app.tracker.seasons import Episode
from app.web.feed import _soon_words

SAVED = Phrase("Сохранено", "Saved")
ROW = "INSERT INTO settings VALUES ('language', ?)"


@pytest.fixture
def base(tmp_path):
    """Makes a database with this text in the row `language` (None: no row), as the app leaves it: in WAL mode."""

    def make(value=None, table="settings"):
        file = tmp_path / "папка с базой" / "tracker.db"
        file.parent.mkdir()
        connection = sqlite3.connect(file)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(f"CREATE TABLE {table} (key VARCHAR(64) PRIMARY KEY, value JSON)")
        if value is not None:
            connection.execute(ROW, (value,))
        connection.commit()
        connection.close()
        return file

    return make


# --- where the language comes from (2.1) ----------------------------------------------------------------------------


@pytest.mark.parametrize("row, env, expected", [
    ('"en"', "", "en"), ('"en"', "ru", "en"), ('"ru"', "en", "ru"),  # the choice of Settings beats `.env`
    (None, "en", "en"), (None, "ru", "ru"), (None, "", "ru"),
    (None, "  EN ", "en"), (None, "Ru", "ru"), (None, "   ", "ru"),
])
def test_the_order_is_the_row_then_env_then_russian(base, caplog, row, env, expected):
    assert language.start(base(row), env) == expected == current()
    assert caplog.records == []


@pytest.mark.parametrize("row", ['"de"', '"EN"', "null", "5", '["en"]', "{}", "en", "", b"\xff\xfe"])
@pytest.mark.parametrize("env, expected", [("en", "en"), ("", "ru")])
def test_a_spoiled_row_is_one_line_in_the_log_and_env_decides(base, caplog, row, env, expected):
    assert language.start(base(row), env) == expected
    assert [record.levelno for record in caplog.records] == [logging.WARNING]


def test_a_spoiled_env_is_one_line_in_the_log_that_does_not_repeat_the_value(base, caplog):
    assert language.start(base(), "secret-pasted-here") == Language.RU
    [record] = caplog.records
    assert "APP_LANGUAGE" in record.getMessage() and "secret" not in record.getMessage()


def test_both_spoiled_is_russian_with_a_line_for_each(base, caplog):
    assert language.start(base('"de"'), "de") == Language.RU
    assert len(caplog.records) == 2


def test_no_database_yet_is_env_without_a_word(tmp_path, caplog):
    assert language.start(tmp_path / "tracker.db", "en") == Language.EN
    assert language.start(None, "en") == Language.EN
    assert caplog.records == [] and list(tmp_path.iterdir()) == []  # nothing was made


def test_a_database_that_cannot_be_read_gives_the_language_of_env(tmp_path, base, caplog):
    spoiled = tmp_path / "spoiled.db"
    spoiled.write_bytes(b"not a database at all" * 100)
    assert language.start(spoiled, "en") == Language.EN
    assert language.start(base(table="another"), "en") == Language.EN  # a base without the table
    assert len(caplog.records) == 2


def test_the_row_as_the_settings_keep_it_is_read(tmp_path):
    from app.tracker.models import SettingRecord

    file = tmp_path / "tracker.db"
    with create_session_factory(f"sqlite:///{file.as_posix()}")() as session:
        session.add(SettingRecord(key=language.SETTING, value="en"))
        session.commit()
        assert language.start(file, "ru") == Language.EN  # the base may be open


# --- the start of the process ---------------------------------------------------------------------------------------


def test_the_process_knows_its_language_before_the_settings_are_checked(monkeypatch):
    seen = []

    async def main():
        seen.append(current())
        raise RuntimeError("no settings")

    monkeypatch.setattr(app_main, "setup_logging", lambda level: None)
    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    monkeypatch.setattr(app_main, "main", main)
    monkeypatch.setattr(app_main, "report_startup_error", lambda exc: seen.append(current()))
    monkeypatch.setenv("APP_LANGUAGE", "En ")

    assert app_main.run() == 1
    assert seen == [Language.EN, Language.EN]  # the report of the failure too


# --- a block in another language --------------------------------------------------------------------------------------


def test_a_block_speaks_its_language_and_gives_back_the_one_before():
    with using(Language.EN):
        assert say("да", "yes") == "yes"
        with using(Language.RU):
            assert say("да", "yes") == "да"
        assert say("да", "yes") == "yes"
    with pytest.raises(ValueError), using(Language.EN):
        raise ValueError
    assert current() is Language.RU
    language.choose(Language.EN)
    with using(Language.RU):
        assert current() is Language.RU
    assert current() is Language.EN


def test_a_block_reaches_its_threads_and_no_other_task():
    async def scene():
        inside, go_on = asyncio.Event(), asyncio.Event()

        async def block():
            with using(Language.EN):
                inside.set()
                await go_on.wait()
                return await asyncio.to_thread(current)

        task = asyncio.create_task(block())
        await inside.wait()
        beside = current(), await asyncio.to_thread(current)
        go_on.set()
        return beside, await task

    assert asyncio.run(scene()) == ((Language.RU, Language.RU), Language.EN)


# --- a phrase ---------------------------------------------------------------------------------------------------------

SHOWN = [
    (str, "Сохранено", "Saved"),
    (lambda p: f"{p}", "Сохранено", "Saved"),
    (lambda p: f"{p!s}: {p:>10}", "Сохранено:  Сохранено", "Saved:      Saved"),
    (lambda p: "{}".format(p), "Сохранено", "Saved"),
    (lambda p: "%s" % p, "Сохранено", "Saved"),
    (lambda p: p + ".", "Сохранено.", "Saved."),
    (lambda p: "✅ " + p, "✅ Сохранено", "✅ Saved"),
    (lambda p: p + p, "СохраненоСохранено", "SavedSaved"),
    (lambda p: p[0], "С", "S"),
    (lambda p: p[:4], "Сохр", "Save"),
    (lambda p: p.lower(), "сохранено", "saved"),
    (lambda p: p.upper(), "СОХРАНЕНО", "SAVED"),
    (lambda p: p.replace("Saved", "Kept"), "Сохранено", "Kept"),
    (len, 9, 5),
    (lambda p: say(p, p), "Сохранено", "Saved"),
    (lambda p: str(copy.deepcopy(p)), "Сохранено", "Saved"),
    (lambda p: str(pickle.loads(pickle.dumps(p))), "Сохранено", "Saved"),
]


@pytest.mark.parametrize("number", range(len(SHOWN)))
def test_a_phrase_gives_the_text_of_now(number):
    show, russian, english = SHOWN[number]
    assert show(SAVED) == russian
    with using(Language.EN):
        assert show(SAVED) == english


def test_what_leaves_through_str_is_an_ordinary_text():
    with using(Language.EN):
        assert [type(text) for text in (str(SAVED), f"{SAVED}", SAVED[:3], SAVED + "", say(SAVED, SAVED))] == [str] * 5
        assert json.dumps(str(SAVED)) == '"Saved"'


def test_a_phrase_with_places_is_filled_in_the_language_of_now():
    phrase = Phrase("Не удалось связаться с {source}", "Could not reach {source}")
    assert phrase.format(source="IGDB") == "Не удалось связаться с IGDB"
    with using(Language.EN):
        assert phrase.format(source="IGDB") == "Could not reach IGDB"
    assert Phrase("вышло %d", "%d out") % 5 == "вышло 5"


def test_a_phrase_stays_its_russian_as_a_key():
    with using(Language.EN):
        assert SAVED == "Сохранено" and {SAVED: 1}["Сохранено"] == 1


def test_a_template_shows_the_text_of_now_and_escapes_it():
    template = Environment(autoescape=True).from_string("{{ p }}|{{ p ~ '!' }}|{{ [p, p]|join(', ') }}|{{ p|upper }}|{{ q ~ '&' }}")
    values = {"p": SAVED, "q": Phrase("<б>", "<b> \"'")}
    assert template.render(values) == "Сохранено|Сохранено!|Сохранено, Сохранено|СОХРАНЕНО|&lt;б&gt;&amp;"
    with using(Language.EN):
        assert template.render(values) == "Saved|Saved!|Saved, Saved|SAVED|&lt;b&gt; &#34;&#39;&amp;"


def test_counted():
    assert [counted(n, "title", "titles") for n in (0, 1, 2, 11, 21)] == [
        "0 titles", "1 title", "2 titles", "11 titles", "21 titles",
    ]


# --- dates, kinds and statuses ------------------------------------------------------------------------------------------

DAY, NOW = date(2026, 12, 15), datetime(2026, 11, 7, 16, 20)
AWARE = NOW.replace(tzinfo=timezone.utc)
QUARTER = ReleaseDate(year=2027, quarter=2)
MONTH = ReleaseDate(year=2027, month=1)
LATER = [
    feed_rows.UpcomingRow(feed_rows.FeedTitle(number, TitleKind.GAME, "Игра", None), rough.end, "", rough=rough)
    for number, rough in enumerate((MONTH, QUARTER, ReleaseDate(year=2028)), 1)
]
EXACT = Episode(1, datetime(2026, 10, 12, 18, 0), EpisodeTiming.EXACT)


@pytest.mark.parametrize("make, russian, english", [
    (lambda: moment_words.month_name(3), "март", "March"),
    (lambda: moment_words.format_date(DAY), "15 декабря 2026", "15 December 2026"),
    (lambda: moment_words.format_date(None), "не объявлена", "not announced"),
    (lambda: moment_words.format_short_date(DAY), "15 дек 2026", "15 Dec 2026"),
    (lambda: moment_words.format_weekday_date(DAY), "вт, 15 дек", "Tue, 15 Dec"),
    (lambda: moment_words.format_weekday_day(DAY), "вт, 15 декабря", "Tue, 15 December"),
    (lambda: moment_words.weekday_name(DAY), "Вторник", "Tuesday"),
    (lambda: moment_words.past_day_words(DAY, DAY), ("Сегодня", "вт, 15 декабря"), ("Today", "Tue, 15 December")),
    (lambda: moment_words.past_day_words(date(2026, 12, 14), DAY), ("Вчера", "пн, 14 декабря"), ("Yesterday", "Mon, 14 December")),
    (lambda: moment_words.past_day_words(date(2026, 12, 10), DAY), ("Четверг", "10 декабря"), ("Thursday", "10 December")),
    (lambda: moment_words.past_day_words(date(2026, 11, 3), DAY), ("3 ноября", "вт"), ("3 November", "Tue")),
    (lambda: moment_words.past_day_words(date(2025, 11, 3), DAY), ("3 ноября 2025", "пн"), ("3 November 2025", "Mon")),
    (lambda: moment_words.format_near_day(DAY, DAY), "сегодня", "today"),
    (lambda: moment_words.format_near_day(date(2026, 12, 16), DAY), "завтра", "tomorrow"),
    (lambda: moment_words.format_near_day(date(2027, 3, 12), DAY), "12 мар 2027", "12 Mar 2027"),
    (lambda: moment_words.format_short_month(5, 2027), "май 2027", "May 2027"),
    (lambda: moment_words.format_short_quarter(1, 2027), "1 кв. 2027", "Q1 2027"),
    (lambda: moment_words.release_ahead(ReleaseDate.of_day(DAY), NOW.date()), "выйдет 15 дек", "coming 15 Dec"),
    (lambda: moment_words.release_ahead(MONTH, DAY), "выйдет в янв 2027", "coming in Jan 2027"),
    (lambda: moment_words.release_ahead(QUARTER, DAY), "выйдет в 2 кв. 2027", "coming in Q2 2027"),
    (lambda: moment_words.release_ahead(ReleaseDate(year=2028), DAY), "выйдет в 2028", "coming in 2028"),
    (lambda: moment_words.format_episode_when(EXACT, timezone.utc), "пн, 12 окт в 18:00", "Mon, 12 Oct at 18:00"),
    (lambda: moment_words.format_past_moment(datetime(2026, 11, 7, 14, 5, tzinfo=timezone.utc), AWARE), "в 14:05", "at 14:05"),
    (lambda: moment_words.format_past_moment(datetime(2026, 11, 6, 23, 10, tzinfo=timezone.utc), AWARE), "вчера в 23:10", "yesterday at 23:10"),
    (lambda: moment_words.format_past_moment(datetime(2025, 10, 26, 9, 5, tzinfo=timezone.utc), AWARE), "26 окт 2025 в 09:05", "26 Oct 2025 at 09:05"),
    (lambda: moment_words.format_month_year(3, 2027), "марта 2027", "March 2027"),
    (lambda: moment_words.format_day_month(DAY), "15 декабря", "15 December"),
    (lambda: moment_words.moment_in_words(datetime(2026, 11, 7, 14, 5), NOW), "сегодня в 14:05", "today at 14:05"),
    (lambda: moment_words.moment_in_words(datetime(2026, 11, 6, 23, 10), NOW), "вчера в 23:10", "yesterday at 23:10"),
    (lambda: moment_words.moment_in_words(datetime(2026, 11, 4, 7, 58), NOW), "4 ноября в 07:58", "4 November at 07:58"),
    (lambda: moment_words.moment_in_words(datetime(2025, 11, 4, 7, 58), NOW), "4 ноября 2025 в 07:58", "4 November 2025 at 07:58"),
    (lambda: (MONTH.label, MONTH.phrase), ("январь 2027", "в январе 2027"), ("January 2027", "in January 2027")),
    (lambda: (QUARTER.label, QUARTER.phrase), ("2 квартал 2027", "во 2 квартале 2027"), ("Q2 2027", "in Q2 2027")),
    (lambda: ReleaseDate(year=2028).phrase, "в 2028", "in 2028"),
    (lambda: (ReleaseDate().label, ReleaseDate().phrase), ("дата не объявлена",) * 2, ("date not announced",) * 2),
    (lambda: offer_cards.released_line(ReleaseDate(), DAY), "дата не объявлена", "date not announced"),
    (lambda: [_soon_words(date(2026, 12, day), DAY)[0] for day in (15, 16, 17)], ["Сегодня", "Завтра", "Четверг"], ["Today", "Tomorrow", "Thursday"]),
    (lambda: [(group.label, group.year) for group in feed_rows.later_groups(LATER)],
     [("Январь", "2027"), ("2 квартал", "2027"), ("2028 год", "")], [("January", "2027"), ("Q2", "2027"), ("2028", "")]),
    (lambda: cards.status_word(TitleKind.MOVIE, TitleStatus.WANT), "Хочу посмотреть", "Want to watch"),
    (lambda: cards.status_word(TitleKind.GAME, TitleStatus.WANT), "Хочу поиграть", "Want to play"),
    (lambda: cards.status_word(TitleKind.SERIES, TitleStatus.WAITING), "Жду новый сезон", "Waiting for a new season"),
    (lambda: cards.status_word(TitleKind.GAME, TitleStatus.COMPLETED), "Прошёл", "Completed"),
    (lambda: [str(KINDS[kind].label) for kind in TitleKind], ["Фильм", "Сериал", "Аниме", "Игра"], ["Film", "Series", "Anime", "Game"]),
    (lambda: [str(KINDS[kind].plural) for kind in TitleKind], ["Фильмы", "Сериалы", "Аниме", "Игры"], ["Films", "Series", "Anime", "Games"]),
    (lambda: not_out_text(TitleKind.GAME), "Игра ещё не вышла — отметить можно после выхода",
     "The game is not out yet — it can be marked after the release"),
])
def test_the_dates_kinds_and_statuses_in_both_languages(make, russian, english):
    assert make() == russian
    with using(Language.EN):
        assert make() == english


def test_the_hour_of_an_episode_is_the_same_in_both():
    assert moment_words.episode_when(EXACT, timezone.utc) == (date(2026, 10, 12), time(18, 0))


def test_a_button_of_the_bot_gets_the_word_of_now():
    language.choose(Language.EN)
    sent = json.loads(question_markup(7).model_dump_json())
    assert [b["text"] for row in sent["inline_keyboard"][:2] for b in row] == ["Film", "Series", "Anime", "Game"]


def test_the_json_export_is_the_same_in_both_languages():
    factory = create_session_factory("sqlite://")
    now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
    with factory() as session:
        added = now.replace(tzinfo=None)
        session.add(Title(
            kind=TitleKind.GAME, name="Hades II", original_name="", genres=[], status=TitleStatus.WANT,
            tracking_enabled=True, added_at=added, status_changed_at=added,
        ))
        session.commit()
    tracker = Tracker(factory, clock=lambda: now, sender=None)

    russian = asyncio.run(tracker.export_all()).content
    language.choose(Language.EN)

    assert asyncio.run(tracker.export_all()).content == russian and "Хочу поиграть" in russian.decode()
