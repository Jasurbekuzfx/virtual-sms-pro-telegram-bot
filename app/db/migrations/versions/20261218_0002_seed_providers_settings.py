"""Seed provider rows and default runtime settings.

Provider API keys are NOT stored here (they come from the environment).
Business values that must be decided by the operator (FX rates, markups) are
deliberately left empty so nothing is sold until an admin configures them.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROVIDERS = [
    {"code": "fivesim", "name": "5SIM", "priority": 10},
    {"code": "onlinesim", "name": "OnlineSim", "priority": 20},
]

SETTINGS = [
    (
        "order_ttl_minutes",
        20,
        "Minutes to wait for an SMS before the order expires and is refunded.",
    ),
    ("sms_poll_interval_seconds", 5, "How often the worker polls providers for new SMS."),
    (
        "fx_rates",
        {},
        "Rates to convert provider cost currencies into the wallet currency, "
        'e.g. {"RUB": 140.5, "USD": 12800}. A product whose currency has no rate is not sold.',
    ),
    (
        "price_rounding_step",
        None,
        "Round final prices UP to this step (e.g. 100 for UZS). Null = currency default.",
    ),
    ("purchase_rate_limit_per_minute", 5, "Maximum purchase attempts per user per minute."),
    ("maintenance_mode", False, "When true, the bot rejects new purchases and top-ups."),
]


def upgrade() -> None:
    providers = sa.table(
        "providers",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("priority", sa.Integer),
    )
    op.bulk_insert(providers, PROVIDERS)

    settings = sa.table(
        "system_settings",
        sa.column("key", sa.String),
        sa.column("value", JSONB),
        sa.column("description", sa.Text),
    )
    op.bulk_insert(
        settings,
        [{"key": k, "value": v, "description": d} for k, v, d in SETTINGS],
    )


def downgrade() -> None:
    keys = [k for k, _, _ in SETTINGS]
    codes = [p["code"] for p in PROVIDERS]
    op.execute(sa.text("DELETE FROM system_settings WHERE key = ANY(:keys)").bindparams(keys=keys))
    op.execute(sa.text("DELETE FROM providers WHERE code = ANY(:codes)").bindparams(codes=codes))
