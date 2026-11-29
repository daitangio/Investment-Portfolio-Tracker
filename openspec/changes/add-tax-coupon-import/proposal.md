# Proposal

## Why

Italian government and corporate bonds held via Intesa Sanpaolo pay periodic coupons (cedole) that are taxable income (12.5% government bonds, 26% corporate bonds under regime amministrato). The Italy tax engine (`add-tax-page-italy-panel`) already classifies `INTEREST` transactions, but nothing creates them yet — so bond interest is invisible in tax reporting. This change defines the requirements for importing coupons as `INTEREST` transactions. PDF/statement parsing is **not yet planned** and is explicitly out of scope here.

## What Changes

- New capability `tax-coupon-import`: requirements for representing and importing bond coupon payments as `INTEREST` transactions linked to the bond asset, EUR-enriched, deduplicated, and classified by the Italy tax engine at 12.5% (government bond, via `assets.is_government_bond`) or 26% (other).
- No parser, endpoint, or UI in this change — the spec is the contract a future import implementation (e.g. Intesa coupon statements/PDFs) will satisfy.

## Capabilities

### New Capabilities

- `tax-coupon-import`: coupon (cedola) income import as INTEREST transactions — data shape, dedup, FX enrichment, and tax classification hooks. Import source formats (PDF etc.) are deliberately unspecified for now.

### Modified Capabilities

- None.

## Impact

- Spec-only change for now: `openspec/changes/add-tax-coupon-import/specs/tax-coupon-import/spec.md`. When an import source is chosen, design.md and tasks.md will be added to this change.
