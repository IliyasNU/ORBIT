"""the days of a series change places

When a series moves by a week, each of its changed days takes the place of the next one. Row by row that is not possible without two of them
being in the same place for a moment, so the rule that forbids it is checked at the end of the change.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-25 11:40:00
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

NAME = "uq_event_exceptions_event_id_original_start"


def upgrade() -> None:
    op.drop_constraint(NAME, "event_exceptions")
    op.create_unique_constraint(NAME, "event_exceptions", ["event_id", "original_start"], deferrable=True, initially="DEFERRED")


def downgrade() -> None:
    op.drop_constraint(NAME, "event_exceptions")
    op.create_unique_constraint(NAME, "event_exceptions", ["event_id", "original_start"])
