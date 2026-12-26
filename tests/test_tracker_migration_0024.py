"""Migration 0024 (spec 4.4 of stage 6.7): the columns of the library come empty beside a wishlist that was read, its table
comes empty; down: they go, the wishlist stays."""

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.tracker.db import create_tracker_engine, migrate
from app.tracker.wishlist_models import LibraryGameRecord, WishlistRecord
from test_tracker_migration_0023 import alembic_on, scalars

COLUMNS = {"library_count", "library_read_at", "library_problem"}


@pytest.fixture
def engine():
    engine = create_tracker_engine("sqlite://")
    alembic_on(engine, command.upgrade, "0023")
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO steam_wishlist (id, profile, count, read_at, next_check_at) "
            "VALUES (1, '76561190000000001', 2, '2026-12-24 11:05:00', '2026-12-24 17:05:00')"
        ))
        connection.execute(text(
            "INSERT INTO steam_wishlist_games (appid, wished_at, present, told) VALUES ('10', '2026-01-01 00:00:00', 1, 1)"
        ))
    return engine


def columns(engine, name):
    return {column["name"]: column["nullable"] for column in inspect(engine).get_columns(name)}


def test_the_columns_and_the_table_come_empty_and_the_wishlist_stays(engine):
    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert scalars(engine, "SELECT version_num FROM alembic_version") == ["0025"]
    for model in (WishlistRecord, LibraryGameRecord):
        table = model.__table__
        assert columns(engine, table.name) == {column.name: column.nullable for column in table.columns}
    with engine.connect() as connection:
        row = connection.execute(text("SELECT count, library_count, library_read_at, library_problem FROM steam_wishlist")).one()
    assert tuple(row) == (2, None, None, None)
    assert scalars(engine, "SELECT count(*) FROM steam_library_games") == [0]
    assert scalars(engine, "SELECT appid FROM steam_wishlist_games") == ["10"]


def test_down_takes_away_what_it_added_and_nothing_else(engine):
    tables, before = set(inspect(engine).get_table_names()), columns(engine, "steam_wishlist")
    migrate(engine)

    alembic_on(engine, command.downgrade, "0023")

    assert set(inspect(engine).get_table_names()) == tables and columns(engine, "steam_wishlist") == before
    assert not COLUMNS & set(before) and scalars(engine, "SELECT profile FROM steam_wishlist") == ["76561190000000001"]
    migrate(engine)
    assert COLUMNS <= set(columns(engine, "steam_wishlist"))
