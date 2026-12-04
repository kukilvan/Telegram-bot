"""The normal form of a Russian name (section 3 of stage 9.2b) on the real dictionary pymorphy3, a dictionary that does
not load, and the query of «Найти» of an inbox item (7.4): the normal form for a new and a joined item, never loaded
inside a write session, stored queries kept."""

import asyncio
import logging
from contextlib import contextmanager

import pytest

from app.tracker import name_forms
from app.tracker.candidates import candidates
from app.tracker.context import CoreContext
from app.tracker.core import IncomingMessage
from app.tracker.models import InboxRecord
from app.tracker.name_forms import Dictionary, normal
from inbox_fakes import NOW, Clients, tracker_on
from test_tracker_candidates_9_2b import posts

# --- the examples of 3.3 ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("written, form", [
    ("Ведьмака 4", "Ведьмак 4"),
    ("Ведьмаке", "Ведьмак"),
    ("Гарри Поттеру", "Гарри Поттер"),
    ("Человека-паука", "Человек-паук"),
    ("Аароном Полом", "Аарон Пол"),
    ("Игре престолов", "Игра престолов"),
    ("Ходячих мертвецов", "Ходячие мертвецы"),
    ("Мастера и Маргариты", "Мастер и Маргарита"),  # each noun may be a plural too: the likeliest shared case decides
    ("Майора Грома", "Майор Гром"),
])
def test_the_examples_of_the_spec_go_to_the_nominative(written, form):
    assert normal(written) == form


@pytest.mark.parametrize("name", ["Глиноликий", "Дюна", "Барби", "Dispatch", "Hollow Knight: Silksong"])
def test_the_examples_of_the_spec_that_stay(name):
    assert normal(name) == name


# the other names of the owner's posts, as the dictionary gives them
@pytest.mark.parametrize("written, form", [
    ("Дамблдору", "Дамблдору"),  # KI-98: a surname the dictionary does not know and takes for an indeclinable one
    ("Макгонагалл", "Макгонагалл"),
    ("Снейпу", "Снейп"),
    ("Хагриду", "Хагрид"),
    ("Роберт Робертсон", "Роберт Робертсон"),
    ("Джефф Кили", "Джефф Кили"),
])
def test_the_names_of_the_posts(written, form):
    assert normal(written) == form


@pytest.mark.parametrize("written, form", [
    ("Чужого", "Чужое"),  # KI-98: the likeliest noun is the neuter «чужое», the film is «Чужой»
    ("Хранителя времени", "Хранитель время"),  # KI-98: a genitive after a genitive reads as an apposition
    ("Властелина колец", "Властелина колец"),  # KI-98: «Властелина» may be a woman's name in the nominative
])
def test_the_forms_the_dictionary_gets_wrong(written, form):
    assert normal(written) == form


# --- the rule of 3.2 ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("written, form", [
    ("Новую Дюну", "Новая Дюна"),  # the adjective agrees with its noun
    ("Тёмного рыцаря", "Тёмный рыцарь"),
    ("Звездных войн", "Звёздные войны"),  # the plural stays plural
    ("Атаке титанов", "Атака титанов"),  # the words after the head stay
    ("Мир призраков", "Мир призраков"),
    ("Ведьмака Геральта", "Ведьмак Геральт"),  # an apposition
    ("Красавицу и Чудовище", "Красавица и Чудовище"),  # «и» with a noun in that case
    ("Войну и мир", "Война и мир"),
    ("Война и мир", "Война и мир"),
    ("Отцы и дети", "Отцы и дети"),
    ("ведьмака 4", "ведьмак 4"),  # the first letter as written
    ("ведьмак 3", "ведьмак 3"),
    ("Киберпанке 2077", "Киберпанк 2077"),
    ("«Матрицу»", "«Матрица»"),
    ("Гарри Поттера: Орден Феникса", "Гарри Поттер: Орден Феникса"),  # a sign ends the head
])
def test_the_head_of_a_name_goes_to_the_nominative(written, form):
    assert normal(written) == form


