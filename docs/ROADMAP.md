# VIRTUAL SMS PRO — Environment Audit & Implementation Roadmap

_Prepared 2026-12-18. Status: Phases 0–2 complete (audit, skeleton, database layer)._

---

## 1. Environment audit

| Item | Finding | Impact |
|---|---|---|
| Project directory | `/home/user` was **empty**: no code, no git repo, no remote | Greenfield build. Project lives in `/home/user/virtual-sms-pro`. A GitHub repo is needed before anything can be pushed. |
| Python | 3.12.3 and 3.13.18; `uv` 0.11, `poetry` 2.4 | Target **Python 3.12** (matches the spec and the Docker base image). Use `uv` for locking. |
| PostgreSQL | Client + server binaries 16.15. Local throwaway cluster started on port 5433 for tests | Real-Postgres integration tests are possible here. Concurrency and row-lock tests need real PG, not SQLite. |
| Redis | 7.0.15, started locally on 6379 | FSM storage, rate limiting and locks can be tested for real. |
| Docker | CLI 29.9 + Compose v5.7, but **no daemon** | `docker compose build/up` can't be verified in this container. Compose files are written and statically validated (`docker compose config`). The real `up` happens on the target server. |
| Nginx | Not installed | Config ships in a container and is tested on the server. |
| Node | v22 | Available for building the admin SPA assets if needed. |
| Network | PyPI reachable. **5sim.net, onlinesim.io, api.telegram.org now allowed** (added 2026-12-18). Both doc sites are JS apps whose content loads from CDN hosts that are still blocked | Development uses mock providers (required by the spec anyway). Confirmed endpoints are marked ✅; the rest are marked "verify" and are checked in Phase 3 against live responses (read-only calls only). |
| Resources | 4 CPU, 15 GiB RAM, 60 GiB free disk | Sufficient. |

---

## 2. Decisions needed from you (blocking only for Phase 8)

1. **Payment gateway(s).** The wallet needs a provider that **confirms payment server-to-server** (webhook with signature verification). Screenshots are never accepted, as the spec says. Realistic options for an Uzbek audience:
   - **Click** and/or **Payme** (UZS, merchant contract required)
   - **Telegram Stars** (native, no merchant contract; payout rules apply)
   - **CryptoBot / Crypto Pay API** (USDT/TON, simple webhook)
   - Manual admin top-up stays available as an audited admin action, not as a payment method.
2. **Wallet currency.** Proposal: the wallet is held in **UZS**. Provider prices (5SIM in RUB, OnlineSim in RUB/USD, per the docs to verify) are converted with an admin-set FX rate plus the markup. Alternative: hold the wallet in USD.
3. **Domain** for HTTPS (admin panel and payment webhooks), plus the server (VPS) you will deploy to.
4. **Bot token** and provider API keys go in `.env` on the server only, never in the repo or chat.

Until (1) is decided, Phases 1–7 proceed with a pluggable `PaymentGateway` interface, a **mock gateway** for tests, and admin manual top-up.

---

## 3. Architecture

```
  Telegram ──HTTPS──► nginx (TLS) ◄──HTTPS── Admin browser / payment webhooks
                        │                         │
                 ┌──────▼──────┐           ┌──────▼──────────┐
                 │ bot         │           │ api (FastAPI)   │
                 │ aiogram 3   │           │ admin + webhooks│
                 └──────┬──────┘           └──────┬──────────┘
                        │ services layer (shared Python package)  │
                 ┌──────▼──────────────────────────────▼──────┐
                 │ core: wallet · orders · pricing · providers │
                 └──────┬───────────────┬───────────────┬──────┘
                   PostgreSQL         Redis        worker (APScheduler)
                                                  SMS polling · expiry ·
                                                  refunds · health · backups
                        │
             ProviderRegistry ──► FiveSimAdapter / OnlineSimAdapter / MockAdapter
```

**Services (Docker Compose):** `postgres`, `redis`, `bot`, `api` (FastAPI admin + payment webhooks), `worker`, `nginx` (TLS via certbot), `backup`.

**Core principle:** the bot and the admin API contain **no business logic**. Both call the same service layer (`app/services/*`), so every button and admin action goes through one tested code path.

### Project layout

