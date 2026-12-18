from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPkMixin
from app.db.enums import OrderStatus, RefundStatus, db_enum
from app.domain.order_status import ACTIVE_STATUSES


class Order(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "orders"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("providers.id", ondelete="RESTRICT"), nullable=False
    )
    provider_product_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("provider_products.id", ondelete="SET NULL")
    )
    country_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="RESTRICT"), nullable=False
    )
    operator: Mapped[str | None] = mapped_column(String(64))

    provider_order_id: Mapped[str | None] = mapped_column(String(128))
    phone_number: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[OrderStatus] = mapped_column(
        db_enum(OrderStatus, "order_status"),
        nullable=False,
        server_default=OrderStatus.CREATED.value,
    )

    sell_price: Mapped[Decimal] = mapped_column(nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    provider_cost: Mapped[Decimal | None]
    cost_currency: Mapped[str | None] = mapped_column(String(3))

    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)

    expires_at: Mapped[datetime | None]
    sms_received_at: Mapped[datetime | None]
    finalized_at: Mapped[datetime | None]
    last_polled_at: Mapped[datetime | None]
    cancel_reason: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    sms_messages: Mapped[list[SmsMessage]] = relationship(
        back_populates="order", order_by="SmsMessage.received_at"
    )

    __table_args__ = (
        CheckConstraint("sell_price > 0", name="sell_price_positive"),
        UniqueConstraint("provider_id", "provider_order_id"),
        Index("ix_orders_user_created", "user_id", text("created_at DESC")),
        Index(
            "ix_orders_active_status",
            "status",
            "expires_at",
            postgresql_where=text(
                "status IN (" + ", ".join(f"'{s.value}'" for s in sorted(ACTIVE_STATUSES)) + ")"
            ),
        ),
        Index("ix_orders_created_at", "created_at"),
    )


class SmsMessage(UUIDPkMixin, CreatedAtMixin, Base):
    """An SMS received for an order. Code and text are encrypted at rest."""

    __tablename__ = "sms_messages"

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    provider_message_id: Mapped[str | None] = mapped_column(String(128))
    sender: Mapped[str | None] = mapped_column(String(64))
    code_encrypted: Mapped[str | None] = mapped_column(Text)
    text_encrypted: Mapped[str | None] = mapped_column(Text)
    # SHA-256 of the plaintext SMS, used to de-duplicate when the provider gives no id.
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(nullable=False)
    delivered_to_user_at: Mapped[datetime | None]

    order: Mapped[Order] = relationship(back_populates="sms_messages")

    __table_args__ = (
        UniqueConstraint("order_id", "content_hash"),
        Index("ix_sms_messages_order_id", "order_id"),
    )


class Refund(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "refunds"

    # At most one refund per order.
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[RefundStatus] = mapped_column(
        db_enum(RefundStatus, "refund_status"),
        nullable=False,
        server_default=RefundStatus.PENDING.value,
    )
    is_automatic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    initiated_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    provider_refund_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    note: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None]

    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        Index("ix_refunds_status_created", "status", text("created_at DESC")),
        Index("ix_refunds_user_id", "user_id"),
    )
