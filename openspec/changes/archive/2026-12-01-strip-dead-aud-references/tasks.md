# Tasks

## 1. Main-spec prose (openspec)

- [x] 1.1 Edit `openspec/specs/portfolio-valuation/spec.md`: line 5 purpose — replace "while keeping AUD as the ATO reporting base with historical FX rates" with EUR-base wording (frozen historical FX stays); line 16 — rename scenario "AUD display still uses historical FX for ATO compliance" to "AUD display still uses historical FX" (body unchanged); verify `rtk grep -n 'ATO' openspec/specs/portfolio-valuation/spec.md` returns nothing
- [x] 1.2 Edit `openspec/specs/trade-import/spec.md:5` purpose: replace "ATO CGT calculations" with "Italian capital-gains calculations"; verify `rtk grep -n 'ATO' openspec/specs/trade-import/spec.md` returns nothing and `openspec validate --strict --specs` passes

## 2. Backend de-AU

- [x] 2.1 In `backend/services/ai_advisor_service.py:30` replace the "Australian tax rules (CGT discount, FIFO/LIFO, ATO financial year July-June)" sentence with the Italian regime the app implements (regime amministrato: 26% capital gains and dividends, 12.5% government bonds, minusvalenze with 4-year carry-forward); verify `rtk grep -n 'Australian\|ATO\|CGT' backend/services/ai_advisor_service.py` returns nothing
- [x] 2.2 In `backend/routers/trading.py:517` change "CGT implications" to "tax implications"; verify `rtk grep -n 'CGT' backend/routers/trading.py` returns nothing
- [x] 2.3 Change `preferred_currency` defaults to `"EUR"`: `backend/routers/auth.py:20` (RegisterRequest), `backend/shared/models.py:28` (User), `backend/scripts/seed_dev_data.py:38`, `scripts/seed_dev_data.py:38` (`"USD"` → `"EUR"`), and `scripts/seed_sample_data.py:42` (`"AUD"` → `"EUR"`); verify `rtk grep -rn 'preferred_currency' backend/routers/auth.py backend/shared/models.py backend/scripts/seed_dev_data.py scripts/seed_dev_data.py scripts/seed_sample_data.py` shows no `"USD"`/`"AUD"` defaults and the backend suite passes (task 6.1)
- [x] 2.4 Replace the `.env.example` "Australian localisation" block (lines 44-53) with the two live Settings fields: `DEFAULT_CURRENCY=EUR` and `DEFAULT_TIMEZONE=Europe/Rome` (drop DEFAULT_TAX_JURISDICTION / CGT_DISCOUNT_RATE / TAX_YEAR_START_*); verify `rtk grep -n 'AUD\|Australia\|ATO\|CGT' .env.example` returns nothing and the values match the live `.env`

## 3. Dead AU code removal

- [x] 3.1 Delete `scripts/demo_ato.py`, `backend/scripts/rebase_aud_to_eur.py`, and `backend/scripts/repair_asx_assets.py`; remove the `repair-assets` target (Makefile:112-113) and its `.PHONY` entry (Makefile:30); verify `rtk grep -rn 'demo_ato\|rebase_aud\|repair_asx\|repair-assets' Makefile backend scripts AGENTS.md` returns nothing (the applied alembic `20261128_02` docstring mention stays — migrations are frozen history) and `make help` renders without the target

## 4. Frontend de-AU

- [x] 4.1 In `frontend/src/app/dashboard/advisor/page.tsx:21` change the suggested prompt "Find tax-loss harvesting opportunities (ATO rules)" to "(Italian tax rules)"; verify `rtk grep -rn 'ATO' frontend/src` returns nothing
- [x] 4.2 In `frontend/src/components/charts/TradingViewChart.tsx:85` change `timezone: "Australia/Sydney"` to `"Europe/Rome"`; verify `rtk grep -rn 'Sydney\|Australia' frontend/src` returns nothing and `make type-check` passes
- [x] 4.3 Replace hardcoded `en-AU` with `it-IT` in non-currency formatting: `lib/utils/formatters.ts:58,70,81` (formatNumber/formatDate/formatDateNumeric, incl. the two "Australian ... date" comments), `app/dashboard/advisor/page.tsx:244`, `app/dashboard/analysis/history/page.tsx:247,261,430,433`, `app/dashboard/analysis/[symbol]/page.tsx:361`, `app/dashboard/page.tsx:45,112,115`, `app/dashboard/transactions/page.tsx:364` (fallback locale), `components/portfolio/HoldingsTable.tsx:82`; keep the currency→locale maps (`AUD` → `en-AU`) untouched; verify `rtk grep -rn 'en-AU' frontend/src` hits only the currency maps and `make type-check` passes
- [x] 4.4 Clear stale untracked build artifacts: `rm -rf frontend/.next backend/.pytest_cache`; verify both paths are gone (they regenerate on the next build/test run)

## 5. Docs to EUR reality

- [x] 5.1 Update `AGENTS.md`: line 19 project description (EUR reporting base, Italy tax), line 57 config section (EUR default, Europe/Rome; no CGT/tax-year fields), lines 59-66 currency section (EUR pivot, ECB fallback, `fx_rate_to_eur`, default EUR; tax section → `italy_tax_engine.py` at `/api/v1/tax/it/*`), line 75 (display currency defaults EUR; type is `"EUR" | "USD" | "AUD"`), line 80 (active changes: `add-tax-page-italy-panel` implemented + `add-tax-coupon-import` spec-only; `openspec/specs/` holds 8 capabilities), remove the `make repair-assets` line (38); verify `rtk grep -n 'AUD\|ATO\|RBA\|Australia' AGENTS.md` returns nothing (the two remaining `AUD` hits are the new intentional display-set mentions)
- [x] 5.2 Update `README.md:15,21` (EUR-base wording, display toggle EUR/USD/AUD) and `AI_ANALYSIS_PLAN.md:154,291,338` ("EUR-native"); verify `rtk grep -n 'AUD' README.md AI_ANALYSIS_PLAN.md` returns nothing (remaining hits are the new intentional EUR/USD/AUD display-set wording)

## 6. Integration verification

- [x] 6.1 Backend suite: `cd backend && ../.venv/bin/python -m pytest tests -q` — no new failures vs the known baseline (209 passed; pre-existing test_btpfacile fixture failures and test_borsa_history collection error)
- [x] 6.2 `make type-check` passes with a clean (regenerated) `frontend/.next`
- [x] 6.3 `openspec validate --strict` for this change passes
- [x] 6.4 Re-run the audit sweep (`AUD`, `ATO`, `Australian|Australia`, `RBA`, `CGT`, `franking`, `Sydney`, `en-AU` outside maps) repo-wide: every remaining hit is an intentional keep — display set {EUR,USD,AUD}, native AU broker/bank/Kraken currencies, ASX `.AX` pricing, currency→locale map, alembic history, `LOG.md`, `openspec/changes/archive/` — or this change's own artifacts. (Apply-time addition, user-approved: the live `.env` also carried the dead AU block — cleaned to `DEFAULT_CURRENCY=EUR` / `DEFAULT_TIMEZONE=Europe/Rome`; stale `.env_backup` left as a historical backup.)

## Workflow follow-up

- `make push MSG="..."` only on explicit user request (change is otherwise archive-ready: no deltas to sync, `skip_specs: true`)