```
virtual-sms-pro/
├── app/
│   ├── core/            config (pydantic-settings), logging (SMS-code redaction), security, crypto
│   ├── db/              engine, session, base, models/, migrations (Alembic)
│   ├── providers/       base.py (interface + DTOs + errors), fivesim.py, onlinesim.py, mock.py, registry.py, selector.py
│   ├── services/        wallet.py, orders.py, pricing.py, catalog.py, payments.py, refunds.py, broadcast.py, audit.py
│   ├── payments/        base.py, mock.py, <gateway>.py
│   ├── bot/             main.py, handlers/, keyboards/, middlewares/ (i18n, throttling, user), locales/{uz,ru,en}
│   ├── api/             main.py, routers/ (auth, dashboard, users, orders, transactions, providers, catalog, pricing, refunds, broadcast, settings, webhooks), deps (RBAC)
│   ├── worker/          main.py, jobs/ (sms_poll, expire_orders, auto_refund, provider_health, catalog_sync, backup)
│   └── admin_ui/        static SPA (dark navy theme, charts)
├── tests/               unit/, integration/ (real PG + Redis), concurrency/
├── deploy/              nginx/, certbot/, backup/
├── docker-compose.yml, docker-compose.prod.yml, Dockerfile, .env.example, pyproject.toml, uv.lock
└── docs/                ROADMAP.md, ARCHITECTURE.md, DEPLOYMENT.md, PROVIDERS.md
```

---

## 4. Database design (PostgreSQL, UUID PKs, SQLAlchemy 2.0 async + Alembic)

All money is stored as `NUMERIC(18,4)` in the wallet currency. Provider costs keep their **original currency and amount** for expense reporting. All timestamps are `timestamptz`.

| Table | Key columns | Constraints / indexes |
|---|---|---|
| `users` | id, telegram_id (bigint), username, first_name, language (`uz`/`ru`/`en`), role (`user`/`support`/`finance`/`admin`/`owner`), is_blocked, referrer_id, last_seen_at | UNIQUE(telegram_id); idx(last_seen_at) |
| `wallets` | id, user_id, balance, reserved, currency, version | UNIQUE(user_id); CHECK(balance ≥ 0, reserved ≥ 0, reserved ≤ balance) |
| `transactions` | id, wallet_id, type (`deposit`/`reserve`/`release`/`capture`/`refund`/`admin_adjust`/`bonus`), amount, balance_after, reserved_after, order_id?, payment_id?, refund_id?, admin_id?, **idempotency_key**, meta jsonb | UNIQUE(idempotency_key); idx(wallet_id, created_at DESC) — append-only ledger |
| `providers` | id, code (`fivesim`/`onlinesim`), name, is_enabled, priority, health_status, last_health_at, last_error, balance_cached, settings jsonb (non-secret) | UNIQUE(code). **API keys are NOT stored here**; they come from env. |
| `countries` | id, iso2, name_uz/ru/en, flag_emoji, is_enabled, sort_order | UNIQUE(iso2) |
| `services` | id, code (canonical, e.g. `telegram`), name_uz/ru/en, icon, is_enabled, sort_order | UNIQUE(code) |
| `provider_products` | id, provider_id, country_id, service_id, provider_country_code, provider_service_code, operator, cost, cost_currency, available_count, is_active, synced_at | UNIQUE(provider_id, country_id, service_id, operator); idx(country_id, service_id, is_active) |
| `orders` | id, user_id, provider_id, provider_product_id, provider_order_id, phone_number, status, sell_price, provider_cost, cost_currency, **idempotency_key**, expires_at, sms_received_at, finalized_at, cancel_reason | UNIQUE(idempotency_key); UNIQUE(provider_id, provider_order_id); idx(user_id, created_at DESC); partial idx(status) WHERE status IN active states |
| `sms_messages` | id, order_id, sender, **code_encrypted**, **text_encrypted**, received_at, provider_message_id | UNIQUE(order_id, provider_message_id) — codes encrypted at rest (Fernet/AES-GCM, key in env) |
| `payments` | id, user_id, gateway, gateway_payment_id, amount, currency, status (`pending`/`paid`/`failed`/`expired`), raw_payload jsonb (sanitized), verified_at | UNIQUE(gateway, gateway_payment_id) — the webhook is idempotent |
| `refunds` | id, order_id, amount, reason, status (`pending`/`completed`/`rejected`), initiated_by (`system`/admin_id), provider_refund_confirmed | UNIQUE(order_id) — at most one refund per order |
| `pricing_rules` | id, scope (`global`/`country`/`service`/`country_service`/`provider`), country_id?, service_id?, provider_id?, percent_markup, fixed_markup, min_price, is_active, priority | idx(scope, country_id, service_id) |
| `admin_logs` | id, admin_id, action, entity_type, entity_id, before jsonb, after jsonb, ip, created_at | idx(admin_id, created_at); idx(entity_type, entity_id) |
| `system_settings` | key (PK), value jsonb, updated_by, updated_at | FX rates, order TTL, polling interval, bonus config, maintenance flag |

