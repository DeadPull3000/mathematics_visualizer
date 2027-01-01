"""Explorations keep the request that made them; sessions have an owner; indexes.

Older explorations keep request_json NULL: the web app recorded the wrong input for them (the graph
formula, whatever the domain), so they cannot be replayed. Their old columns are left as they were.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE sessions ADD COLUMN owner TEXT")
    for column in ("label TEXT NOT NULL DEFAULT ''", "request_json TEXT", "domain_version TEXT", "mathcore_version TEXT"):
        op.execute(f"ALTER TABLE explorations ADD COLUMN {column}")
    op.execute("CREATE INDEX ix_explorations_session ON explorations (session_id, created_at)")
    op.execute("CREATE INDEX ix_sessions_owner ON sessions (owner, updated_at)")


def downgrade() -> None:
    op.execute("DROP INDEX ix_sessions_owner")
    op.execute("DROP INDEX ix_explorations_session")
    for column in ("mathcore_version", "domain_version", "request_json", "label"):
        op.execute(f"ALTER TABLE explorations DROP COLUMN {column}")
    op.execute("ALTER TABLE sessions DROP COLUMN owner")
