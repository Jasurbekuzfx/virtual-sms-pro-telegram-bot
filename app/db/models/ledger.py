from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPkMixin
from app.db.enums import TransactionType, db_enum


class Transaction(UUIDPkMixin, CreatedAtMixin, Base):
    """Append-only wallet ledger.

    Invariants (enforced by the wallet service and verified by tests):
      * ``SUM(balance_delta)`` over a wallet == ``wallets.balance``
      * ``SUM(reserved_delta)`` over a wallet == ``wallets.reserved``
      * ``idempotency_key`` is globally unique, so retries never double-apply.
    """

    __tablename__ = "transactions"

    wallet_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("wallets.id", ondelete="RESTRICT"), nullable=False
    )
    type: Mapped[TransactionType] = mapped_column(
        db_enum(TransactionType, "transaction_type"), nullable=False
    )
    # Absolute amount of the operation (always positive).
    amount: Mapped[Decimal] = mapped_column(nullable=False)
    balance_delta: Mapped[Decimal] = mapped_column(nullable=False, server_default=text("0"))
    reserved_delta: Mapped[Decimal] = mapped_column(nullable=False, server_default=text("0"))
    balance_after: Mapped[Decimal] = mapped_column(nullable=False)
    reserved_after: Mapped[Decimal] = mapped_column(nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT")
    )
    refund_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refunds.id", ondelete="RESTRICT")
    )
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))

    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    meta: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("balance_after >= 0", name="balance_after_non_negative"),
        CheckConstraint("reserved_after >= 0", name="reserved_after_non_negative"),
        Index("ix_transactions_wallet_created", "wallet_id", text("created_at DESC")),
        Index(
            "ix_transactions_order_id", "order_id", postgresql_where=text("order_id IS NOT NULL")
        ),
        Index(
            "ix_transactions_payment_id",
            "payment_id",
            postgresql_where=text("payment_id IS NOT NULL"),
        ),
        Index("ix_transactions_type_created", "type", text("created_at DESC")),
    )
