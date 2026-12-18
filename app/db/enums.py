"""Enumerations stored in the database (as VARCHAR + CHECK constraint, not native PG enums,
so adding a value is a simple constraint change)."""

from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def db_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class Language(StrEnum):
    UZ = "uz"
    RU = "ru"
    EN = "en"


class UserRole(StrEnum):
    USER = "user"
    SUPPORT = "support"
    FINANCE = "finance"
    ADMIN = "admin"
    OWNER = "owner"


class TransactionType(StrEnum):
    DEPOSIT = "deposit"
    RESERVE = "reserve"
    RELEASE = "release"
    CAPTURE = "capture"
    REFUND = "refund"
    ADMIN_ADJUST = "admin_adjust"
    BONUS = "bonus"


class ProviderHealth(StrEnum):
    UNKNOWN = "unknown"
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    DOWN = "down"


class OrderStatus(StrEnum):
    CREATED = "created"
    FUNDS_RESERVED = "funds_reserved"
    PURCHASING = "purchasing"
    WAITING_SMS = "waiting_sms"
    SMS_RECEIVED = "sms_received"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    FAILED = "failed"
    REFUNDED = "refunded"


class PaymentStatus(StrEnum):
    PENDING = "pending"
    PAID = "paid"
    FAILED = "failed"
    EXPIRED = "expired"


class RefundStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    REJECTED = "rejected"


class PricingScope(StrEnum):
    GLOBAL = "global"
    PROVIDER = "provider"
    COUNTRY = "country"
    SERVICE = "service"
    COUNTRY_SERVICE = "country_service"
