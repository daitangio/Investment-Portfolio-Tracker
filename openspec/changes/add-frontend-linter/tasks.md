# Tasks

`harden-frontend-dependencies` must be implemented first.

## 1. Linter and existing findings

- [x] 1.1 Add `oxlint` with an exact version, `frontend/.oxlintrc.json` with the rules in design.md, the `lint` script and a `make lint` target; verify `make lint` reports the 15 known findings and exits with an error.
- [x] 1.2 Delete the unused code (10 findings) and rename `usePayoutProjection` to `applyPayoutProjection`; verify only the 4 hook dependency findings remain and `make type-check` passes.
- [x] 1.3 Fix the 4 hook dependency findings in `HoldingsTable.tsx`, the markets page and the advisor page as described in design.md; verify `make lint` reports nothing, and that the type check and `next build` pass.
- [x] 1.4 Verify the linter catches mistakes, using temporary edits: a hook inside a condition fails, removing the comment in `IspImportPanel.tsx` fails, and an unnecessary disabling comment fails.

## 2. CI and documentation

- [x] 2.1 Run `npm run lint` in the frontend job of `.github/workflows/ci.yml`, before the build; verify the job's commands pass in a clean `node:24` container.
- [x] 2.2 Add `make lint` to the commands in `README.md` and `AGENTS.md`, and the lint step to their CI descriptions; verify the documented command runs as written.

## 3. Integration checks

- [x] 3.1 Run `make lint`, `make type-check`, `npm audit` and `openspec validate add-frontend-linter --strict`; verify all pass.
- [ ] 3.2 Human task: in the browser, send an advisor message and check that the chat scrolls to it and to the answer; add a searched asset and a watchlist entry on the markets page; prefill a payout on the transactions page; and check that the holdings table is unchanged.
