# Psychology Atlas documentation

Start with the [project overview](../README.md). Keep current instructions separate from historical acceptance evidence.

## Development

- [Architecture](ARCHITECTURE.md): backend/UI and ownership boundaries.
- [Engineering decisions](ENGINEERING.md): design trade-offs and verification.
- [PostgreSQL 17 migration & operations](POSTGRESQL_MIGRATION.md): primary PostgreSQL 17 setup, SQLite transfer, `pg_dump`/`pg_restore`, and rollback.
- [CI](../.github/workflows/ci.yml): reproducible checks, including curated dataset validation on disposable databases.
- [Project specification](../PROJECT_SPEC.md): design reference, not proof of current implementation.

From a fresh development environment targeting PostgreSQL 17 (or explicitly setting `DB_ENGINE=sqlite` and disposable `SQLITE_PATH` / `SQLITE_TEST_PATH`), run the following in `backend` with the virtual environment active:

```sh
python manage.py check --fail-level WARNING
python manage.py makemigrations --check --dry-run
python manage.py test atlas --noinput
```

Set `POSTGRES_TEST_DB=test_psychology_atlas` (or an isolated `SQLITE_TEST_PATH` when `DB_ENGINE=sqlite`). Never run seed, migration, transfer, or publication commands against a live primary database without an authorized backup and migration plan.

From `frontend`: `npm ci`, `npm run typecheck`, `npm run build`. The CI workflow is the authority for exact additional checks.

## Documentation map

- [v1.2.0 release notes](RELEASE_NOTES_v1.2.0.md): UI/UX redesign, Light/Dark design tokens, self-hosted fonts, WCAG 2.2 AA & CWV improvements.
- [Design system specification](ui/DESIGN_SYSTEM.md) and [v1.2.0 baseline audit](ui/UI_UX_AUDIT_v1.2.0.md): three-layer palette, contrast matrix, typography, and remediation ledger.
- [v1.1.0 release notes](RELEASE_NOTES_v1.1.0.md): PostgreSQL 17 primary database switch, asset hardening, compatibility, and rollback notes.
- [v1.0.0 release notes](RELEASE_NOTES_v1.0.0.md): summary of implemented v1.0.0 features, migrations, and external release boundaries.
- [P22 release handoff and rollback runbook](v1.0-p22-release-handoff.md): operator runbook, rollback procedure, and verification evidence.
- [Account recovery architecture](cms-account-recovery.md): target-account recovery adapter contract and fail-closed defaults.
- [Acceptance evidence ledger](v1.0-p20-acceptance-evidence-ledger.md): scenario and operations acceptance matrix (`A01–A48` / `OP01–OP34`).

## Local PostgreSQL runtime, backups and admin access (PowerShell)

PostgreSQL 17 (`DB_ENGINE=postgresql`) is the primary local runtime configured in `backend/.env` (using the local cluster managed by [pg_local.ps1](../scripts/pg_local.ps1)). Before starting the app or running migrations, confirm the database status, schema state, and read-only backups rather than deleting, flushing, or recreating data (outdated schemas fail closed with HTTP `503 DATABASE_SCHEMA_OUTDATED` instead of auto-migrating):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action status
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action start
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action backup

cd backend
.\.venv\Scripts\python.exe manage.py check --fail-level WARNING
.\.venv\Scripts\python.exe manage.py showmigrations --plan | Select-String '^\[ \]'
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
