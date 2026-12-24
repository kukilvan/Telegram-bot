"""The Steam wishlist (spec 8 of stage 6.6): the tables `steam_wishlist`, the profile with its last reading, and `steam_wishlist_games`, a row per game seen in it.

Both come empty; nothing existing changes. Down: both go.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0023"
down_revision: Union[str, Sequence[str], None] = "0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "steam_wishlist",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("profile", sa.String(length=17), nullable=False),
        sa.Column("count", sa.Integer(), nullable=True),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.Column("connected_at", sa.DateTime(), nullable=True),
        sa.Column("next_check_at", sa.DateTime(), nullable=False),
        sa.Column("problem", sa.String(length=16), nullable=True),
    )
    op.create_table(
        "steam_wishlist_games",
        sa.Column("appid", sa.String(length=16), primary_key=True),
        sa.Column("wished_at", sa.DateTime(), nullable=False),
        sa.Column("present", sa.Boolean(), nullable=False),
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("told", sa.Boolean(), nullable=False),
        sa.Column("igdb_id", sa.String(length=32), nullable=True),
        sa.Column("name", sa.String(length=500), nullable=True),
        sa.Column("asked_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("steam_wishlist_games")
    op.drop_table("steam_wishlist")
