"""When the source gave the texts of a title (spec 5 of stage 8.3): `title_texts.asked_at`.

Nobody knows it for the rows of today, so they stay empty: the texts of TMDb among them are asked anew by the first pass.
Down: the column goes, the texts stay.

Revision ID: 0027
Revises: 0026
Create Date: 2027-01-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0027"
down_revision: Union[str, Sequence[str], None] = "0026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("title_texts", sa.Column("asked_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("title_texts", "asked_at")