**Order state machine** (the only allowed transitions, enforced in `services/orders.py`):

```
CREATED ─► FUNDS_RESERVED ─► PURCHASING ─► WAITING_SMS ─► SMS_RECEIVED ─► COMPLETED
                │                 │             │
                ▼                 ▼             ├─► CANCELLED (user/admin, provider-eligible) ─► REFUNDED
             FAILED ◄──────── PURCHASE_FAILED   └─► EXPIRED (no SMS by TTL) ─► REFUNDED
               (funds released)
```

Status **labels** shown to users come from i18n files keyed by status, so no strings are hardcoded in handlers. Provider status codes are mapped to internal statuses inside each adapter.

---

## 5. Provider integration

### 5.1 Common interface (`app/providers/base.py`)

```python
class SmsProvider(Protocol):
    code: str
    async def get_balance(self) -> Money
    async def list_countries(self) -> list[ProviderCountry]
    async def list_services(self, country: str) -> list[ProviderService]
    async def get_prices(self, country: str | None, service: str | None) -> list[ProviderOffer]   # cost + available count
    async def buy_number(self, country: str, service: str, operator: str | None) -> PurchasedNumber
    async def get_status(self, provider_order_id: str) -> OrderStatusResult                       # internal status + SMS list
    async def finish(self, provider_order_id: str) -> None
    async def cancel(self, provider_order_id: str) -> CancelResult                                # refunded by provider? y/n
    def map_country(...) / map_service(...)                                                       # canonical <-> provider codes
```

Typed error hierarchy: `ProviderAuthError`, `NoNumbersAvailable`, `InsufficientProviderBalance`, `ProviderRateLimited`, `ProviderUnavailable` (retryable), `OrderNotCancellable`, `ProviderBadResponse`. Every adapter uses one shared `httpx.AsyncClient` with timeouts and **tenacity retries only on idempotent reads and transport errors**. `buy_number` is **never blindly retried**, because a retry could buy twice.

### 5.2 5SIM (✅ = confirmed live 2026-12-18; others from prior knowledge, verify in Phase 3)
- ✅ `GET /v1/guest/countries` responds without auth. Shape: `{"<country>": {"iso": {"af":1}, "prefix": {"+93":1}, "text_en", "text_ru", "<operator>": {"activation":1}}}`. Country flags are derived from `iso`, not hardcoded.
- Base `https://5sim.net/v1`, header `Authorization: Bearer <JWT>`.
- Guest: `/guest/countries`, `/guest/products/{country}/{operator}`, `/guest/prices?country=&product=`.
- User: `/user/profile`, `/user/buy/activation/{country}/{operator}/{product}`, `/user/check/{id}`, `/user/finish/{id}`, `/user/cancel/{id}`, `/user/ban/{id}`.
- Statuses: `PENDING`, `RECEIVED`, `CANCELED`, `TIMEOUT`, `FINISHED`, `BANNED`.
- Error bodies are plain strings (for example "no free phones" or "not enough user balance"); the exact strings are to be verified.

### 5.3 OnlineSim (✅ = confirmed from the official docs page 2026-12-18)
- ✅ Base `https://onlinesim.io/api/<method>.php`, auth via `apikey` query parameter (for example `GET /api/getBalance.php?apikey=…`).
- ✅ The docs list three APIs: **Onlinesim API v1.1** (used here), Reseller API, and an sms-activate-compatible Alternative API.
- `getBalance`, `getNumbersStats` (prices and counts per country/service), `getNum` (returns `tzid`), `getState` (`TZ_NUM_WAIT`, `TZ_NUM_ANSWER`, `TZ_OVER_OK`, `TZ_OVER_EMPTY`, …), `setOperationOk`, `setOperationRevise`.
- Cancel/refund semantics are to be confirmed (whether an unused number is auto-refunded on timeout).

