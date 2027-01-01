"""The schema from before migrations. IF NOT EXISTS: databases from that time already have it.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS explorations (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            domain TEXT NOT NULL,
            input_type TEXT NOT NULL,
            raw_data TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at REAL NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE explorations")
    op.execute("DROP TABLE sessions")
