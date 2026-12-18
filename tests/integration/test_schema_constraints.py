"""Database-level guarantees that protect money and data integrity."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db.enums import PricingScope, TransactionType
from app.db.models import PricingRule, Refund, SmsMessage, SystemSetting, Transaction, User
from tests.factories import (
    get_provider,
    make_country,
    make_order,
    make_service,
    make_user,
    make_wallet,
)


async def expect_integrity_error(session, fn):
    with pytest.raises((IntegrityError, DBAPIError)):
        async with session.begin_nested():
            await fn()


async def test_seed_data_present(session):
    codes = (await session.execute(text("SELECT code FROM providers ORDER BY priority"))).scalars()
    assert list(codes) == ["fivesim", "onlinesim"]
    ttl = await session.scalar(
        select(SystemSetting.value).where(SystemSetting.key == "order_ttl_minutes")
    )
    assert ttl == 20
    assert (
        await session.scalar(select(SystemSetting.value).where(SystemSetting.key == "fx_rates"))
        == {}
    )


async def test_uuid_and_defaults(session):
    user = await make_user(session)
    await session.refresh(user)
    assert isinstance(user.id, uuid.UUID)
    assert user.language == "uz"
    assert user.role == "user"
    assert user.is_blocked is False


async def test_duplicate_telegram_id_rejected(session):
    await make_user(session, telegram_id=555)
    await expect_integrity_error(session, lambda: make_user(session, telegram_id=555))


async def test_wallet_cannot_go_negative(session):
    wallet = await make_wallet(session, await make_user(session), "100")

    async def overdraw():
        await session.execute(
            text("UPDATE wallets SET balance = -1 WHERE id = :id"), {"id": wallet.id}
        )

    await expect_integrity_error(session, overdraw)


async def test_reserved_cannot_exceed_balance(session):
    wallet = await make_wallet(session, await make_user(session), "100")

    async def over_reserve():
        await session.execute(
            text("UPDATE wallets SET reserved = 101 WHERE id = :id"), {"id": wallet.id}
        )

    await expect_integrity_error(session, over_reserve)


async def test_one_wallet_per_user(session):
    user = await make_user(session)
    await make_wallet(session, user)
    await expect_integrity_error(session, lambda: make_wallet(session, user))


async def test_transaction_idempotency_key_unique(session):
    wallet = await make_wallet(session, await make_user(session))

    def txn():
        return Transaction(
            wallet_id=wallet.id,
            type=TransactionType.DEPOSIT,
            amount=Decimal("10"),
            balance_delta=Decimal("10"),
            balance_after=Decimal("10"),
            reserved_after=Decimal("0"),
            currency="UZS",
            idempotency_key="pay:abc",
        )

    session.add(txn())
    await session.flush()

    async def dup():
        session.add(txn())
        await session.flush()

    await expect_integrity_error(session, dup)


async def test_order_idempotency_key_unique(session):
    user = await make_user(session)
    country, service = await make_country(session), await make_service(session)
    await make_order(session, user, country=country, service=service, idempotency_key="buy:1")
    await expect_integrity_error(
        session,
        lambda: make_order(
            session, user, country=country, service=service, idempotency_key="buy:1"
        ),
    )


async def test_provider_order_id_unique_per_provider(session):
    user = await make_user(session)
    country, service = await make_country(session), await make_service(session)
    await make_order(session, user, country=country, service=service, provider_order_id="P-1")
    await expect_integrity_error(
        session,
        lambda: make_order(
            session, user, country=country, service=service, provider_order_id="P-1"
        ),
    )
    other = await get_provider(session, "onlinesim")
    await make_order(
        session, user, country=country, service=service, provider=other, provider_order_id="P-1"
    )


async def test_one_refund_per_order(session):
    user = await make_user(session)
    order = await make_order(session, user)

    async def refund():
        session.add(
            Refund(
                order_id=order.id,
                user_id=user.id,
                amount=Decimal("5000"),
                currency="UZS",
                reason="expired",
            )
        )
        await session.flush()

    await refund()
    await expect_integrity_error(session, refund)


async def test_sms_deduplicated(session):
    order = await make_order(session, await make_user(session))

    async def add_sms():
        session.add(SmsMessage(order_id=order.id, content_hash="h" * 64, received_at=func.now()))
        await session.flush()

    await add_sms()
    await expect_integrity_error(session, add_sms)


async def test_invalid_enum_rejected_by_db(session):
    user = await make_user(session)

    async def bad():
        await session.execute(
            text("UPDATE users SET role = 'superuser' WHERE id = :id"), {"id": user.id}
        )

    await expect_integrity_error(session, bad)


async def test_pricing_scope_targets_enforced(session):
    country = await make_country(session)

    async def bad_global():
        session.add(PricingRule(scope=PricingScope.GLOBAL, country_id=country.id))
        await session.flush()

    async def bad_country():
        session.add(PricingRule(scope=PricingScope.COUNTRY))
        await session.flush()

    await expect_integrity_error(session, bad_global)
    await expect_integrity_error(session, bad_country)


async def test_single_global_pricing_rule(session):
    session.add(PricingRule(scope=PricingScope.GLOBAL, percent_markup=Decimal("20")))
    await session.flush()

    async def second_global():
        session.add(PricingRule(scope=PricingScope.GLOBAL, percent_markup=Decimal("30")))
        await session.flush()

    await expect_integrity_error(session, second_global)


async def test_rollback_isolation(session):
    """Each test starts clean: no users leak between tests."""
    assert await session.scalar(select(func.count()).select_from(User)) == 0
