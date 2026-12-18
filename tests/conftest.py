"""Shared fixtures.

Integration tests run against a real PostgreSQL database (``TEST_DATABASE_URL``).
The test database is dropped and recreated once per run, migrated with Alembic,
and each test runs inside a transaction that is rolled back afterwards.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, create_async_engine

os.environ.setdefault("APP_ENV", "test")

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://vsms:vsms@127.0.0.1:5433/vsms_test"
)


def alembic_config(database_url: str) -> Config:
    cfg = Config("alembic.ini")
    cfg.attributes["database_url"] = database_url
    cfg.attributes["configure_logger"] = False
    return cfg


async def _recreate_database(url: str) -> None:
    target = make_url(url)
    admin = create_async_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{target.database}" WITH (FORCE)'))
        await conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    await admin.dispose()


def recreate_database(url: str) -> None:
    asyncio.run(_recreate_database(url))


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[str]:
    """Create a fresh test database and migrate it to head (sync: runs its own loop)."""
    try:
        recreate_database(TEST_DATABASE_URL)
    except (OSError, ConnectionError) as exc:  # pragma: no cover - environment issue
        pytest.skip(f"PostgreSQL not reachable at TEST_DATABASE_URL: {exc}")
    command.upgrade(alembic_config(TEST_DATABASE_URL), "head")
    yield TEST_DATABASE_URL


@pytest.fixture(scope="session")
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(migrated_database, pool_size=20, max_overflow=20)
    yield eng
    await eng.dispose()


@pytest.fixture
async def connection(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.connect() as conn:
        trans = await conn.begin()
        yield conn
        if trans.is_active:
            await trans.rollback()


@pytest.fixture
async def session(connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    """A session whose commits become SAVEPOINTs inside the per-test transaction."""
    sess = AsyncSession(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    yield sess
    await sess.close()
