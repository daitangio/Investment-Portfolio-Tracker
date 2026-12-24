# Tasks

## 1. Remove unused packages and apply available fixes

- [x] 1.1 Remove the 12 unused packages listed in proposal.md and the `lint` script from `frontend/package.json`, keeping the `eslint-disable` comment in `IspImportPanel.tsx` because `add-frontend-linter` uses it; verify no import of them remains and `make type-check` passes.
- [x] 1.2 Remove `NEXTAUTH_URL` and `NEXTAUTH_SECRET` from `docker-compose.yml`, `Makefile` and `.env.example`, including the comment about `FRONTEND_PORT`; verify `git grep -i nextauth` finds only `LOG.md` and `openspec/`, and `docker compose config` succeeds.
- [x] 1.3 Update the remaining packages within their current major versions and raise the minimum versions of `next` (15.5.31) and `axios` (1.23.0); verify `npm audit` reports 0 vulnerabilities and `next build` passes.

## 2. Reproducible installs on Node 24

- [x] 2.1 Stop ignoring `frontend/package-lock.json` and add it to git; verify `git check-ignore` no longer matches it and `npm ci` succeeds from a clean copy.
- [x] 2.2 Use `node:24-alpine` and plain `npm ci` in every stage of `frontend/Dockerfile`; verify the development image builds, and that the build fails when `package.json` lists a package missing from the lock file.
- [x] 2.3 Document in `README.md` that package upgrades need `make clean-rebuild`, and why; verify that after running it on a disposable stack the container has Node 24 and the Next.js version from the lock file.

## 3. Next.js 16

- [x] 3.1 Upgrade `next` to the latest 16.5 release (16.5.3 or later) and commit the `tsconfig.json` changes it makes; verify the type check and `next build` pass.
- [x] 3.2 In `next.config.ts`, remove the `/api/backend` rewrite, build `allowedDevOrigins` from `CORS_ORIGINS`, and turn off `agentRules` and `experimental.agentUpgrade`; pass `CORS_ORIGINS` to the frontend in `docker-compose.yml`. Verify `next build` passes without `NEXT_PUBLIC_API_URL`, and that `next dev` serves a `/_next/` script to a listed origin, answers 403 to an unlisted one, and creates no `frontend/AGENTS.md`.
- [x] 3.3 Stop tracking `frontend/next-env.d.ts` and ignore it; verify `git status` stays clean after running both `next dev` and `next build`.
- [x] 3.4 Update the Next.js version in `README.md` and `AGENTS.md`, and the `CORS_ORIGINS` comment in `.env.example`; verify no mention of Next.js 15 remains outside `LOG.md` and `openspec/`.

## 4. Recharts 3

- [x] 4.1 Upgrade `recharts` to 3 and add `react-is` 19; verify the type check and `next build` pass and `npm ls` reports no peer dependency problems.
- [x] 4.2 Open the dashboard in a browser with sample data, before and after the upgrade; verify that both charts match, including tooltips, turning benchmarks on and off, slice colours and legend order, with no new console errors.

## 5. Keep it that way

- [x] 5.1 In the frontend job of `.github/workflows/ci.yml`, use Node 24, `npm ci`, `npm run build`, the type check and `npm audit --audit-level=high`; verify the same commands pass in a clean `node:24` container, and that the audit step fails with the old lock file (critical `cross-spawn`).
- [x] 5.2 Add `.github/dependabot.yml` for npm in `/frontend`, weekly, with minor and patch updates grouped; verify it against the Dependabot configuration schema.
- [x] 5.3 Update the CI descriptions in `README.md` and `AGENTS.md`; verify they list the same frontend checks as the workflow.

## 6. Integration checks

- [x] 6.1 Run `make test`, `make type-check`, `npm audit` and `openspec validate harden-frontend-dependencies --strict`; verify all pass and `npm audit` reports 0 vulnerabilities.
- [x] 6.2 Human task: run `make clean-rebuild` on the real installation, log in, and check the dashboard, advisor, tax, transactions and import pages, including one file upload by drag and drop.
