import asyncio
from functools import wraps
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import AsyncAdaptedQueuePool

from ..env import DATA_DIR, DATABASE_URL, PERSIST

if DATABASE_URL.startswith("sqlite"):
    if PERSIST:
        (DATA_DIR / "app.db").touch(mode=0o600)
    # One connection avoids lock errors and keeps an in-memory database alive.
    options = {"poolclass": AsyncAdaptedQueuePool, "pool_size": 1, "max_overflow": 0}
else:
    # Prepared statements break behind connection poolers such as PgBouncer.
    options = {"pool_pre_ping": True, "connect_args": {"prepare_threshold": None}}

Base = declarative_base()
async_engine = create_async_engine(DATABASE_URL, hide_parameters=True, **options)
get_async_db = async_sessionmaker(async_engine, expire_on_commit=False)


async def run_migrations():
    def upgrade(connection):
        config = Config(Path(__file__).parent.parent / "alembic.ini")
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

    async with async_engine.begin() as connection:
        await connection.run_sync(upgrade)


def uninterrupted(method):
    """Finish database work even if the caller disconnects."""

    @wraps(method)
    async def call(*args, **kwargs):
        return await asyncio.shield(method(*args, **kwargs))

    return call
