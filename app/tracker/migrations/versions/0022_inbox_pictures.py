"""The pictures of the posts of «Входящие» (spec 9.2c · 6, 8.2): the table `inbox_pictures`, at most one JPEG per inbox item.

The row goes with its item (`ON DELETE CASCADE`). Items that came before this migration have none. Down: the table goes,
the items stay.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0022"
down_revision: Union[str, Sequence[str], None] = "0021"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "inbox_pictures",
        sa.Column(
            "item_id", sa.Integer(), sa.ForeignKey("inbox_items.id", ondelete="CASCADE"), primary_key=True,
            autoincrement=False,
        ),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("video", sa.Boolean(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("inbox_pictures")
