"""Migrations apply cleanly up and down, and match the ORM models exactly."""

from __future__ import annotations

import asyncio

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

import app.db.models  # noqa: F401
from app.db.base import Base
from tests.conftest import TEST_DATABASE_URL, alembic_config, recreate_database

URL = str(
    make_url(TEST_DATABASE_URL)
    .set(database="vsms_test_migrations")
    .render_as_string(hide_password=False)
)


async def _tables(url: str) -> set[str]:
    eng = create_async_engine(url)
    async with eng.connect() as conn:
        rows = await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'"))
        result = {r[0] for r in rows}
    await eng.dispose()
    return result


async def _diff(url: str) -> list:
    eng = create_async_engine(url)
    async with eng.connect() as conn:
        diff = await conn.run_sync(
            lambda c: compare_metadata(
                MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata
            )
        )
    await eng.dispose()
    return diff


EXPECTED = {
    "users",
    "wallets",
    "transactions",
    "providers",
    "countries",
    "services",
    "provider_products",
    "orders",
    "sms_messages",
    "payments",
    "refunds",
    "pricing_rules",
    "admin_logs",
    "system_settings",
}


def test_upgrade_downgrade_upgrade():
    recreate_database(URL)
    cfg = alembic_config(URL)
    command.upgrade(cfg, "head")
    assert EXPECTED <= asyncio.run(_tables(URL))
    command.downgrade(cfg, "base")
    assert asyncio.run(_tables(URL)) == {"alembic_version"}
    command.upgrade(cfg, "head")
    assert asyncio.run(_diff(URL)) == []
