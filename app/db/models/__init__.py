"""Import every model so ``Base.metadata`` is complete (used by Alembic)."""

from app.db.models.admin import AdminLog, SystemSetting
from app.db.models.catalog import Country, Provider, ProviderProduct, Service, flag_emoji
from app.db.models.ledger import Transaction
from app.db.models.orders import Order, Refund, SmsMessage
from app.db.models.payments import Payment
from app.db.models.pricing import PricingRule
from app.db.models.users import User, Wallet

__all__ = [
    "AdminLog",
    "Country",
    "Order",
    "Payment",
    "PricingRule",
    "Provider",
    "ProviderProduct",
    "Refund",
    "Service",
    "SmsMessage",
    "SystemSetting",
    "Transaction",
    "User",
    "Wallet",
    "flag_emoji",
]
