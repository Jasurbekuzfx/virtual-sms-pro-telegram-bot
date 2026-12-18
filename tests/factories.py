"""Minimal helpers to create valid rows in integration tests."""

from __future__ import annotations

import itertools
import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Country, Order, Provider, Service, User, Wallet

_tg = itertools.count(10_000_000)


async def make_user(session: AsyncSession, **kw) -> User:
    user = User(telegram_id=kw.pop("telegram_id", next(_tg)), **kw)
    session.add(user)
    await session.flush()
    return user


async def make_wallet(session: AsyncSession, user: User, balance: str = "0") -> Wallet:
    wallet = Wallet(user_id=user.id, balance=Decimal(balance), currency="UZS")
    session.add(wallet)
    await session.flush()
    return wallet


async def get_provider(session: AsyncSession, code: str = "fivesim") -> Provider:
    return (await session.execute(select(Provider).where(Provider.code == code))).scalar_one()


async def make_country(session: AsyncSession, iso2: str = "uz") -> Country:
    c = Country(iso2=iso2, name_uz="O'zbekiston", name_ru="Узбекистан", name_en="Uzbekistan")
    session.add(c)
    await session.flush()
    return c


async def make_service(session: AsyncSession, code: str = "telegram") -> Service:
    s = Service(code=code, name_uz="Telegram", name_ru="Telegram", name_en="Telegram")
    session.add(s)
    await session.flush()
    return s


async def make_order(session: AsyncSession, user: User, **kw) -> Order:
    provider = kw.pop("provider", None) or await get_provider(session)
    country = kw.pop("country", None) or await make_country(session, kw.pop("iso2", "kz"))
    service = kw.pop("service", None) or await make_service(session, kw.pop("service_code", "tg"))
    order = Order(
        user_id=user.id,
        provider_id=provider.id,
        country_id=country.id,
        service_id=service.id,
        sell_price=Decimal(kw.pop("sell_price", "5000")),
        currency="UZS",
        idempotency_key=kw.pop("idempotency_key", str(uuid.uuid4())),
        **kw,
    )
    session.add(order)
    await session.flush()
    return order
