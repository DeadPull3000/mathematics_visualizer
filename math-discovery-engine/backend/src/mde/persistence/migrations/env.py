"""Alembic environment. mde.persistence.store runs the migrations and passes its connection in."""

from alembic import context

context.configure(connection=context.config.attributes["connection"], target_metadata=None)
with context.begin_transaction():
    context.run_migrations()
