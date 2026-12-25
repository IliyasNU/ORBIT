"""columns that were added before the first release

For a day new columns went straight into the first migration. A server that was installed on that day has some of them already, so each one
is added only where it is missing.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-25 07:30:00
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE courses ADD COLUMN IF NOT EXISTS short_name VARCHAR(40) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE courses ALTER COLUMN short_name DROP DEFAULT")
    op.execute("ALTER TABLE tasks ADD COLUMN IF NOT EXISTS \"window\" VARCHAR(10) NOT NULL DEFAULT 'any'")
    op.execute('ALTER TABLE tasks ALTER COLUMN "window" DROP DEFAULT')
    op.execute("ALTER TABLE event_exceptions ADD COLUMN IF NOT EXISTS notes TEXT")
    op.execute(
        "ALTER TABLE push_subscriptions ADD COLUMN IF NOT EXISTS session_id UUID "
        "CONSTRAINT fk_push_subscriptions_session_id REFERENCES login_sessions (id) ON DELETE CASCADE"
    )
    # Which login a device belongs to was not written down. The one that was used last is the best guess, and without any login there is
    # nobody left to notify.
    op.execute(
        "UPDATE push_subscriptions p SET session_id = ("
        "SELECT s.id FROM login_sessions s WHERE s.user_id = p.user_id ORDER BY s.last_used_at DESC LIMIT 1"
        ") WHERE p.session_id IS NULL"
    )
    op.execute("DELETE FROM push_subscriptions WHERE session_id IS NULL")
    op.execute("ALTER TABLE push_subscriptions ALTER COLUMN session_id SET NOT NULL")
    op.execute("CREATE INDEX IF NOT EXISTS ix_push_subscriptions_session_id ON push_subscriptions (session_id)")


def downgrade() -> None:
    op.drop_column("push_subscriptions", "session_id")
    op.drop_column("event_exceptions", "notes")
    op.drop_column("tasks", "window")
    op.drop_column("courses", "short_name")