### 5.4 Mock provider
A deterministic, configurable in-memory and Redis-backed provider. It can simulate success, no numbers, delayed SMS, never-arriving SMS, cancel refused, 5xx, timeouts and auth failure. It is used by all tests and by `PROVIDER_MODE=mock` for local runs. **No real money is spent in tests**: the real adapters are tested only against recorded fixtures via `respx`.

### 5.5 Automatic provider selection
`selector.py` ranks offers for (country, service) by: enabled and healthy → `available_count > 0` → **final sell price** (after the pricing engine) → admin provider priority → recent success rate (Redis rolling window). If the purchase fails with `NoNumbersAvailable` or `ProviderUnavailable`, the system falls through to the next offer **only if** the user-confirmed price is ≥ the next offer's price. Otherwise it asks the user to re-confirm.

---

## 6. Money safety: wallet, idempotency, concurrency

1. **Ledger-first wallet.** Every balance change is one row in `transactions`, with `balance_after` and `reserved_after` written in the **same DB transaction** as the `wallets` update. The wallet row is locked with `SELECT … FOR UPDATE`.
2. **Purchase flow** (each step is atomic and recoverable):
   - The confirm button carries a signed callback containing `offer_id + price + nonce`. The nonce becomes the order's `idempotency_key`, so a double-tap or replay returns the existing order instead of creating a new one.
   - A Redis lock per user (`lock:buy:{user_id}`) serializes purchase attempts, and the DB unique constraint is the final guard.
   - The system reserves funds (`reserve` txn), then calls the provider.
   - On success: status becomes WAITING_SMS. On a definite failure: `release` txn and status FAILED.
   - On an **ambiguous** failure (timeout during buy): the order is marked `PURCHASING`, and the reconciliation job queries the provider's order list before releasing funds.
   - On the first SMS: `capture` txn (reserved → spent). On cancel/expiry: provider cancel, then `refund`/`release` txn, plus a `refunds` row.
3. **Payments:** the webhook signature is verified, the payment is looked up by `(gateway, gateway_payment_id)` UNIQUE, and the amount is checked against the invoice. The wallet is credited once, through a `deposit` txn with idempotency key `pay:{id}`.
4. **Admin balance adjustment:** requires the `finance` role or higher, a mandatory reason, an `admin_adjust` txn and an `admin_logs` entry with before/after.

---

## 7. Pricing engine

`final = max(min_price, round_up(cost × fx × (1 + percent/100) + fixed))`

Rule resolution picks the most specific active rule: `country_service` > `service` > `country` > `provider` > `global`. FX rates, rounding step and the global default live in `system_settings`. The price shown on the confirm card is **the exact price charged**; it is signed into the callback. If the provider cost changes before purchase, the user is asked to re-confirm.

---

## 8. Telegram bot (aiogram 3)

- **Languages:** uz (default), ru, en, via Fluent/gettext files. Language is picked at `/start` and changeable in settings.
- **Main menu (reply keyboard):** 📱 Raqam sotib olish · 💰 Balansim · 📋 Buyurtmalarim · 💳 Hisobni to'ldirish · 🎁 Bonuslar · 📞 Yordam.
- **Buy flow (inline):** country list (flag + name, paginated, search by text) → service list for that country (only services with live stock) → offer card (price, stock, provider shown as "Server 1/2", never the API details) → ✅ Tasdiqlash → number card with a live status indicator (⏳ waiting / ✅ code / ❌ cancelled / ⌛ expired) and buttons [🔄 Yangilash] [❌ Bekor qilish] (shown only while cancel is eligible).
- **Balance / orders / top-up / bonuses / help:** each reads real data through the services layer. Orders are paginated and scoped by `user_id`, so access to others' orders is impossible by construction.
- **Middlewares:** user upsert, i18n, Redis throttling (per-user and per-action), blocked-user guard, maintenance mode.
- **Callback validation:** compact callback data with an HMAC signature (`CallbackData` factory). Ownership is re-checked server-side on every action.
- **Webhook mode** in production behind nginx with a secret token header; polling mode for local development.

## 9. Admin API & dashboard

