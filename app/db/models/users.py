from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPkMixin
from app.db.enums import Language, UserRole, db_enum


class User(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    last_name: Mapped[str | None] = mapped_column(String(128))
    language: Mapped[Language] = mapped_column(
        db_enum(Language, "language"), nullable=False, server_default=Language.UZ.value
    )
    role: Mapped[UserRole] = mapped_column(
        db_enum(UserRole, "user_role"), nullable=False, server_default=UserRole.USER.value
    )
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    # Admin panel login (Argon2/bcrypt hash). NULL for ordinary bot users.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    referrer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    last_seen_at: Mapped[datetime | None]

    wallet: Mapped[Wallet | None] = relationship(back_populates="user", uselist=False)

    __table_args__ = (
        Index("ix_users_last_seen_at", "last_seen_at"),
        Index("ix_users_role", "role", postgresql_where=text("role <> 'user'")),
        Index("ix_users_referrer_id", "referrer_id"),
    )


class Wallet(UUIDPkMixin, TimestampMixin, Base):
    """One wallet per user.

    ``balance`` is the total money owned by the user, *including* ``reserved`` funds that
    are held for in-flight orders. Spendable amount is ``balance - reserved``.
    Every change must be written together with a row in ``transactions``.
    """

    __tablename__ = "wallets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), unique=True, nullable=False
    )
    balance: Mapped[Decimal] = mapped_column(nullable=False, server_default=text("0"))
    reserved: Mapped[Decimal] = mapped_column(nullable=False, server_default=text("0"))
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    # Incremented on every change; useful for optimistic checks and debugging.
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    user: Mapped[User] = relationship(back_populates="wallet")

    __table_args__ = (
        CheckConstraint("balance >= 0", name="balance_non_negative"),
        CheckConstraint("reserved >= 0", name="reserved_non_negative"),
        CheckConstraint("reserved <= balance", name="reserved_within_balance"),
    )

    @property
    def available(self) -> Decimal:
        return self.balance - self.reserved
