"""The choice memory of «Входящие» (spec 9.2c · 6, sections 6 and 7): the table `inbox_choices`, one row per closed inbox
item, and the column `inbox_items.closed_at`, when the item was closed.

A closed item keeps its row for an hour (the state `removed`), so «Вернуть» and «×» of the Поиск can bring it back; its
row of the memory stays after it, so `item_id` is no foreign key. Items closed before this migration were deleted at
once: they have no row. Down: the removed items go with the column, since nothing before it knows their state. The column
is added and dropped with `ALTER TABLE`, as in 0019.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0021"
down_revision: Union[str, Sequence[str], None] = "0020"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE inbox_items ADD COLUMN closed_at DATETIME")
    op.create_table(
        "inbox_choices",
        sa.Column("item_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("closed_at", sa.DateTime(), nullable=False),
        sa.Column("ending", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("bold", sa.JSON(), nullable=False),
        sa.Column("links", sa.JSON(), nullable=False),
        sa.Column("forwarded", sa.Boolean(), nullable=False),
        sa.Column("post_url", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(16), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=False),
        sa.Column("offers", sa.JSON(), nullable=False),
        sa.Column("chosen", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("inbox_choices")
    op.execute("DELETE FROM inbox_items WHERE state = 'removed'")
    op.execute("ALTER TABLE inbox_items DROP COLUMN closed_at")
