"""Migration 0021 (spec 9.2c · 6, 6 and 7): `inbox_items.closed_at` and the table `inbox_choices` come, the items stay as
they were; down: both go, and the removed items with them."""

from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text

from app.tracker.db import MIGRATIONS_DIR, create_tracker_engine, migrate
from app.tracker.models import InboxChoice

RECEIVED = datetime(2026, 12, 11, 9, 0)


def alembic_on(engine, step, revision):
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        step(config, revision)


def columns(engine, table="inbox_items"):
    with engine.connect() as connection:
        return {row[1] for row in connection.execute(text(f"PRAGMA table_info({table})"))}


def version(engine):
    with engine.connect() as connection:
        return connection.scalar(text("SELECT version_num FROM alembic_version"))


def insert_item(connection, number, state):
    connection.execute(
        text(
            "INSERT INTO inbox_items (id, state, text, bold, links, forwarded, query, offers, received_at, "
            "last_message_at) VALUES (:n, :state, 'Пост', '[]', '[]', 1, 'Пост', '[]', :at, :at)"
        ),
        {"n": number, "state": state, "at": str(RECEIVED)},
    )


def items(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT id, state, text FROM inbox_items ORDER BY id")).all()


@pytest.fixture
def engine():
    return create_tracker_engine("sqlite://")


def test_the_column_and_the_table_come_and_the_items_stay_open(engine):
    alembic_on(engine, command.upgrade, "0020")
    with engine.begin() as connection:
        insert_item(connection, 1, "waiting")
        insert_item(connection, 2, "inbox")

    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert version(engine) == "0022" and "closed_at" in columns(engine)
    assert columns(engine, "inbox_choices") == {column.name for column in InboxChoice.__table__.columns}
    assert items(engine) == [(1, "waiting", "Пост"), (2, "inbox", "Пост")]
    with engine.connect() as connection:
        assert connection.execute(text("SELECT closed_at FROM inbox_items")).all() == [(None,), (None,)]
        assert connection.execute(select(InboxChoice)).all() == []


def test_down_takes_both_away_with_the_removed_items_and_up_brings_them_back(engine):
    migrate(engine)
    with engine.begin() as connection:
        insert_item(connection, 5, "inbox")
        insert_item(connection, 6, "removed")

    alembic_on(engine, command.downgrade, "0020")
    assert version(engine) == "0020" and "closed_at" not in columns(engine)
    assert "inbox_choices" not in inspect(engine).get_table_names() and items(engine) == [(5, "inbox", "Пост")]

    migrate(engine)
    assert version(engine) == "0022" and "closed_at" in columns(engine) and items(engine) == [(5, "inbox", "Пост")]
