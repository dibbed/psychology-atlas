# Psychology Atlas documentation

Start with the [project overview](../README.md). Keep current instructions separate from historical acceptance evidence.

## Development

- [Architecture](ARCHITECTURE.md): backend/UI and ownership boundaries.
- [Engineering decisions](ENGINEERING.md): design trade-offs and verification.
- [PostgreSQL migration](POSTGRESQL_MIGRATION.md): database portability.
- [CI](../.github/workflows/ci.yml): reproducible checks, including curated dataset validation on disposable databases.
- [Project specification](../PROJECT_SPEC.md): design reference, not proof of current implementation.

From a fresh development environment, run the following in `backend` with the virtual environment active and disposable SQLite paths configured:

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test atlas --noinput
```

Set `SQLITE_PATH` and `SQLITE_TEST_PATH` to separate disposable locations. Never run seed, migration or publication commands against an existing database without an authorized backup and migration plan.

From `frontend`: `npm ci`, `npm run typecheck`, `npm run build`. The CI workflow is the authority for exact additional checks.

## Documentation map

- [v1.0.0 release notes](RELEASE_NOTES_v1.0.0.md): summary of implemented v1.0.0 features, migrations, and external release boundaries.
- [P22 release handoff and rollback runbook](v1.0-p22-release-handoff.md): operator runbook, rollback procedure, and verification evidence.
- [Account recovery architecture](cms-account-recovery.md): target-account recovery adapter contract and fail-closed defaults.
- [Acceptance evidence ledger](v1.0-p20-acceptance-evidence-ledger.md): scenario and operations acceptance matrix (`A01–A48` / `OP01–OP34`).

## Local canonical runtime, migrations and admin access (PowerShell)

When running against an existing local SQLite database (`backend/data/psychology_atlas.sqlite3`), verify pending migrations first instead of deleting, flushing, or recreating the database (outdated schemas return HTTP `503 DATABASE_SCHEMA_OUTDATED` on unmigrated tables instead of auto-migrating):

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py showmigrations --plan | Select-String '^\[ \]'
# Back up backend\data\psychology_atlas.sqlite3 before applying any pending migrations:
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

In a second terminal (`frontend`):

```powershell
cd frontend
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api"
npm run dev -- --hostname 127.0.0.1
```

- **Expected unauthenticated `/api/admin/me/` `403`:** Before signing in, `/admin-console` probes `GET /api/admin/me/` and receives `403 UNAUTHENTICATED` so it can render the login form cleanly.
- **CMS and Django `/admin/` authentication:** Open `/admin-console` on the same hostname you intend to use for Django Admin (`http://localhost:3000/admin-console` for `http://localhost:8000/admin/`, or `http://127.0.0.1:3000/admin-console` for `http://127.0.0.1:8000/admin/`). Session cookies do not cross between `localhost` and `127.0.0.1`, and `/admin/` requires both verified MFA and an active CMS `AdminSession` (direct `/account/login/?next=/admin/` without a CMS session fails closed with `403 CMS_SESSION_REQUIRED`).
- **Owner MFA setup and offline recovery:** If `atlas-owner` has no TOTP device enrolled yet, enter password on `/admin-console`, click **تنظیم دومرحله‌ای را در پنجرهٔ جدید انجام دهید** (`/account/two_factor/setup/`), finish enrollment, and click **تکمیل ورود پس از تنظیم MFA** (`/api/admin/auth/complete/`). For offline password or MFA recovery on a backed-up local database, use `.\.venv\Scripts\python.exe manage.py changepassword atlas-owner` and `.\.venv\Scripts\python.exe manage.py cms_recover_owner --user-id <id> --reason <ticket> --identity-verified`.

## Scientific data and historical records

- [Brain attribution and publication dataset](research/brain/v0.9.2c/README.md)
- [Assessment dataset](research/assessments/v0.9.4/README.md)
- [Changelog](../CHANGELOG.md)
- [Historical implementation and API reference](README-history.md)
- [Repository operations](PUBLIC_REPOSITORY_OPERATIONS.md)

Dated handoffs, browser reports and v1.0 milestone files remain in this directory. Treat them as evidence for their specific source and test environment, not as current release status.
