"""The column `franchise_movies.aired_timing`: `month` or `year` for a franchise film Shikimori knows only by its month
or year (spec 7.1 of stage 9.2a, KI-85); null — a day, or no date.

The rows there are keep null: a stored first-of-month day cannot be told from a real one by the base alone, so the
Shikimori snapshot of every anime title is due at the moment of the migration (as 0018), and the first polling pass
after the start (within a minute) writes the films again with their precision. Added and dropped with `ALTER TABLE`,
as in 0019. The copy of the database goes to `data/backups/` before, as for every migration.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-04

"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0020"
down_revision: Union[str, Sequence[str], None] = "0019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SHIKIMORI, ANIME = "shikimori", "anime"  # the snapshot source and the title kind when this migration was written

_titles = sa.table("titles", sa.column("id", sa.Integer), sa.column("kind", sa.String))
_snapshots = sa.table(
    "source_snapshots",
    sa.column("title_id", sa.Integer),
    sa.column("source", sa.String),
    sa.column("next_check_at", sa.DateTime),
)


def upgrade() -> None:
    op.execute("ALTER TABLE franchise_movies ADD COLUMN aired_timing VARCHAR(16)")
    now = datetime.now(timezone.utc).replace(tzinfo=None)  # naive UTC, as every moment of the tracker
    anime = sa.select(_titles.c.id).where(_titles.c.kind == ANIME)
    op.get_bind().execute(
        _snapshots.update()
        .where(_snapshots.c.source == SHIKIMORI, _snapshots.c.title_id.in_(anime))
        .values(next_check_at=now)
    )


def downgrade() -> None:
    op.execute("ALTER TABLE franchise_movies DROP COLUMN aired_timing")  # a check that came earlier is nothing to undo
