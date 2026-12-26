"""The texts of a title by language (ADR 0028, spec 3 of stage 8.2): `titles.language`, the table `title_texts` with a row per title and language, `names` of seasons and franchise films.

Everything stored until now is Russian: every title gets `ru` and its `ru` row from its columns, every season and film its
name under `ru`. No source is asked. Down: the columns keep the language they are in, the other one is lost.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0025"
down_revision: Union[str, Sequence[str], None] = "0024"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NAMED = ("seasons", "franchise_movies")


def upgrade() -> None:
    op.add_column("titles", sa.Column("language", sa.String(length=8), nullable=False, server_default="ru"))
    op.create_table(
        "title_texts",
        sa.Column("title_id", sa.Integer(), sa.ForeignKey("titles.id", ondelete="CASCADE"), primary_key=True, autoincrement=False),
        sa.Column("language", sa.String(length=8), primary_key=True),
        sa.Column("name", sa.String(length=500), nullable=True),
        sa.Column("overview", sa.Text(), nullable=True),
        sa.Column("genres", sa.JSON(), nullable=True),
        sa.Column("poster_path", sa.String(length=255), nullable=True),
    )
    op.execute(
        "INSERT INTO title_texts (title_id, language, name, overview, genres, poster_path) "
        "SELECT id, 'ru', name, NULLIF(overview, ''), NULLIF(genres, '[]'), NULLIF(poster_path, '') FROM titles"
    )
    for table in NAMED:
        op.add_column(table, sa.Column("names", sa.JSON(), nullable=False, server_default="{}"))
        op.execute(f"UPDATE {table} SET names = json_object('ru', name)")


def downgrade() -> None:
    for table in NAMED:
        op.drop_column(table, "names")
    op.drop_table("title_texts")
    op.drop_column("titles", "language")
