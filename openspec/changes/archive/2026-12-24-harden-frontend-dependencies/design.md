# Design

## Context

See proposal.md for the motivation. Reviewed on 2026-12-24 with `npm audit`, `npm outdated`, the Next.js advisories on GitHub and the official support pages.

**Known advisories against the installed versions**

| Package | Installed | Severity | Fixed in | Does it affect this app? |
|---|---|---|---|---|
| `next` | 15.5.29 | 5 high, 3 medium | 15.5.31 / 16.5.2 | Not as configured: no Server Actions, Route Handlers, middleware, remote images, custom `distDir` or Turbopack |
| `cross-spawn` (through `eslint`) | 7.0.6 | critical | 7.1.1 | No: Windows only, development tool |
| `axios` | 1.21.1 | moderate (GHSA-26pv-57r2-4g6r) | 1.22.0 | No: needs a `baseURL` that is only a slash |
| `minimatch` (through `eslint-config-next`) | 11.0.9 | low | 11.0.10 or later | No: development tool |

Two more Axios advisories (one medium, one low) from the project's own list also cover 1.21.1 and are fixed in 1.22.0.

`npm audit` misses the eight Next.js advisories because, nine days after publication, they are not in GitHub's global advisory database.

**Support status**

| Component | Status |
|---|---|
| Node 20 | ended 2026-04-30 |
| Next.js 15 | security releases until 2027-01-31 (extended from 2026-10-21) |
| Recharts 2, ESLint 9 | marked as no longer supported on npm |

**Other constraints**

- Docker Compose runs `next dev` with `frontend/` mounted into the container and `node_modules` in a named volume.
- There are no frontend tests, only the type check.

**Trial.** The full upgrade was tried on a copy outside the repository, in a `node:24-alpine` container: `npm ci`, the type check and `next build` pass without source changes, `next dev` answers 200 on four pages, and `npm audit` reports nothing. Charts and logged-in pages were not checked in a browser.

## Goals / Non-Goals

**Goals:**

- Each step can be committed and reverted on its own, with the low-risk fixes first.
- No visible change for users.

**Non-Goals:**

- Being on the latest major of every package.
- Adding a linter or a frontend test framework.

## Decisions

### Remove unused packages before upgrading

No file in `frontend/src` imports the 12 packages. Removing them fixes two of the three audit findings and leaves less to upgrade.

ESLint goes too: there is no configuration file, so `next lint` only offers to create one. Upgrading to ESLint 10 was rejected because it keeps a large dependency tree for a check nobody runs. A linter can come back as its own change, with rules someone has chosen.

### Move to Next.js 16 now, after a 15.5.31 step

15.5.31 fixes the current advisories with almost no risk, so it lands first. Staying there was rejected because support ends in five weeks. The trial shows that 16 needs configuration changes only:

- **`allowedDevOrigins`**: version 16 blocks development resources for any host other than localhost, which would break opening the app from another device. The list is built from the existing `CORS_ORIGINS`, which already names those origins, so there is no new setting. Compose must pass it to the frontend. `127.0.0.1` is always included, because the backend always allows it and version 16 does not.
- **`agentRules: false` and `experimental.agentUpgrade: false`**: otherwise `next dev` writes a `frontend/AGENTS.md` into the repository through the mounted folder. The trial showed that both are needed.
- **`next-env.d.ts` is no longer tracked**: version 16 writes different content for `dev` and `build`, so it would keep showing up as changed. The type check passes without it.
- **`tsconfig.json`**: Next.js rewrites `jsx` and `include`. Both changes are committed.

Turbopack becomes the default for `dev` and `build`. It stays on, since both worked in the trial.

### Node 24

Node 22 ends in April 2027. Node 24 is supported until 2028-04-30 and is the version used in the trial. Node 26 lasts a year longer but became LTS only two months ago.

### Recharts 3 as the last, separate step

It has no known advisory, but version 2 will not receive a fix if one appears. It is also the only step that can change what users see, so it gets its own commit and a visual check. It needs `react-is` as a direct dependency, at the same major version as React.

Version 3 lists series in the order they were added, so a benchmark switched on later moved to the end of the tooltip. The chart now always contains every benchmark and hides the ones that are off. One difference remains: where lines cross, a benchmark switched on later is painted on top.

### Commit the lock file and use `npm ci`

It is ignored today to avoid noise for people using other package managers. Reproducible installs matter more, and CI cannot check versions it does not know. The fallback to `npm install` in the Dockerfile goes away, because it would hide a missing lock file. Minimum versions in `package.json` are raised to the fixed releases as well.

### Vulnerability check plus weekly updates

`npm audit --audit-level=high` runs in CI. On its own it would have missed the Next.js advisories, so Dependabot also proposes new versions weekly, with minor and patch updates grouped into one pull request. Failing on moderate advisories was rejected: it would block unrelated work too often.

### Remove the `/api/backend` proxy

Nothing in the source uses it, and in Docker it points at the frontend container itself. It also makes `next build` fail when `NEXT_PUBLIC_API_URL` is not set, which CI would have to work around.

## Risks / Trade-offs

- [Charts look or behave differently with Recharts 3] → a person compares both charts before and after, in a commit that can be reverted alone. The allocation legend is drawn by the app, so the new default legend sorting does not affect it.
- [The container keeps the old packages from its volume] → use `make clean-rebuild`, document it in `README.md`, and check the versions inside the running container.
- [A new advisory makes CI fail on unrelated pull requests] → intended for high and critical only. The fix is usually a Dependabot pull request.
- [Dependabot may be off by default because this repository is a fork] → a human task enables it and confirms the first run.
- [The build downloads the Inter font from Google] → already the case today. If it makes CI unreliable, store the font locally in a later change.

## Migration Plan

1. Commit each task group separately, in order.
2. On an existing installation, run `make clean-rebuild`. The database volume is not touched.
3. To go back, revert the commit and run `make clean-rebuild` again.

`NEXTAUTH_*` lines left in a personal `.env` are ignored and can be deleted.
