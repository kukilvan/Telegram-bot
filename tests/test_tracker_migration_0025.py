"""Migration 0025 (spec 3 of stage 8.2) on an old base: every title gets its Russian row from its columns, seasons and films
their Russian name in `names`; the app reads the base as before; down: the columns stay as they are."""

import pytest
from alembic import command
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.language import Language
from app.tracker.db import create_tracker_engine, migrate
from app.tracker.models import MovieRecord, SeasonRecord, Title
from app.tracker.text_models import TitleText
from test_tracker_migration_0023 import alembic_on, scalars

NAME = "Дети «Дюны» \"2\" \\ ё"  # what JSON has to escape


@pytest.fixture
def engine():
    engine = create_tracker_engine("sqlite://")
    alembic_on(engine, command.upgrade, "0024")
    with engine.begin() as connection:
        for number, kind, genres, overview, poster in (
            (3, "anime", '["\\u0434\\u0440\\u0430\\u043c\\u0430"]', "Описание", "/p.jpg"), (7, "game", "[]", None, None),
        ):
            connection.execute(text(
                "INSERT INTO titles (id, kind, name, original_name, genres, overview, poster_path, status, tracking_enabled, "
                "added_at, status_changed_at) VALUES (:id, :kind, :name, 'Dune', :genres, :overview, :poster, 'want', 1, "
                "'2026-12-01 00:00:00', '2026-12-01 00:00:00')"
            ), {"id": number, "kind": kind, "name": NAME, "genres": genres, "overview": overview, "poster": poster})
        connection.execute(text("INSERT INTO seasons (title_id, number, name, watched) VALUES (3, 1, :name, 1)"), {"name": NAME})
        connection.execute(text(
            "INSERT INTO franchise_movies (title_id, name, released, shikimori_id) VALUES (3, :name, 0, '5')"
        ), {"name": NAME})
    return engine


def columns(engine, name):
    return {column["name"]: column["nullable"] for column in inspect(engine).get_columns(name)}


def test_every_text_gets_its_russian_row(engine):
    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert scalars(engine, "SELECT version_num FROM alembic_version") == ["0025"]
    with Session(engine) as session:
        assert [(t.id, t.language, t.name) for t in session.scalars(select(Title).order_by(Title.id))] == [
            (3, Language.RU, NAME), (7, Language.RU, NAME),
        ]
        rows = session.scalars(select(TitleText).order_by(TitleText.title_id)).all()
        assert [(r.title_id, r.language, r.name, r.overview, r.genres, r.poster_path) for r in rows] == [
            (3, Language.RU, NAME, "Описание", ["драма"], "/p.jpg"), (7, Language.RU, NAME, None, None, None),
        ]
        for model in (SeasonRecord, MovieRecord):
            assert [(r.name, r.names) for r in session.scalars(select(model))] == [(NAME, {"ru": NAME})]


def test_the_tables_are_those_of_the_models(engine):
    migrate(engine)

    for model in (Title, TitleText, SeasonRecord, MovieRecord):
        table = model.__table__
        assert columns(engine, table.name) == {column.name: column.nullable for column in table.columns}
    [key] = inspect(engine).get_foreign_keys("title_texts")
    assert key["referred_table"] == "titles" and key["options"] == {"ondelete": "CASCADE"}


def test_down_takes_away_what_it_added_and_keeps_the_titles(engine):
    names = ("titles", "seasons", "franchise_movies")
    tables, before = set(inspect(engine).get_table_names()), [columns(engine, name) for name in names]
    migrate(engine)

    alembic_on(engine, command.downgrade, "0024")

    assert set(inspect(engine).get_table_names()) == tables and [columns(engine, name) for name in names] == before
    assert scalars(engine, "SELECT name FROM titles ORDER BY id") == [NAME, NAME]
    migrate(engine)
    assert scalars(engine, "SELECT count(*) FROM title_texts") == [2]
