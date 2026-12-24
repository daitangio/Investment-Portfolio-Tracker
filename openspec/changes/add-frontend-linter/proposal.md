# Proposal

## Why

The frontend has no linter: `npm run lint` was never configured, and `harden-frontend-dependencies` removes it. Mistakes that the type checker cannot see, such as a React hook called conditionally or an effect that uses outdated values, reach users unnoticed.

## What Changes

- Oxlint is added as the only new development dependency, with a short configuration file. `npm run lint` and `make lint` run it.
- The rules cover likely bugs only: React hook usage, hook dependencies, unused code and Oxlint's other correctness rules. Formatting and style are not checked.
- The 15 existing findings are fixed in 8 files. None is a serious bug. The one users may notice is in the advisor chat, which can scroll to the bottom more often than it should.
- CI fails on any finding.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `continuous-integration`: adds a requirement that the frontend source is linted on every change, and with the same rules locally.

## Impact

- **Frontend**: `package.json`, `package-lock.json`, new `.oxlintrc.json`, and small edits in the advisor, markets, transactions and watchlist pages, `AllocationPie.tsx`, `TopBar.tsx`, `HoldingsTable.tsx` and `AuthContext.tsx`.
- **Operations**: `Makefile`, `.github/workflows/ci.yml`, `README.md`, `AGENTS.md`.
- **Backend**: none.
- **Order**: goes after `harden-frontend-dependencies`, which removes ESLint, commits the lock file and changes the same CI job.
- **Out of scope**: a formatter, accessibility rules, linting Python, a pre-commit hook.
