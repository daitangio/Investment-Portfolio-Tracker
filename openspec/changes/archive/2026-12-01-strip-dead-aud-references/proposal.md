# Proposal

## Why

The EUR rebase (`rebase-internal-currency-to-eur`) removed AUD as the internal base and deleted the ATO tax layer, but a 2026-11-29 audit found 19 dead AUD/AU references left behind. Some are actively harmful: `.env.example` ships `DEFAULT_CURRENCY=AUD` (which takes effect if copied, since it is a live `Settings` field), the AI advisor system prompt still claims "Australian tax rules (CGT discount, … ATO financial year July-June)" for an Italy-reporting app, the frontend suggests asking the advisor about "ATO rules" that no longer exist, and the current main specs still describe "AUD as the ATO reporting base". The rest (AGENTS.md/README prose, dead AU scripts, hardcoded `en-AU` locales and `Australia/Sydney` chart timezone) mislead future work in an Italy/EUR-based app.

## What Changes

- **Spec prose corrected (direct edits, no behavior change)**: `openspec/specs/portfolio-valuation/spec.md` purpose says "keeping AUD as the ATO reporting base" and a scenario is named "…for ATO compliance" — both replaced with EUR-base wording; `openspec/specs/trade-import/spec.md` purpose drops "ATO CGT calculations". No requirement or scenario behavior changes, so the change declares `skip_specs: true` and edits the main-spec prose directly (a MODIFIED delta cannot rename a scenario — validate requires it to preserve every existing scenario name).
- **Advisor de-AU'd**: backend system prompt (`ai_advisor_service.py`) swaps the Australian/ATO tax claim for the Italian regime the app actually implements (26% capital gains, 12.5% government bonds, 4-year loss carry-forward); frontend suggested prompt "(ATO rules)" becomes "(Italian tax rules)"; `routers/trading.py` position note "CGT implications" becomes generic tax wording.
- **Defaults aligned to EUR**: `preferred_currency` default `"USD"` → `"EUR"` in `RegisterRequest`, `User` model, and both `seed_dev_data.py` copies; `scripts/seed_sample_data.py` demo user `"AUD"` → `"EUR"`. Matches the existing currency spec requirement "Default display currency is EUR".
- **Dead AU code removed**: `scripts/demo_ato.py` (demo of the deleted ATO engine and `/api/v1/tax/ato/summary` endpoint), `backend/scripts/rebase_aud_to_eur.py` (spent one-time backfill; queries dropped columns, and the pre-rebase DB backup `pre_eur_rebase_2026-11-28.sql` retains the data), `backend/scripts/repair_asx_assets.py` + the `make repair-assets` target (dormant AU-era data repair).
- **Config example fixed**: `.env.example`'s "Australian localisation" block (`DEFAULT_CURRENCY=AUD`, `DEFAULT_TAX_JURISDICTION=AU`, `DEFAULT_TIMEZONE=Australia/Sydney`, `CGT_DISCOUNT_RATE`, `TAX_YEAR_START_*`) is replaced with the two localization fields that still exist: `DEFAULT_CURRENCY=EUR`, `DEFAULT_TIMEZONE=Europe/Rome` (matching the live `.env`).
- **Frontend AU defaults de-AU'd**: `TradingViewChart.tsx` hardcoded `timezone: "Australia/Sydney"` → `"Europe/Rome"`; hardcoded `en-AU` date/time/number formatting in `formatters.ts` (`formatDate`, `formatDateNumeric`, `formatNumber`), advisor, analysis history, analysis detail, dashboard, transactions fallback, and `HoldingsTable` → `it-IT`. The currency-aware locale map (`AUD` → `en-AU` etc.) is preserved, so AUD display formatting is unchanged.
- **Docs rewritten to EUR reality**: `AGENTS.md` (currency/tax sections, stale change status), `README.md` intro, `AI_ANALYSIS_PLAN.md` "AUD-native" phrasing.
- **Stale untracked artifacts cleared**: `frontend/.next` (pre-rebase build output containing `cash_aud`/`fx_rate_to_aud`) and `backend/.pytest_cache` (cache nodeids referencing deleted `test_ato_tax_engine.py`).

## Capabilities

### New Capabilities

(none)

### Modified Capabilities

(none — the change declares `skip_specs: true`. All edits are cleanup: dead-reference removal, default alignment with the *existing* "Default display currency is EUR" requirement, and stale prose fixes in main-spec text; no requirement-level behavior changes.)

## Impact

- **Backend**: `services/ai_advisor_service.py`, `routers/trading.py`, `routers/auth.py`, `shared/models.py`, `.env.example`, `Makefile` (target removal), `scripts/demo_ato.py` + `backend/scripts/rebase_aud_to_eur.py` + `backend/scripts/repair_asx_assets.py` deletions.
- **Frontend**: `app/dashboard/advisor/page.tsx`, `components/charts/TradingViewChart.tsx`, `lib/utils/formatters.ts`, `app/dashboard/page.tsx`, `app/dashboard/transactions/page.tsx`, `app/dashboard/analysis/history/page.tsx`, `app/dashboard/analysis/[symbol]/page.tsx`, `components/portfolio/HoldingsTable.tsx`.
- **Specs/docs**: `openspec/specs/portfolio-valuation/spec.md` (purpose + scenario name) and `openspec/specs/trade-import/spec.md` (purpose), `AGENTS.md`, `README.md`, `AI_ANALYSIS_PLAN.md`.
- **No DB changes, no API shape changes.** New users registered without an explicit `preferred_currency` now default to EUR instead of USD.
- **Explicitly kept (non-goals)**: AUD as a display currency ({EUR, USD, AUD}), native AUD currencies for AU brokers/banks/Kraken sync, ASX `.AX` pricing, `en-AU` locale for AUD display, alembic migration history, `LOG.md` and `openspec/changes/archive/` as historical records.
- **Verification**: repo-wide greps for the audit patterns return clean (excluding intentional keeps); backend test suite; `tsc --noEmit`; `openspec validate --strict`.
