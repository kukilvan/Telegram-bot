"""The old defaults of an existing base become stored values (spec 3.1 of stage 8.3): the country of the stores `il` and the work days Sunday to Thursday.

Until now they worked while nothing was stored; from now on the default comes from the time zone of the launch file. So a
base with a title or any setting gets each of the two that is not stored, and its owner sees no change; an empty base is a
new instance and gets nothing. Down: nothing, the values are ordinary settings and mean the same to the code before.

Revision ID: 0026
Revises: 0025
Create Date: 2027-01-02

"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0026"
down_revision: Union[str, Sequence[str], None] = "0025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_DEFAULTS = {"store_country": "il", "workdays": [6, 0, 1, 2, 3]}


def upgrade() -> None:
    connection = op.get_bind()
    stored = set(connection.scalars(sa.text("SELECT key FROM settings")))
    if not stored and connection.scalar(sa.text("SELECT 1 FROM titles LIMIT 1")) is None:
        return
    for key, value in OLD_DEFAULTS.items():
        if key not in stored:
            connection.execute(
                sa.text("INSERT INTO settings (key, value) VALUES (:key, :value)"), {"key": key, "value": json.dumps(value)}
            )


def downgrade() -> None:
    pass
