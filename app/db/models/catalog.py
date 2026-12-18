from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPkMixin
from app.db.enums import ProviderHealth, db_enum


def flag_emoji(iso2: str) -> str:
    """Derive a flag emoji from an ISO 3166-1 alpha-2 code (``uz`` -> 🇺🇿)."""
    iso2 = iso2.strip().upper()
    if len(iso2) != 2 or not iso2.isascii() or not iso2.isalpha():
        return "🏳️"
    return "".join(chr(0x1F1E6 + ord(ch) - ord("A")) for ch in iso2)


class Provider(UUIDPkMixin, TimestampMixin, Base):
    """An upstream SMS provider. API keys are NOT stored here; they come from env."""

    __tablename__ = "providers"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    # Lower number = preferred when prices are equal.
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("100"))
    health_status: Mapped[ProviderHealth] = mapped_column(
        db_enum(ProviderHealth, "provider_health"),
        nullable=False,
        server_default=ProviderHealth.UNKNOWN.value,
    )
    last_health_at: Mapped[datetime | None]
    last_error: Mapped[str | None] = mapped_column(Text)
    balance_cached: Mapped[Decimal | None]
    balance_currency: Mapped[str | None] = mapped_column(String(3))
    # Non-secret settings (e.g. default operator, request limits).
    settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Country(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "countries"

    iso2: Mapped[str] = mapped_column(String(2), unique=True, nullable=False)
    name_uz: Mapped[str] = mapped_column(String(128), nullable=False)
    name_ru: Mapped[str] = mapped_column(String(128), nullable=False)
    name_en: Mapped[str] = mapped_column(String(128), nullable=False)
    phone_prefix: Mapped[str | None] = mapped_column(String(8))
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1000"))

    __table_args__ = (Index("ix_countries_enabled_sort", "is_enabled", "sort_order"),)

    @property
    def flag(self) -> str:
        return flag_emoji(self.iso2)

    def name_for(self, language: str) -> str:
        return getattr(self, f"name_{language}", None) or self.name_en


class Service(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "services"

    # Canonical code shared across providers, e.g. "telegram", "whatsapp".
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name_uz: Mapped[str] = mapped_column(String(128), nullable=False)
    name_ru: Mapped[str] = mapped_column(String(128), nullable=False)
    name_en: Mapped[str] = mapped_column(String(128), nullable=False)
    icon: Mapped[str | None] = mapped_column(String(16))
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1000"))

    __table_args__ = (Index("ix_services_enabled_sort", "is_enabled", "sort_order"),)

    def name_for(self, language: str) -> str:
        return getattr(self, f"name_{language}", None) or self.name_en


class ProviderProduct(UUIDPkMixin, TimestampMixin, Base):
    """A purchasable offer: (provider, country, service, operator) with current cost/stock.

    Refreshed by the catalog sync job from provider APIs. Never hand-entered prices.
    """

    __tablename__ = "provider_products"

    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("providers.id", ondelete="CASCADE"), nullable=False
    )
    country_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("countries.id", ondelete="CASCADE"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False
    )
    provider_country_code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_service_code: Mapped[str] = mapped_column(String(64), nullable=False)
    operator: Mapped[str] = mapped_column(String(64), nullable=False, server_default="any")
    cost: Mapped[Decimal] = mapped_column(nullable=False)
    cost_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    available_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    synced_at: Mapped[datetime | None]

    provider: Mapped[Provider] = relationship()
    country: Mapped[Country] = relationship()
    service: Mapped[Service] = relationship()

    __table_args__ = (
        UniqueConstraint("provider_id", "country_id", "service_id", "operator"),
        Index(
            "ix_provider_products_lookup",
            "country_id",
            "service_id",
            postgresql_where=text("is_active AND available_count > 0"),
        ),
        Index("ix_provider_products_provider_id", "provider_id"),
    )
