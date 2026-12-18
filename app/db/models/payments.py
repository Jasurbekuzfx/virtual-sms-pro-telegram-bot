from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPkMixin
from app.db.enums import PaymentStatus, db_enum


class Payment(UUIDPkMixin, TimestampMixin, Base):
    """A top-up invoice. The wallet is credited only after server-side verification
    of the gateway's signed notification (never from a user-supplied screenshot)."""

    __tablename__ = "payments"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    gateway: Mapped[str] = mapped_column(String(32), nullable=False)
    gateway_payment_id: Mapped[str | None] = mapped_column(String(128))
    amount: Mapped[Decimal] = mapped_column(nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # Amount credited to the wallet (in wallet currency), set on verification.
    credited_amount: Mapped[Decimal | None]
    status: Mapped[PaymentStatus] = mapped_column(
        db_enum(PaymentStatus, "payment_status"),
        nullable=False,
        server_default=PaymentStatus.PENDING.value,
    )
    # Sanitized gateway payload (no card data, no secrets).
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    verified_at: Mapped[datetime | None]
    expires_at: Mapped[datetime | None]

    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        UniqueConstraint("gateway", "gateway_payment_id"),
        Index("ix_payments_user_created", "user_id", text("created_at DESC")),
        Index(
            "ix_payments_pending",
            "status",
            "expires_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )
