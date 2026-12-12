"""Migration 0020 (spec 7.1 of stage 9.2a, KI-85): the column `franchise_movies.aired_timing` comes, null for the rows
there are, and the Shikimori snapshot of every anime title is due at the moment of the migration; nothing else changes.
Down: the column goes, the rows stay. A copy of a database file goes to `backups` before the migration runs."""

from datetime import date, datetime, timedelta, timezone

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.tracker.db import BACKUP_FOLDER, MIGRATIONS_DIR, create_session_factory, create_tracker_engine, migrate

NOW = datetime(2026, 12, 4, 12, 0)
LATER = datetime(2026, 12, 5, 9, 0)


def alembic_on(engine, step, revision):
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        step(config, revision)


def version(engine):
    with engine.connect() as connection:
        return connection.scalar(text("SELECT version_num FROM alembic_version"))


def columns(engine):
    with engine.connect() as connection:
        return {row[1] for row in connection.execute(text("PRAGMA table_info(franchise_movies)"))}


def put_title(connection, title_id, kind, snapshots):
    """A title of `kind` with its snapshots: source → the time of its next check."""
    connection.execute(
        text(
            "INSERT INTO titles (id, kind, name, original_name, genres, status, tracking_enabled, added_at, "
            "status_changed_at) VALUES (:id, :kind, 'Тайтл', 'Title', '[]', 'want', 1, :now, :now)"
        ),
        {"id": title_id, "kind": kind, "now": NOW},
    )
    for source, next_check_at in snapshots.items():
        connection.execute(
            text(
                "INSERT INTO source_snapshots (title_id, source, state, observed_at, next_check_at) "
                "VALUES (:t, :s, '{}', :now, :next)"
            ),
            {"t": title_id, "s": source, "now": NOW, "next": next_check_at},
        )


def put_film(connection, film_id, title_id, aired_on):
    connection.execute(
        text(
            "INSERT INTO franchise_movies (id, title_id, name, aired_on, released, shikimori_id) "
            "VALUES (:id, :t, 'Фильм', :aired_on, 0, :sid)"
        ),
        {"id": film_id, "t": title_id, "aired_on": aired_on, "sid": str(film_id)},
    )


def films(engine):
    with engine.connect() as connection:
        return connection.execute(text("SELECT id, title_id, name, aired_on FROM franchise_movies ORDER BY id")).all()


def checks(engine):
    """(title, source) → the time of the next check, as stored."""
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT title_id, source, next_check_at FROM source_snapshots"))
        return {(t, s): at for t, s, at in rows}


@pytest.fixture
def engine():
    return create_tracker_engine("sqlite://")


def test_the_column_comes_null_and_the_shikimori_snapshots_of_anime_are_due(engine):
    alembic_on(engine, command.upgrade, "0019")
    with engine.begin() as connection:
        put_title(connection, 1, "anime", {"shikimori": LATER})
        put_title(connection, 2, "series", {"tmdb_tv": LATER})
        put_title(connection, 3, "movie", {"tmdb_movie": LATER, "tmdb_sequels": LATER})
        put_title(connection, 4, "game", {"igdb": LATER, "steam_prices": LATER})
        put_film(connection, 7, 1, date(2027, 4, 1))
        put_film(connection, 8, 1, None)
    before, kept = checks(engine), films(engine)
    start = datetime.now(timezone.utc).replace(tzinfo=None)

    migrate(engine)

    after = checks(engine)
    assert "aired_timing" in columns(engine) and version(engine) == "0022"
    with engine.connect() as connection:
        assert connection.execute(text("SELECT aired_timing FROM franchise_movies")).all() == [(None,), (None,)]
    assert films(engine) == kept
    due = datetime.fromisoformat(str(after[(1, "shikimori")]))
    assert start - timedelta(seconds=1) <= due <= datetime.now(timezone.utc).replace(tzinfo=None)
    assert {k: v for k, v in after.items() if k[1] != "shikimori"} == {
        k: v for k, v in before.items() if k[1] != "shikimori"
    }


def test_an_empty_database_migrates_and_a_second_run_changes_nothing(engine):
    migrate(engine)
    migrate(engine)

    assert "aired_timing" in columns(engine) and version(engine) == "0022"


def test_down_drops_the_column_and_keeps_the_films(engine):
    alembic_on(engine, command.upgrade, "0019")
    with engine.begin() as connection:
        put_title(connection, 1, "anime", {"shikimori": LATER})
        put_film(connection, 7, 1, date(2027, 4, 1))
    migrate(engine)
    with engine.begin() as connection:
        connection.execute(text("UPDATE franchise_movies SET aired_timing = 'month'"))
    kept = films(engine)

    alembic_on(engine, command.downgrade, "0019")

    assert "aired_timing" not in columns(engine) and version(engine) == "0019" and films(engine) == kept


def test_a_database_file_is_copied_to_backups_before_the_migration(tmp_path):
    path = tmp_path / "tracker.db"
    engine = create_tracker_engine(f"sqlite:///{path}")
    alembic_on(engine, command.upgrade, "0019")
    engine.dispose()

    create_session_factory(f"sqlite:///{path}", now=NOW)

    copies = list((tmp_path / BACKUP_FOLDER).iterdir())
    assert len(copies) == 1 and "before-0019" in copies[0].name