- **FastAPI**, JWT auth (Argon2 passwords, optional Telegram Login), **RBAC** roles: `support` (read users/orders, view and reply), `finance` (+ refunds, balance adjustments, payments), `admin` (+ providers, catalog, pricing, broadcast, settings), `owner` (+ manage admins). Every mutating endpoint writes `admin_logs`.
- **Endpoints:** dashboard KPIs (total users, active 24h/7d/30d, purchases, revenue, provider expenses, estimated profit, revenue time series), users (search, block, adjust balance), transactions, orders (live monitor, filter by status), refunds (approve/reject manual cases), providers (enable, priority, health, provider balance, test connection), countries/services (enable, names, ordering), pricing rules CRUD with price preview, broadcast (queued, rate-limited to Telegram limits, progress tracking), and settings.
- **UI:** a responsive SPA served by nginx, with a dark navy theme, KPI cards and revenue/profit charts. Every control calls a real endpoint.

## 10. Background worker (APScheduler, single leader via Redis lock)

| Job | Interval | Purpose |
|---|---|---|
| `sms_poll` | 5–10 s (setting) | Poll active orders in batches, deliver codes to users, capture funds |
| `expire_orders` | 30 s | Past `expires_at` with no SMS: cancel at provider, refund |
| `reconcile_purchasing` | 1 min | Resolve ambiguous `PURCHASING` orders |
| `provider_health` | 1 min | Balance/ping, update health, alert admins on failure or low balance |
| `catalog_sync` | 10 min | Refresh `provider_products` (costs, stock) |
| `payment_expiry` | 5 min | Expire stale pending invoices |
| `backup` | daily | `pg_dump` with rotation (separate container) |

## 11. Security checklist

Secrets only in env (`.env` never committed; `.env.example` provided) · provider keys never in DB, logs or bot messages · a log filter redacts SMS codes, tokens and API keys · SMS content encrypted at rest · HMAC-signed callbacks plus ownership checks · rate limiting (bot via Redis, API via slowapi/nginx) · idempotency keys plus unique constraints · RBAC plus audit logs · webhook signature verification · CORS locked to the admin domain · secure headers and HTTPS-only in nginx.

## 12. Testing plan (pytest + pytest-asyncio, real PG/Redis)

- **Provider adapters:** `respx` fixtures for 5SIM/OnlineSim responses and errors; status mapping tables.
- **Purchase:** happy path, no numbers, provider error → funds released, ambiguous timeout → reconciliation.
- **SMS:** polling delivers the code once, multiple SMS, capture on the first SMS.
- **Wallet:** reserve/capture/release/refund invariants; balance never negative; ledger sum equals balance.
- **Refunds:** expiry auto-refund; cancel eligible vs. not eligible; at most one refund per order.
- **Duplicate prevention:** double-tap confirm, replayed callback, duplicate payment webhook.
- **Concurrency:** 50 parallel purchases on one wallet with exact funds for N; only N succeed and the balance stays consistent.
- **Admin permissions:** each role against each endpoint matrix; audit log written.
- **Bot handlers:** aiogram handler tests with a mocked Bot session (no Telegram network).

## 13. Phases & acceptance criteria

| # | Phase | Done when |
|---|---|---|
| 0 | Audit & roadmap | ✅ This document |
| 1 | Skeleton: pyproject, config, logging, Docker/Compose, CI-ready test harness | ✅ `pytest` green, `docker compose config` valid |
| 2 | DB models + Alembic migration + seed (countries/services from provider sync, not hardcoded) | ✅ Migration up/down on real PG; no model/migration drift |
| 3 | Provider layer: interface, mock, 5SIM, OnlineSim, registry, selector | Adapter tests pass against fixtures; live smoke test once hosts are allowed and keys are provided |
| 4 | Wallet + pricing + orders services, state machine, idempotency | Wallet/concurrency/duplicate tests pass |
| 5 | Telegram bot (3 languages, all menu items functional) | Handler tests pass; manual run with the mock provider |
| 6 | Worker jobs | Expiry/refund/poll tests pass |
| 7 | Admin API + RBAC + dashboard UI | Permission matrix tests pass; UI screenshots verified in a headless browser |
| 8 | Payment gateway integration (after your choice in §2) | Signed-webhook tests, duplicate webhook test |
| 9 | Full test run + security review | All green; report delivered |
| 10 | Production deploy kit: prod compose, nginx + certbot, backups, DEPLOYMENT.md | `docker compose config` valid; runbook complete |

## 14. Known limits of this build environment

- No Docker daemon: images and `compose up` are verified on your server, not here.
- Provider and Telegram hosts are now allowed; live calls still need real keys (in `.env`). Real purchases spend real money, so a live smoke test will be limited to read-only calls (balance, prices) unless you explicitly approve one test purchase.
- No git remote: create a GitHub repo (or point me to one) to version and push the work.
