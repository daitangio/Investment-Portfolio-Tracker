# Proposal

## Why

The backend's schema cannot be rebuilt from its migrations, the advisor hides provider errors behind a generic 500, and portfolio prices load one at a time over connections that are often never closed. With no CI and no API-level tests, problems like these go unnoticed.

## What Changes

- Alembic becomes the only way the schema is created or changed. A baseline migration makes an empty database buildable, and startup no longer creates tables.
- The existing migration chain is repaired: `20261128_01` and `20261128_03` both drop `tax_year_settings`, so a full replay fails. A new migration removes the empty `tax_lots` table that some databases still have.
- **BREAKING** The backend sets up an empty database by itself, but refuses to start on an existing one that is behind, and explains how to back up and upgrade.
- **BREAKING** `GET /api/v1/advisor/chat/stream` is removed. It calls a method that does not exist, no client uses it, and it puts chat text in the URL.
- Advisor chat returns the provider's actual problem (missing key, rate limit, timeout) with a suitable status code.
- Bond pages are tried in the most likely order, holdings are priced concurrently with a lower limit for Borsa Italiana, and the example Polygon key counts as not configured.
- **BREAKING** `GET /api/v1/analytics/allocation` is removed. No client uses it, it downloads the whole price history to compute an allocation, and `/api/v1/analytics/` already returns the same data.
- API requests share one HTTP connection pool that is closed at shutdown. The unused `DividendService` is deleted.
- GitHub Actions runs backend tests, migration checks and the frontend type check. New API tests cover login and account ownership against a real Postgres.

## Capabilities

### New Capabilities

- `database-schema`: how the schema is created, upgraded and checked at startup.
- `market-data-fetching`: concurrency, request limits, provider key handling and connection use when fetching prices.
- `continuous-integration`: the automated checks that run on every change.

### Modified Capabilities

- `ai-advisor`: adds status codes and messages for provider failures in chat.
- `bond-market-data`: adds the order in which Borsa Italiana page types are tried.

## Impact

- **Backend**: `main.py`, `alembic/`, `routers/advisor.py`, `routers/analytics.py`, `routers/tax.py`, the market data, FX, portfolio, analytics and import services, new `shared/http.py` and `shared/schema.py`.
- **Operations**: `Makefile`, `.gitignore`, `README.md`, `AGENTS.md`, new `.github/workflows/ci.yml`.
- **Frontend**: none.
- **Related changes**: builds on two finished changes, `harden-backend-security` (migration `20261223_01`) and `fix-equity-classification` (shares priced from Borsa Italiana). `fix-late-listed-holding-series-truncation` edits the same function in `analytics_engine.py`, so whichever lands second needs a small rebase.
- **Out of scope**: scheduled jobs, wrong P&L, tax and FX figures, unused Python packages, streaming chat.
