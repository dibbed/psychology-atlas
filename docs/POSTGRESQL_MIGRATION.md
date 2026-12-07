# PostgreSQL 17 Primary Runtime & Migration Guide

Psychology Atlas uses **PostgreSQL 17** (`DB_ENGINE=postgresql` with `psycopg` v3) as its primary application database. Missing or unreachable PostgreSQL settings fail closed rather than silently falling back to SQLite. Isolated SQLite mode remains strictly opt-in (`DB_ENGINE=sqlite` and `SQLITE_PATH`) for CI and disposable test scripts.

[Getting started](GETTING_STARTED.md) · [Local operations](LOCAL_OPERATIONS.md) · [Release readiness](RELEASE_READINESS.md)

This is a maintenance and migration guide, not a production approval. A fresh local demo does not need a canonical database transfer.

## 1. Local & Production Environment Configuration

Configure `backend/.env` using `backend/.env.example`:

- Required PostgreSQL settings: `DB_ENGINE=postgresql`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`.
- Recommended runtime & test settings: `POSTGRES_CONN_MAX_AGE=60` (`CONN_HEALTH_CHECKS=True` is always enabled in `backend/config/settings.py`), `POSTGRES_TEST_DB=test_psychology_atlas` (must begin with `test_` to satisfy multi-instance safety assertions), and optional `POSTGRES_SSLMODE`.
- Never commit `backend/.env`, credentials, SQLite snapshots, or `.local-runtime/` artifacts.

On Windows local development, `scripts/pg_local.ps1` manages a loopback-only (`127.0.0.1`) PostgreSQL 17 cluster stored under `.local-runtime/pg17/`:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action status
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action start
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action backup
```

## 2. Canonical SQLite-to-PostgreSQL Migration Procedure

1. **Back up and verify the SQLite source first (unchanged source invariant):**
   - Stop writers, create an online backup via `sqlite3.Connection.backup()`, record the SHA-256 digest, and verify `PRAGMA integrity_check` (`[('ok',)]`) and `PRAGMA foreign_key_check` (`[]`).
2. **Apply the full schema migration chain to the empty target PostgreSQL database:**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe manage.py check --fail-level WARNING
   .\.venv\Scripts\python.exe manage.py migrate --noinput
   .\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
   ```
3. **Dry-run and execute atomic data transfer (`0087_w14_privacy_erase_retention`):**
   ```powershell
   .\.venv\Scripts\python.exe manage.py migrate_sqlite_to_postgres --source data\psychology_atlas.sqlite3
   .\.venv\Scripts\python.exe manage.py migrate_sqlite_to_postgres --source data\psychology_atlas.sqlite3 --apply --report ..\.local-runtime\pg_migration_report.json
   ```
   `migrate_sqlite_to_postgres` validates source integrity/foreign keys, enforces schema & migration parity (`132` migrations across `201` managed tables), refuses duplicate imports into populated PostgreSQL targets, transfers all rows atomically (`SET CONSTRAINTS ALL DEFERRED` -> `IMMEDIATE`), synchronizes PostgreSQL `pg_get_serial_sequence` cursors, and checks normalized per-table SHA-256 digests and all `369` validated foreign keys.
4. **Re-verify parity against the same source snapshot before accepting cutover:**
   ```powershell
   .\.venv\Scripts\python.exe manage.py migrate_sqlite_to_postgres --source data\psychology_atlas.sqlite3 --verify-only
   ```
   Exact source/target parity is expected immediately after transfer. Legitimate writes after cutover change the target; do not overwrite or reverse them simply to obtain matching digests.
5. **Analyze PostgreSQL statistics and rehearse dump/restore:**
   - Run `ANALYZE` against the migrated PostgreSQL database and test `pg_dump -Fc` + `pg_restore --exit-on-error --single-transaction` against a disposable database (`scripts\pg_local.ps1 -Action restore -BackupFile <dump> -TargetDb <temp_db>`), then clean up with `-Action drop-db`.

## 3. Rollback Procedure

Because the canonical SQLite database (`backend/data/psychology_atlas.sqlite3`) and pre-migration snapshot remain untouched:

1. Stop or quiesce application writers and create a verified pre-rollback PostgreSQL `pg_dump` backup (`scripts\pg_local.ps1 -Action backup`). Identify and reconcile post-cutover writes before switching engines; the old SQLite snapshot does not contain them.
2. Explicitly set `DB_ENGINE=sqlite` and `SQLITE_PATH=./data/psychology_atlas.sqlite3` in `backend/.env` (restoring from the pre-migration verified backup if needed), or restore an earlier PostgreSQL dump into a clean target database.
3. Verify `python manage.py check --fail-level WARNING`, schema state, data integrity and application health endpoints before resuming traffic. Test the rollback in a disposable environment first; preserve both data histories and obtain explicit authorization before a live cutover.
