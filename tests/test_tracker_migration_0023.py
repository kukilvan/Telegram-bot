"""Migration 0023 (spec 8 of stage 6.6): the two tables of the Steam wishlist come empty with every column of their models;
a deleted game stays without its title; down: both go, the titles stay."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.tracker.db import MIGRATIONS_DIR, create_tracker_engine, migrate
from app.tracker.wishlist_models import WishlistGameRecord, WishlistRecord

TABLES = {"steam_wishlist": WishlistRecord, "steam_wishlist_games": WishlistGameRecord}


def alembic_on(engine, step, revision):
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        step(config, revision)


def scalars(engine, query):
    with engine.connect() as connection:
        return list(connection.scalars(text(query)))


@pytest.fixture
def engine():
    engine = create_tracker_engine("sqlite://")
    alembic_on(engine, command.upgrade, "0022")
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO settings (key, value) VALUES ('store_country', '\"il\"')"))
    return engine


def test_both_tables_come_empty_with_the_columns_of_their_models(engine):
    migrate(engine)
    migrate(engine)  # a second run changes nothing

    assert scalars(engine, "SELECT version_num FROM alembic_version") == ["0027"]
    for name, model in TABLES.items():
        columns = {column["name"]: column["nullable"] for column in inspect(engine).get_columns(name)}
        assert columns == {column.name: column.nullable for column in model.__table__.columns}, name
        assert inspect(engine).get_foreign_keys(name) == []
        assert scalars(engine, f"SELECT count(*) FROM {name}") == [0]


def test_down_takes_both_away_and_nothing_else(engine):
    before = set(inspect(engine).get_table_names())
    migrate(engine)

    alembic_on(engine, command.downgrade, "0022")

    assert set(inspect(engine).get_table_names()) == before and not before & set(TABLES)
    assert scalars(engine, "SELECT key FROM settings ORDER BY key") == ["store_country", "workdays"]  # the second by 0026
    migrate(engine)
    assert set(TABLES) <= set(inspect(engine).get_table_names())
