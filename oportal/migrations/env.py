"""Use the connection Portal opened, or open one for the alembic command."""

import asyncio

from alembic import context

from oportal.internal.db import async_engine
from oportal.models.stores import Store


def run(connection):
    # Open WebUI has its own alembic_version table, and both can share a database.
    context.configure(connection=connection, target_metadata=Store.metadata,
                      version_table="portal_alembic_version", render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_command():
    async with async_engine.begin() as connection:
        await connection.run_sync(run)
    await async_engine.dispose()


if connection := context.config.attributes.get("connection"):
    run(connection)
else:
    asyncio.run(run_command())
