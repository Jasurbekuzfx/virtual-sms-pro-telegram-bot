from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPkMixin
from app.db.enums import PricingScope, db_enum

# Which target columns must be set for each scope. Others must be NULL.
_SCOPE_CHECK = """
(scope = 'global' AND country_id IS NULL AND service_id IS NULL AND provider_id IS NULL)
OR (scope = 'provider' AND provider_id IS NOT NULL AND country_id IS NULL AND service_id IS NULL)
OR (scope = 'country' AND country_id IS NOT NULL AND service_id IS NULL AND provider_id IS NULL)
OR (scope = 'service' AND service_id IS NOT NULL AND country_id IS NULL AND provider_id IS NULL)
OR (scope = 'country_service' AND country_id IS NOT NULL AND service_id IS NOT NULL
    AND provider_id IS NULL)
"""


class PricingRule(UUIDPkMixin, TimestampMixin, Base):
    """Markup rule. The most specific active rule wins:
    country_service > service > country > provider > global."""

    __tablename__ = "pricing_rules"

    name: Mapped[str | None] = mapped_column(String(128))
    scope: Mapped[PricingScope] = mapped_column(
        db_enum(PricingScope, "pricing_scope"), nullable=False
    )
    country_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("countries.id", ondelete="CASCADE")
    )
    service_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE")
    )
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("providers.id", ondelete="CASCADE")
    )
    percent_markup: Mapped[Decimal] = mapped_column(
        Numeric(7, 3), nullable=False, server_default=text("0")
    )
    fixed_markup: Mapped[Decimal] = mapped_column(nullable=False, server_default=text("0"))
    min_price: Mapped[Decimal | None]
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    __table_args__ = (
        CheckConstraint(_SCOPE_CHECK, name="scope_targets"),
        CheckConstraint("percent_markup >= -100", name="percent_markup_range"),
        CheckConstraint("min_price IS NULL OR min_price >= 0", name="min_price_non_negative"),
        # One rule per target; NULLs compare equal (PostgreSQL 15+).
        UniqueConstraint(
            "scope",
            "country_id",
            "service_id",
            "provider_id",
            name="uq_pricing_rules_target",
            postgresql_nulls_not_distinct=True,
        ),
    )
