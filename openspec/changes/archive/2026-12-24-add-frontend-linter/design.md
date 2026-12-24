# Design

## Context

See proposal.md for the motivation. The frontend is 35 source files (about 9,000 lines), has no tests and does not use the React Compiler. `harden-frontend-dependencies` removes ESLint to cut the number of installed packages, so the new linter should not bring them back.

Three linters were tried on 2026-12-24 on a copy of the source, with the packages of `harden-frontend-dependencies`:

|                                         | Added lock file entries | React findings              | Notes                                          |
| --------------------------------------- | ----------------------- | --------------------------- | ---------------------------------------------- |
| ESLint with `eslint-config-next` 16.5.3 | 287                     | all                         | installs ESLint 9, no longer supported         |
| Biome 2.6.12                            | 11                      | hook usage and dependencies | needs extra settings for Tailwind CSS files    |
| Oxlint 1.99.0                           | 20                      | same rules as ESLint        | understands existing `eslint-disable` comments |

For Biome and Oxlint nearly all entries are the same program for other platforms; only the matching ones are installed.

## Goals / Non-Goals

**Goals:**

- Every finding is worth fixing, so that failing CI on all of them is reasonable.
- Fast enough to run before each push (under a second in the trial).

**Non-Goals:**

- Uniform formatting.
- Rewriting working code to satisfy a rule.

## Decisions

### Oxlint

It reports the same React problems as ESLint from one package. Biome is equally small, but its main advantage is the formatter, which is not wanted here: reformatting every file would bury real changes. ESLint was rejected for its size and because Next.js's configuration still installs the unsupported version 9.

### Bug rules only

The configuration enables Oxlint's `correctness` category with its TypeScript, React, Next.js, `oxc` and `unicorn` rules, plus `react/rules-of-hooks`, which is not on by default. Four rules are turned off:

- `react/purity`, `react/refs` and `react/set-state-in-effect` exist for the React Compiler. Their 12 findings were read one by one: all are deliberate and work, such as comparing a due date with the current time.
- `nextjs/no-img-element`: the three images are small logos from outside hosts. `next/image` would send them through the image optimizer, which had two of the December security advisories.

Accessibility rules are left out for now. They report 37 findings, mostly labels not linked to their fields, which deserve their own change.

### Warnings fail too

The script is `oxlint --deny-warnings --report-unused-disable-directives src`. Warnings that do not fail are soon ignored, and the second option removes exceptions once they are no longer needed. The one existing `eslint-disable` comment, in `IspImportPanel.tsx`, is still needed and stays.

### Fix the findings by hand

- **Unused code (10)**: delete it.
- **Hook name (1)**: `usePayoutProjection` in the transactions page is not a hook. Rename it to `applyPayoutProjection`.
- **Hook dependencies (4)**: move the constant `STABLECOINS` out of `HoldingsTable`, turn the two `useCallback` functions in the markets page into plain functions (they are recreated on every render anyway), and keep the advisor's message list stable between renders.

The trial made these edits on the copy: lint, type check and build pass.

## Risks / Trade-offs

- [An Oxlint update adds rules and its Dependabot pull request fails] → the version is fixed by the lock file, so other work is not blocked. Fix the findings or turn the rule off in that pull request.
- [The advisor chat scrolls differently after the fix] → a person checks that it still scrolls when a message is sent and when the answer arrives.
- [Oxlint is not a complete replacement for ESLint] → acceptable: the rules that matter here were compared directly on this code.
