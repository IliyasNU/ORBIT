"""a second step of signing in, for those who want it

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-31 12:00:00
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_secret_enc TEXT")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_since TIMESTAMPTZ")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS totp_step INTEGER")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS recovery_codes JSONB NOT NULL DEFAULT '[]'")
    op.execute("ALTER TABLE users ALTER COLUMN recovery_codes DROP DEFAULT")


def downgrade() -> None:
    for name in ("recovery_codes", "totp_step", "totp_since", "totp_secret_enc"):
        op.drop_column("users", name)
