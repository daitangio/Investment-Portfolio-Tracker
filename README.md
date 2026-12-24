<div align="center">

# InvestIQ

**Self-hosted portfolio tracking for equities, ETFs, and crypto.**

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=next.js&logoColor=white)](https://nextjs.org)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](https://docker.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](LICENSE)

</div>

InvestIQ helps you track investments across brokers and exchanges, convert mixed EUR/USD/AUD holdings correctly, review performance, estimate tax outcomes, and ask AI-assisted questions about your portfolio. It is built with Italian investors in mind, but works for global portfolios too.

## Features

- Import transactions from Betashares Direct, CommSec, Interactive Brokers, Kraken, Stake, CMC, MooMoo, and similar broker CSV exports.
- Track equities, ETFs, and crypto across multiple accounts.
- Toggle EUR/USD/AUD display currency with per-transaction FX handling.
- Review holdings, cost basis, unrealized P&L, dividends, staking income, and realized gains.
- Review performance, allocation, risk, drawdowns, and benchmark comparison from the main dashboard.
- Use AI analysis and a portfolio advisor with Gemini, Claude, OpenAI, Ollama, or LM Studio.
- Run locally with Docker Compose, PostgreSQL, Redis, FastAPI, and Next.js.

Work in progress (WIP):

- Based on Italy timezone and BONDs
- Support EUR currency
- Support Intesa Sanpaolo (see docs/ISP.md)
- Removed Crypto refresh, planned removal of crypto support because of little interest.
- ALPHA: Support Mistral AI analysis

## Screenshots

A quick visual tour of InvestIQ and the main workflows it brings together.

<p align="center">
  <img src="docs/screenshots/dashboard.png" alt="InvestIQ dashboard" width="900">
</p>

| Transactions | Dashboard Analytics |
|---|---|
| <img src="docs/screenshots/transactions.png" alt="Transaction import and holdings view" width="440"> | <img src="docs/screenshots/analytics.png" alt="Portfolio analytics view" width="440"> |

| Markets | AI Portfolio Advisor |
|---|---|
| <img src="docs/screenshots/markets.png" alt="Markets and watchlist view" width="440"> | <img src="docs/screenshots/advisor.png" alt="AI portfolio advisor view" width="440"> |

| Asset Analysis |
|---|
| <img src="docs/screenshots/asset-analysis.png" alt="AI asset analysis view" width="900"> |

## Quick Start

Prerequisites: Docker and Docker Compose.

```bash
git clone https://github.com/miladtm94/Investment-Portfolio-Tracker
cd Investment-Portfolio-Tracker
make serve   # creates .env with random secrets on the first run
```

Open the app at [http://localhost:3000](http://localhost:3000).

The root `.env` is the single source for Docker and Makefile workflows. The backend runs on [http://localhost:8010](http://localhost:8010) by default to avoid common local port conflicts.

Useful commands:

```bash
make serve         # start existing containers
make restart       # restart backend and frontend containers
make rebuild       # rebuild with Docker cache
make clean-rebuild # full no-cache rebuild
make logs          # follow container logs
make stop          # stop services
make dev-local     # run backend and frontend locally against Docker Postgres/Redis
make lint          # check the frontend source for likely bugs (needs make install)
```

After an update that changes the frontend packages (`frontend/package-lock.json`), run `make clean-rebuild`. `make rebuild` is not enough: the installed packages live in a Docker volume, which keeps the old versions. Your database is not affected.

To add or upgrade a package, run `npm install <package>` in `frontend/` and commit `package.json` and `package-lock.json` together.

Minimum `.env` values, if you write the file yourself:

```env
POSTGRES_DB=investment_platform
DATABASE_URL=postgresql+asyncpg://invest:investpass@postgres:5432/investment_platform
# Two different values, each from: openssl rand -hex 32
JWT_SECRET_KEY=
ENCRYPTION_KEY=

# Optional: add at least one AI provider key
GEMINI_API_KEY=your-key
# or ANTHROPIC_API_KEY / OPENAI_API_KEY / MISTRAL_API_KEY
```

The backend does not start while `JWT_SECRET_KEY` or `ENCRYPTION_KEY` is missing, shorter than 32 characters, or an example value.

Postgres, Redis and Flower are reachable from this machine only. Set `INFRA_BIND_HOST` to another address to connect from elsewhere; this exposes them to that network.

### Tests

`make test` needs no database and reports the database tests as skipped. They check login and that users cannot reach each other's data. To run them too, create a separate database once:

```bash
docker compose up -d --wait postgres
docker compose exec -T postgres sh -c 'createdb -U "$POSTGRES_USER" investiq_test'
```

```bash
TEST_DATABASE_URL=postgresql+asyncpg://invest:investpass@localhost:15432/investiq_test make test
```

Adjust user, password and port to your `.env`. The tests erase this database, so they refuse any name that does not end in `_test`.

GitHub Actions (`.github/workflows/ci.yml`) runs all backend tests, the migration checks, and the frontend lint, build, type check and vulnerability check (`npm audit`, high and critical only) on every pull request and every push to `main`. It needs no secrets. Dependabot (`.github/dependabot.yml`) proposes frontend package updates every week.

### Database upgrades

An empty database is set up at the first start. An existing one is never changed silently: when an update needs a newer schema, the backend stops and says so in `make logs-backend`. Then run:

```bash
make database_backup    # writes backups/<date>-<time>.sql, ignored by git
make database_upgrade
make serve
```

If the message says that no revision is recorded, the tables were created by an older version of the application. Record the revision first, and check the result before starting:

```bash
make database_backup
docker compose run --rm backend python -m alembic stamp 20261218_01
make database_upgrade
docker compose run --rm backend python -m alembic check
make serve
```

Do not stamp a later revision: that would skip the encryption of saved broker credentials. If `check` reports differences, the tables did not match: restore the backup. This **replaces the current database**:

```bash
docker compose stop backend celery-worker celery-beat
docker compose exec -T postgres sh -c 'dropdb -U "$POSTGRES_USER" --force "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T postgres sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$POSTGRES_DB"' < backups/<file>.sql
```

Backups contain all your financial data. To go back to an older version of the application, run the matching `alembic downgrade` before restoring the old code, for example `docker compose run --rm backend python -m alembic downgrade 20261223_01`.

### Upgrading: encrypted broker credentials

Broker and exchange credentials used to be stored in plaintext. They are now encrypted with `ENCRYPTION_KEY`, and accounts connected earlier stop syncing until the migration has run.

1. Back up the database with `make database_backup`.

2. Set `ENCRYPTION_KEY` in `.env` to the output of `openssl rand -hex 32`, and do the same for `JWT_SECRET_KEY` if it is an example value (this logs everyone out). Keep a copy of `ENCRYPTION_KEY` away from the database backups: without it, saved credentials cannot be recovered and accounts must be reconnected.

3. Follow [Database upgrades](#database-upgrades), which also encrypts the credentials, and restart with the new port settings.

4. Sync a connected account to confirm it works. Then replace the API keys at your brokers and delete old database dumps, including the one from step 1: they contain the previous keys in plaintext.

To go back, run the downgrade with the same `ENCRYPTION_KEY` **before** restoring the previous code, which cannot read encrypted credentials:

```bash
docker compose run --rm backend python -m alembic downgrade 20261218_01
```

### Upgrading: shares stored as ETFs

Trade PDFs from Intesa Sanpaolo with an unrecognised trading venue used to turn shares into ETFs. New imports no longer do this; shares already affected need a one-off repair, which uses the type recorded by the portfolio import.

1. Back up the database with `make database_backup`.

2. List the affected shares. Nothing is changed:

   ```bash
   make repair-equity-assets
   ```

3. If the list is right, apply it and restart the worker, which does not reload code by itself:

   ```bash
   make repair-equity-assets APPLY=1
   docker compose restart celery-worker
   ```

What changes afterwards: these shares move from ETF to equity in the allocation chart, the advisor's portfolio summary and the tax report. Italian shares are now priced from Borsa Italiana instead of the last imported file, so the portfolio value moves. Quantities, cost basis and tax amounts stay the same.

### Mistral notes

- Default model is `mistral-large-latest` (currently `mistral-large-4`, 1M context window, reasoning-capable).
- API hard cap: **262144 completion tokens** per request (`max_tokens` above that → HTTP 400 code 3058). The advisor chat uses `max_tokens=16384` (shared budget between reasoning and answer; see `backend/services/ai_advisor_service.py`).
- Reasoning is controlled per request with `reasoning_effort` (`"none"` is downgraded to `"low"` on models that don't accept `"none"`) plus the legacy `thinking: {type: disabled}` field; unsupported fields are dropped automatically on 400/422 (`backend/services/agents/_base.py`).
- You can change the model using the MISTRAL_MODEL variable (see .env.sample for a short list)
  For the full list take a look at https://docs.mistral.ai/models and [look for the ID in the specific model card, like this](https://docs.mistral.ai/models/zai-glm-5-4).
  

### Advisor chat history

Advisor conversations are stored server-side and can be reopened from the history panel. The page restores the most recently active conversation after a reload and lists up to 50 conversations.

**Breaking provider behavior:** the AI provider is fixed for each conversation. The provider selector is locked while a saved conversation is active; click **New Chat** to use a different provider. Direct API requests that try to change an existing conversation's provider receive HTTP 409. Conversations that predate provider metadata are backfilled as `mistral`, which may not identify the provider that originally produced their answers.

For an existing database, follow [Database upgrades](#database-upgrades). The migration handles both a missing `advisor_conversations` table and one previously created by startup `create_all`. To roll back the schema change:

```bash
docker compose exec -T -w /app backend python -m alembic downgrade 20261129_01
```

The downgrade removes only the `provider` column; it does not delete conversations or messages. Rolling back the application without running the downgrade is also safe because the old code ignores the extra column.

## Broker Imports

| Source | Method | Notes |
|---|---|---|
| Betashares Direct | Activity CSV | Fractional ASX holdings and named consolidated/Managed/Custom portfolios |
| CommSec | CSV export | ASX equities and ETFs |
| Interactive Brokers | Flex Query / CSV | Global assets, dividends, cash transactions |
| Kraken | Trades CSV / API sync | Crypto, mainly USD quoted |
| Stake, CMC, MooMoo | CSV export | Auto-detected where supported |

Go to **Dashboard -> Transactions**, choose your broker, then upload the export file.

## Local AI

You can use local models without a hosted API key.

- **LM Studio:** start the Local Server in LM Studio. InvestIQ can connect to it automatically.
- **Ollama:** run `ollama serve`, then pull a model such as `ollama pull gemma3:4b`.

## Tech Stack

| Layer       | Technology                                           |
| ----------- | ---------------------------------------------------- |
| Frontend    | Next.js 16, TypeScript, Tailwind CSS, TanStack Query |
| Backend     | Python 3.14, FastAPI, SQLAlchemy async               |
| Data        | PostgreSQL, Redis                                    |
| Market Data | Yahoo Finance, CoinGecko, provider fallbacks         |
| AI          | Gemini, Claude, OpenAI, Ollama, LM Studio            |
| DevOps      | Docker Compose                                       |

## Support

If this project saves you time, fuels your research, or helps you wrangle your portfolio, you can support it here:

Original Author [☕💛 Buy me a coffee](https://www.buymeacoffee.com/miladtm94)
Author of Italian Version [☕💛 Buy me a coffee](https://www.buymeacoffee.com/daitangio)

## Disclaimer

This software is for informational and educational purposes only. It is not financial, tax, or investment advice. Always verify calculations independently and consult a licensed professional before making financial decisions.

## License

Released under the [MIT License](LICENSE).