@pytest.mark.parametrize("name", [
    "Игры престолов",  # may be the plural
    "Игры разума",
    "Дом дракона",
    "Властелин колец",
    "В поисках Немо",  # a preposition is no head
    "4 Ведьмака",  # a digit ends the head
    "Dune Мессии",  # so does a Latin word
    "Відьмака",  # a Ukrainian letter: not a word of this dictionary
    "",
    "???",
])
def test_a_name_with_no_oblique_head_stays_as_written(name):
    assert normal(name) == name


# --- loading ------------------------------------------------------------------------------------------------------------


def test_the_dictionary_is_opened_once_and_only_for_a_russian_name(monkeypatch):
    opened = []

    def open_():
        opened.append(True)
        return name_forms._open()

    monkeypatch.setattr(name_forms, "_dictionary", Dictionary(open_))

    assert normal("Hollow Knight: Silksong") == "Hollow Knight: Silksong" and opened == []
    assert [normal("Ведьмака"), normal("Ведьмаке")] == ["Ведьмак", "Ведьмак"]
    assert opened == [True]


def test_a_dictionary_that_does_not_load_leaves_names_as_written_with_one_log_line(monkeypatch, caplog):
    def broken():
        raise ImportError("no dictionary")

    monkeypatch.setattr(name_forms, "_dictionary", Dictionary(broken))

    with caplog.at_level(logging.WARNING, logger=name_forms.__name__):
        name_forms.load()
        assert [normal("Ведьмака 4"), normal("Гарри Поттеру")] == ["Ведьмака 4", "Гарри Поттеру"]

    assert len(caplog.records) == 1 and "no dictionary" in caplog.records[0].getMessage()


# --- the query of «Найти» -----------------------------------------------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def tracker(clock):
    return tracker_on(Clients(), "sqlite://", clock)


def take(tracker, text, **fields):
    return asyncio.run(tracker.take_in(IncomingMessage(text=text, **fields))).item_id


def query(tracker, item_id):
    return asyncio.run(tracker.inbox_item(item_id)).query


@pytest.mark.parametrize("number, found", [(27, "Гарри Поттер"), (32, "Ведьмак 4")])
def test_the_query_of_a_new_item_is_the_normal_form_of_its_first_candidate(tracker, number, found):
    text, bold, _ = posts()[number]

    assert query(tracker, take(tracker, text, bold=bold, forwarded=True)) == found
    assert candidates(text, bold=bold, forwarded=True)[0].name != found  # the candidate keeps its written form


@pytest.mark.parametrize("number, found", [(27, "Гарри Поттер"), (32, "Ведьмак 4")])
def test_the_query_of_a_joined_item_is_in_the_normal_form_too(tracker, number, found):
    text, bold, _ = posts()[number]
    first = take(tracker, "Смотри")

    assert take(tracker, text, bold=bold, forwarded=True) == first
    assert query(tracker, first) == found


def test_an_item_stored_before_keeps_its_query(tracker, clock):
    text, bold, _ = posts()[32]
    stored = take(tracker, text, bold=bold, forwarded=True)
    with tracker._inbox.ctx.write_session() as session:  # as it was taken in before the normal form
        session.get(InboxRecord, stored).query = "Ведьмака 4"
        session.commit()
    clock.now = NOW.replace(year=NOW.year + 1)

    take(tracker, "Дюна")  # the stored one moves to «Входящие»
    asyncio.run(tracker.expire_inbox())

    assert query(tracker, stored) == "Ведьмака 4"


def test_the_dictionary_is_never_loaded_inside_a_write_session(tracker, monkeypatch):
    write_session = CoreContext.write_session
    inside, loads = [], []

    @contextmanager
    def watched(ctx):
        with write_session(ctx) as session:
            inside.append(True)
            try:
                yield session
            finally:
                inside.pop()

    def open_():
        loads.append(bool(inside))
        return name_forms._open()

    monkeypatch.setattr(CoreContext, "write_session", watched)
    monkeypatch.setattr(name_forms, "_dictionary", Dictionary(open_))

    take(tracker, "Посмотри «Ведьмака»", forwarded=True)

    assert loads == [False]
