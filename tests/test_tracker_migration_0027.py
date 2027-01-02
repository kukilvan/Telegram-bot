"""Migration 0027 (spec 5 of stage 8.3): `title_texts.asked_at`, empty for the rows of before; down and up again keep the texts."""

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.tracker.db import create_tracker_engine, migrate
from test_tracker_migration_0023 import alembic_on, scalars


@pytest.fixture
def engine():
    engine = create_tracker_engine("sqlite://")
    alembic_on(engine, command.upgrade, "0026")
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO titles (id, kind, name, original_name, genres, status, tracking_enabled, added_at, status_changed_at, "
            "language) VALUES (1, 'movie', 'Дюна', 'Dune', '[]', 'want', 1, '2026-12-01', '2026-12-01', 'ru')"
        ))
        connection.execute(text(
            "INSERT INTO title_texts (title_id, language, name) VALUES (1, 'ru', 'Дюна'), (1, 'en', 'Dune')"
        ))
    return engine


def rows(engine):
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text("SELECT * FROM title_texts ORDER BY language"))]


def test_nobody_knows_when_the_rows_of_before_were_asked(engine):
    before = rows(engine)

    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert scalars(engine, "SELECT version_num FROM alembic_version") == ["0027"]
    assert rows(engine) == [(*row, None) for row in before]


def test_down_takes_the_column_away_and_keeps_the_texts(engine):
    before = rows(engine)
    migrate(engine)

    alembic_on(engine, command.downgrade, "0026")

    assert "asked_at" not in {column["name"] for column in inspect(engine).get_columns("title_texts")}
    assert rows(engine) == before
    migrate(engine)
    assert rows(engine) == [(*row, None) for row in before]
