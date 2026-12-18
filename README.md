# VIRTUAL SMS PRO

Telegram marketplace for virtual phone numbers, with 5SIM and OnlineSim provider integrations.

> **Status:** Phases 1–2 of the [roadmap](docs/ROADMAP.md) are done: project skeleton and
> database layer. The bot, provider adapters, wallet, admin panel and payments come next.

**Stack:** Python 3.12 · aiogram 3 · PostgreSQL 16 · SQLAlchemy 2.0 (async) · Alembic · Redis ·
FastAPI · httpx · APScheduler · Docker Compose

## What's in place

- `app/core`: configuration from environment (`.env`), log redaction of tokens/API keys/SMS
  codes, Fernet encryption for SMS content at rest (with key rotation).
- `app/db`: 14 PostgreSQL tables with UUID keys, indexes and integrity constraints
  (non-negative wallets, unique idempotency keys, one refund per order, SMS de-duplication).
- `app/domain/order_status.py`: the order state machine (allowed status transitions).
- Alembic migrations: schema plus seed (provider rows, default runtime settings).
- Tests on a real PostgreSQL: migrations up/down/up, models-vs-migration drift, constraints.
- Docker image, Compose base stack (postgres, redis, migrate), GitHub Actions CI.

## Local development

```bash
uv sync                                   # install dependencies
cp .env.example .env                      # then fill in values; never commit .env

# PostgreSQL + Redis via Docker
docker compose up -d postgres redis
docker compose run --rm migrate           # alembic upgrade head

# Tests (need a reachable PostgreSQL; the test DB is recreated automatically)
TEST_DATABASE_URL=postgresql+asyncpg://vsms:<password>@127.0.0.1:5432/vsms_test uv run pytest
uv run ruff check . && uv run ruff format --check .
```

`PROVIDER_MODE=mock` is the default, so development and tests never spend real money.

## Security notes

- API keys, bot token and encryption keys live only in environment variables.
- Provider API keys are never stored in the database or shown to users.
- Wallets are credited only after server-side payment verification, never from screenshots.

---

**O'zbekcha qisqacha:** Bu VIRTUAL SMS PRO Telegram boti loyihasi. Hozir 1–2-bosqichlar
tayyor: loyiha asosi va ma'lumotlar bazasi. To'liq reja: [docs/ROADMAP.md](docs/ROADMAP.md).
