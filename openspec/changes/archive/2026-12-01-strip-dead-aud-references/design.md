# Design

## Context

See proposal.md — Why. The audit's dead references fall into four groups: stale spec prose, wrong backend/frontend defaults and prompts, dead AU scripts/config, and stale docs. The app's live truth: EUR internal base (`fx_rate_to_eur`), ECB fallback FX, Italy tax engine (`italy_tax_engine.py`) at `/api/v1/tax/it/*`, display set {EUR, USD, AUD}, `Settings.default_currency="EUR"`, `default_timezone="Europe/Rome"`, register-default display currency spec'd as EUR in `currency/spec.md:120`.

## Goals / Non-Goals

**Goals:**
- Every reference the audit flagged is fixed or deleted; intentional AUD keeps (display currency, native broker/bank/ASX/Kraken currencies, currency→locale map) are untouched.
- New users and fresh `.env` copies get EUR/Rome defaults everywhere.
- Specs, AGENTS.md, README describe the current EUR/Italy architecture.

**Non-Goals:**
- No removal of AUD as display currency, AU broker/bank importers, ASX `.AX` pricing, or `en-AU` formatting *for AUD display*.
- No DB schema/data changes; no changes to `LOG.md` or `openspec/changes/archive/` historical records; no per-user timezone plumbing.

## Decisions

**D1 — Advisor prompt grounding.** Replace the "Australian tax rules (CGT discount, FIFO/LIFO, ATO financial year July-June)" sentence with the Italian regime the app actually implements (regime amministrato: 26% capital gains and dividends, 12.5% government bonds, minusvalenze with 4-year carry-forward). Alternative: fully jurisdiction-neutral "tax-aware investing" — rejected: the platform ships an Italy tax engine, so the grounded wording is factual; the suggestion prompt follows ("(Italian tax rules)"). `routers/trading.py:517` becomes generic "tax implications" — it feeds several providers and needs no jurisdiction claim.

**D2 — preferred_currency default `"USD"` → `"EUR"`.** Touched in `RegisterRequest` (routers/auth.py:20), `User.preferred_currency` (shared/models.py:28), both `seed_dev_data.py` copies, and `scripts/seed_sample_data.py:42` (`"AUD"` → `"EUR"`). No migration: the column default is app-level, existing rows unchanged, and the frontend already sends `EUR` on register. Aligns implementation with the existing requirement "Default display currency is EUR". AU seed trades/accounts in `seed_sample_data.py` stay — valid native-AUD data for intentionally-kept importers.

**D3 — Locale defaults `en-AU` → `it-IT` for non-currency formatting.** Dates, times, and plain numbers in `formatters.ts` (`formatDate`, `formatDateNumeric`, `formatNumber`), advisor timestamp, analysis history/detail, dashboard (incl. `csvNumber`), transactions fallback locale, and `HoldingsTable` date become `it-IT`. The currency-aware map (`AUD`→`en-AU`, `EUR`→`it-IT`, `USD`→`en-US`) is preserved, so AUD display formatting is unchanged. Alternative: derive locale from active display currency everywhere — rejected as scope creep: these contexts are currency-independent, and `it-IT` matches the EUR-default app. Numeric output changes only in separator style (1.234,56), consistent with existing EUR currency formatting (€1.234,56).

**D4 — Chart timezone.** `TradingViewChart.tsx` hardcodes `timezone: "Australia/Sydney"` → `"Europe/Rome"`, matching `Settings.default_timezone`. Per-user chart timezone is deferred (no user timezone reaches this component today).

**D5 — `.env.example` localization block.** Replace the "Australian localisation" block with the two Settings fields that still exist: `DEFAULT_CURRENCY=EUR`, `DEFAULT_TIMEZONE=Europe/Rome` (mirrors the live `.env`). `DEFAULT_TAX_JURISDICTION`, `CGT_DISCOUNT_RATE`, `TAX_YEAR_START_*` are dropped — their Settings fields were deleted and `extra="ignore"` made them silently dead.

**D6 — Deletions.** `scripts/demo_ato.py` (demo of the deleted ATO engine and `/api/v1/tax/ato/summary` endpoint), `backend/scripts/rebase_aud_to_eur.py` (one-time backfill already applied 2026-11-28; re-running would fail on dropped columns; the pre-rebase data survives in `pre_eur_rebase_2026-11-28.sql`), `backend/scripts/repair_asx_assets.py` + the `make repair-assets` target and its AGENTS.md line (dormant repair for a historical AU data bug; nothing references it). ASX import features themselves stay.

**D7 — Spec prose mechanics (`skip_specs: true`).** All three spec edits are stale-prose fixes with zero behavior change: `openspec/specs/portfolio-valuation/spec.md:5` (purpose: "AUD as the ATO reporting base" → EUR base), its line-16 scenario name ("AUD display still uses historical FX for ATO compliance" → "AUD display still uses historical FX"; body unchanged), and `openspec/specs/trade-import/spec.md:5` (drop "ATO CGT calculations"). They are edited directly in the main specs during apply — the "archive-time prose touch-up" the rebase design promised but never delivered. A MODIFIED delta was rejected: openspec 1.16.1 validate requires a MODIFIED requirement to preserve every existing scenario name, so a scenario rename is not expressible as a delta, and inventing a requirement change for a wording fix would be wrong. Since no requirement-level behavior changes anywhere in this change, it declares `skip_specs: true`.

**D8 — Untracked artifacts.** During apply, clear `frontend/.next` (stale pre-rebase build output with `cash_aud`/`fx_rate_to_aud`) and `backend/.pytest_cache` (nodeids referencing deleted `test_ato_tax_engine.py`). Both regenerable and untracked; clearing `.next` also removes stale generated types before `tsc --noEmit`.

## Risks / Trade-offs

- [Advisor overclaims Italian tax advice] → Wording sticks to the rates/carry-forward the engine implements; no personal-advice framing.
- [it-IT number separators surprise users] → Same convention the app already uses for EUR amounts; mixed conventions would be worse.
- [Removing `make repair-assets` breaks habit] → AGENTS.md updated in the same change; the other repair targets remain.
- [Deleted backfill script wanted again] → Data already rebased; the SQL backup and alembic history preserve the record.

## Migration Plan

No deploy steps beyond a normal restart; no schema changes. Rollback is the reverse of each file edit; deleted scripts remain recoverable from git history.

## Open Questions

None.
