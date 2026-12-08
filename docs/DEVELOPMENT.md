# Developer guide

[Documentation home](README.md) · [Getting started](GETTING_STARTED.md) · [Architecture](ARCHITECTURE.md)

Use the current source, migration state, tests and CI as implementation evidence. Psychology Atlas v1.3.0 uses PostgreSQL 17 as its default runtime and SQLite only as an explicit isolated fixture option.

## Repository map

| Path | Purpose |
| --- | --- |
| `frontend/app/` | Next.js routes, layout, domain and CMS pages |
| `frontend/components/` | Shared components, explorers, study tools and CMS interface |
| `frontend/styles/` | Semantic design tokens and reusable component styles |
| `frontend/lib/` | API contracts, authentication and shared client logic |
| `backend/config/` | Django settings, root URLs and application configuration |
| `backend/atlas/` | Domain models, REST views, services, management commands, tests and migrations |
| `scripts/` | Integration verification, browser QA and local database operations |
| `docs/` | Current guides, scientific attribution and versioned engineering evidence |
| `.github/workflows/` | CI, CodeQL and dependency review |

## Runtime boundaries

The frontend communicates with Django via HTTP/JSON. PostgreSQL is the authoritative primary database. The public atlas, learner accounts and privileged CMS have different authorization and publication boundaries. Keep learner-owned data scoped to the current user, preserve scientific references, and do not bypass review or rights gates.

## Backend checks

Run from `backend/` with the authorized virtual environment active and a disposable test database selected.

```bash
python manage.py check --fail-level WARNING
python manage.py makemigrations --check --dry-run
python manage.py test atlas --noinput
python ../scripts/cms_p20_model_inventory.py --check
```

Use `POSTGRES_TEST_DB=test_psychology_atlas` or an isolated `SQLITE_TEST_PATH`; never target the canonical database with destructive fixtures. PostgreSQL covers locking and concurrency behavior that SQLite cannot reproduce. The [CI workflow](../.github/workflows/ci.yml) contains the authoritative test matrix and setup.

## Frontend checks

Run from `frontend/`:

```bash
npm ci
npm run typecheck
node components/cms/CmsDomains.test.cjs
node --test components/cms/CmsJobs.test.cjs
node --experimental-strip-types app/assessments/assessment.selfcheck.mjs
npm run build
```

The app uses Next.js 16, React 19 and TypeScript. Preserve shared design tokens, self-hosted fonts, Persian RTL, keyboard focus, light/dark contrast, URL state and responsive reflow. Prefer evidence-based targeted changes over generic redesigns.

## Browser verification

The [frontend QA report](ui/FRONTEND_QA_v1.2.0.md) describes the release's browser matrix, accessibility sample, environment, measured performance and reproducible focused suite. Use the existing harnesses with disposable data and synthetic users. Browser tests may create accounts and modify fixtures; do not point them at production.

When reporting results, separate all-route entry coverage from fully authenticated workflow coverage. Record browser engines, viewport widths, theme, test revision, actual failures, skips and untested areas.

## Configuration and dependencies

- Backend dependencies: [requirements.txt](../backend/requirements.txt).
- Frontend dependencies: [package.json](../frontend/package.json) and [lockfile](../frontend/package-lock.json).
- Backend environment template: [.env.example](../backend/.env.example).
- Local runtime and backups: [PostgreSQL guide](POSTGRESQL_MIGRATION.md).
- Current release gate scope: [release readiness](RELEASE_READINESS.md).

Keep credentials, environment files, private artifacts and database snapshots untracked. Do not copy real user or health data into screenshots or test fixtures.

## Make a change

Read the [contribution guide](../CONTRIBUTING.md) and obtain the necessary permission before modifying or reusing the source. Keep work on a focused branch, add relevant regression coverage, verify the diff and report what was actually tested. Required CI and code review must pass before integration into main.

Useful references: [engineering decisions](ENGINEERING.md) · [design system](ui/DESIGN_SYSTEM.md) · [security policy](../SECURITY.md).
