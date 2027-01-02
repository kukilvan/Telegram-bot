"""Migration 0026 (spec 3.1 of stage 8.3): the old defaults, Israel and Sunday to Thursday, are written into a base in use,
each only when it is not stored; an empty base gets nothing; Settings of an old base are the same before and after."""

import json

import pytest
from alembic import command
from sqlalchemy import text

from app.tracker.db import create_tracker_engine, migrate
from test_tracker_migration_0023 import alembic_on, scalars

OLD_DEFAULTS = {"store_country": "il", "workdays": [6, 0, 1, 2, 3]}


@pytest.fixture
def engine():
    engine = create_tracker_engine("sqlite://")
    alembic_on(engine, command.upgrade, "0025")
    return engine


def store(engine, **values):
    with engine.begin() as connection:
        for key, value in values.items():
            connection.execute(
                text("INSERT INTO settings (key, value) VALUES (:key, :value)"), {"key": key, "value": json.dumps(value)}
            )


def stored(engine):
    with engine.connect() as connection:
        return {key: json.loads(value) for key, value in connection.execute(text("SELECT key, value FROM settings"))}


def add_title(engine):
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO titles (id, kind, name, original_name, genres, status, tracking_enabled, added_at, status_changed_at, "
            "language) VALUES (1, 'movie', 'Дюна', 'Dune', '[]', 'want', 1, '2026-12-01', '2026-12-01', 'ru')"
        ))


def test_an_empty_base_gets_nothing(engine):
    migrate(engine)

    assert scalars(engine, "SELECT version_num FROM alembic_version") == ["0026"] and stored(engine) == {}


def test_a_base_with_a_title_gets_both(engine):
    add_title(engine)

    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert stored(engine) == OLD_DEFAULTS


def test_a_base_without_titles_but_with_a_setting_gets_both(engine):
    store(engine, summary_at="16:00")

    migrate(engine)

    assert stored(engine) == {"summary_at": "16:00", **OLD_DEFAULTS}


@pytest.mark.parametrize("own", [
    {"store_country": "de"}, {"workdays": []}, {"store_country": "us", "workdays": [0, 1]},
])
def test_own_values_stay(engine, own):
    add_title(engine)
    store(engine, **own)

    migrate(engine)

    assert stored(engine) == {**OLD_DEFAULTS, **own}


def test_down_and_up_again_keep_the_values(engine):
    add_title(engine)
    migrate(engine)

    alembic_on(engine, command.downgrade, "0025")

    assert stored(engine) == OLD_DEFAULTS
    migrate(engine)
    assert stored(engine) == OLD_DEFAULTS
