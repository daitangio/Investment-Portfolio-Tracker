# Proposal

## Why

The frontend runs on software that is out of support or about to be: Node 20 ended on 2026-04-30, and Next.js 15 gets security releases only until 2027-01-31. The installed Next.js 15.5.29 is affected by eight advisories published on 2026-12-15 that `npm audit` does not report, and the lock file is git-ignored, so nobody can tell which versions a given install contains.

None of the known advisories appears exploitable in this app today (see design.md). The goal is to get back onto supported versions before that changes, with fewer packages to watch.

## What Changes

- 12 unused packages are removed: six `@radix-ui/*`, `next-auth` (a beta), `framer-motion`, `date-fns`, `tailwind-merge`, `eslint` and `eslint-config-next`. This removes the critical `cross-spawn` and the low `minimatch` findings and roughly halves the installed packages (617 to 320 lock file entries, with the upgrades below).
- **BREAKING** `npm run lint` is removed. It has no ESLint configuration, so it never checked anything, and Next.js 16 drops `next lint`.
- The unused `NEXTAUTH_URL` and `NEXTAUTH_SECRET` settings are removed.
- Axios goes from 1.21.1 to 1.23.0, and the remaining packages to their latest compatible versions.
- Next.js goes from 15 to 16, and Recharts from 2 (no longer maintained) to 3.
- **BREAKING** The frontend image and CI use Node 24 instead of Node 20.
- The unused `/api/backend/*` proxy in `next.config.ts` is removed.
- `frontend/package-lock.json` is committed, and Docker and CI install exactly what it lists.
- CI also builds the frontend and fails on high or critical advisories. Dependabot proposes npm updates every week, which also covers fixes that `npm audit` does not know about.

## Capabilities

### New Capabilities

- `frontend-dependencies`: how frontend packages are pinned, kept on supported versions and checked for known vulnerabilities.

### Modified Capabilities

- `continuous-integration`: the checks on every change also include the frontend build and the vulnerability check.

## Impact

- **Frontend**: `package.json`, `package-lock.json` (new in git), `next.config.ts`, `tsconfig.json`, `next-env.d.ts` (no longer tracked), `Dockerfile`. The only component change is in `PortfolioValueChart.tsx`, to keep the order of benchmarks with Recharts 3.
- **Operations**: `docker-compose.yml`, `Makefile`, `.env.example`, `.gitignore`, `.github/workflows/ci.yml`, new `.github/dependabot.yml`, `README.md`, `AGENTS.md`.
- **Existing installations**: the `frontend_node_modules` Docker volume keeps the old packages, so `make rebuild` alone does not apply the upgrade.
- **Backend**: none.
- **Out of scope**: major upgrades without a security reason (Tailwind 4, TypeScript 7, lucide-react 1, react-dropzone 20), Python packages, running a production build in Docker, and the JWT in localStorage.
