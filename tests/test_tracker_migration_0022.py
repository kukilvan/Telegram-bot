"""Migration 0022 (spec 9.2c · 6, 8.2): the table `inbox_pictures` comes empty and the items stay; its row goes with the
item; down: the table goes, the items stay."""

from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.tracker.db import MIGRATIONS_DIR, create_tracker_engine, migrate
from app.tracker.models import InboxPictureRecord

RECEIVED = datetime(2026, 12, 11, 9, 0)


def alembic_on(engine, step, revision):
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        step(config, revision)


def insert_item(connection, number):
    connection.execute(
        text(
            "INSERT INTO inbox_items (id, state, text, bold, links, forwarded, query, offers, received_at, "
            "last_message_at) VALUES (:n, 'inbox', 'Пост', '[]', '[]', 1, 'Пост', '[]', :at, :at)"
        ),
        {"n": number, "at": str(RECEIVED)},
    )


def insert_picture(connection, number):
    connection.execute(
        text("INSERT INTO inbox_pictures (item_id, content, width, height, video) VALUES (:n, x'ffd8ff', 2, 1, 0)"),
        {"n": number},
    )


def numbers(engine, column, table):
    with engine.connect() as connection:
        return list(connection.scalars(text(f"SELECT {column} FROM {table} ORDER BY 1")))


def version(engine):
    return numbers(engine, "version_num", "alembic_version")


@pytest.fixture
def engine():
    return create_tracker_engine("sqlite://")


def test_the_table_comes_empty_and_the_items_stay(engine):
    alembic_on(engine, command.upgrade, "0021")
    with engine.begin() as connection:
        insert_item(connection, 1)

    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert version(engine) == ["0022"] and numbers(engine, "id", "inbox_items") == [1]
    columns = {column["name"] for column in inspect(engine).get_columns("inbox_pictures")}
    assert columns == {column.name for column in InboxPictureRecord.__table__.columns}
    assert numbers(engine, "item_id", "inbox_pictures") == []


def test_a_picture_goes_with_its_item(engine):
    migrate(engine)
    with engine.begin() as connection:
        for number in (1, 2):
            insert_item(connection, number)
            insert_picture(connection, number)

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM inbox_items WHERE id = 1"))

    assert numbers(engine, "item_id", "inbox_pictures") == [2]


def test_down_takes_the_table_away_and_keeps_the_items(engine):
    migrate(engine)
    with engine.begin() as connection:
        insert_item(connection, 5)
        insert_picture(connection, 5)

    alembic_on(engine, command.downgrade, "0021")
    assert version(engine) == ["0021"] and "inbox_pictures" not in inspect(engine).get_table_names()
    assert numbers(engine, "id", "inbox_items") == [5]

    migrate(engine)
    assert version(engine) == ["0022"] and numbers(engine, "item_id", "inbox_pictures") == []
