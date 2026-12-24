"""The Steam library (spec 4.4 of stage 6.7): its last reading in `steam_wishlist` and the table `steam_library_games`, a row per game of it.

The columns are null and the table is empty at first; nothing existing changes. Down: all of it goes.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0024"
down_revision: Union[str, Sequence[str], None] = "0023"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("steam_wishlist", sa.Column("library_count", sa.Integer(), nullable=True))
    op.add_column("steam_wishlist", sa.Column("library_read_at", sa.DateTime(), nullable=True))
    op.add_column("steam_wishlist", sa.Column("library_problem", sa.String(length=16), nullable=True))
    op.create_table("steam_library_games", sa.Column("appid", sa.String(length=16), primary_key=True))


def downgrade() -> None:
    op.drop_table("steam_library_games")
    for name in ("library_problem", "library_read_at", "library_count"):
        op.drop_column("steam_wishlist", name)
