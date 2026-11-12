"""Migrations require a guarded externally owned transaction; no standalone URL."""

from alembic import context

from mediamark.db.models import Base

connection = context.config.attributes.get("connection")
if connection is None or context.is_offline_mode():
    raise RuntimeError("Use the guarded Database startup migration runner")
context.configure(connection=connection, target_metadata=Base.metadata, transactional_ddl=True)
with context.begin_transaction():
    context.run_migrations()
