# Psychology Atlas v1.1.0 Release Notes

- **Version:** `1.1.0` (PostgreSQL 17 Primary Database Migration & Runtime Hardening; builds cleanly on preserved `v1.0.0`)
- **Schema baseline:** `0087_w14_privacy_erase_retention` (`201` managed runtime tables, `132` Django migrations, `369` validated foreign keys)
- **Integration status:** PostgreSQL 17 is now the primary runtime database (`DB_ENGINE=postgresql`) with verified lossless migration from the canonical SQLite database. Live production deployment (`W22-03`), destructive privacy enablement (`G06`), and independent scientific/legal publication approvals (`G05`, `G07`, `G12`) remain externally gated.

> **Educational disclaimer:** Psychology Atlas is an educational study platform. It is not a medical device, diagnostic system, questionnaire scoring service, or substitute for qualified clinical care.

---

## Highlights in v1.1.0

### 1. PostgreSQL 17 Primary Runtime Architecture
- Configured `PostgreSQL 17` (`psycopg[binary]>=3.2,<4`) as the default runtime database in `backend/config/settings.py` and `backend/.env.example` with `CONN_HEALTH_CHECKS=True`, configurable `POSTGRES_CONN_MAX_AGE`, optional `POSTGRES_SSLMODE`, and `POSTGRES_TEST_DB=test_psychology_atlas`.
- Enforced fail-closed startup when PostgreSQL credentials are incomplete or the PostgreSQL server is unreachable (never falling back silently to SQLite).
- Preserved isolated `DB_ENGINE=sqlite` support explicitly for CI SQLite jobs and disposable browser QA harnesses (`scripts/*.cjs`).

### 2. Repeatable Canonical SQLite-to-PostgreSQL Data Transfer & Parity Checks
- Added `python manage.py migrate_sqlite_to_postgres` supporting dry-run validation, duplicate-import prevention, atomic topological transfer with deferred/immediate FK verification, `pg_get_serial_sequence` resynchronization, `--verify-only` normalized SHA-256 per-table checks, and machine-readable verification reports.
- Added `scripts/pg_local.ps1` for local PostgreSQL 17 lifecycle management (`start`, `stop`, `status`), custom-format `pg_dump` backups with SHA-256 checksums, `pg_restore --exit-on-error --single-transaction` verification, and safe temporary-database teardown (`drop-db`).

### 3. Self-Hosted Asset & Authentication Polish
- Added `frontend/app/favicon.ico` matching the platform SVG icon so public, learner, CMS, and `/account/two_factor/` navigations no longer emit console `/favicon.ico` 404 errors.
- Added `backend/atlas/templates/two_factor/_base.html` providing self-hosted Persian/RTL layout and inline SVG icon without external `cdnjs.cloudflare.com` script or stylesheet dependencies.

---

## Migration & Compatibility Notes

- **Canonical Data Preservation:** Migrating from `v1.0.0` canonical SQLite (`0087_w14_privacy_erase_retention`) transfers all `201` managed model tables (`25,097` rows) plus all `132` `django_migrations` entries (`25,229` total rows), preserving user IDs, password hashes, permissions, Persian text, JSON payloads, decimals, booleans, timezone-aware timestamps, and sequences without modifying the original SQLite file.
- **Canonical Assessments State:** The migrated canonical database intentionally keeps `0` `AssessmentInstrument` rows because `seed_mvp` excludes curated assessments and `publish_curated_assessments --apply` requires human scientific/rights authorization (`G05`/`G07`). The legitimate import, dry-run, idempotent publication, and audit workflows are verified on disposable restored PostgreSQL copies.
- **Compatibility Note (`DB_ENGINE`):** Environments upgraded from `v1.0.0` that previously omitted `DB_ENGINE` must now configure PostgreSQL environment variables (`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`) or explicitly set `DB_ENGINE=sqlite` if intentionally running a disposable SQLite fixture.
- See [PostgreSQL 17 Primary Runtime & Migration Guide](POSTGRESQL_MIGRATION.md) for step-by-step migration, `pg_dump`/`pg_restore`, and rollback instructions.

---

## Known Limitations & External Release Gates (`cms_release_gate`)

While PostgreSQL physical schema parity (`201` tables, `1,942` columns, `1,547` NOT NULLs, `35` unique constraints, `369` foreign keys) and local worker/backup drills pass against PostgreSQL 17, `python manage.py cms_release_gate` remains intentionally fail-closed (`RELEASE_BLOCKED`) pending external human/infrastructure approvals:

- Target production owner MFA identity provisioning (`G01`) and HTTPS/TLS/secrets/CSRF deployment configuration (`G02`)
- Target supervised daemon worker & private artifact storage adapters (`G03`), shared multi-instance cache topology (`G04`), and representative production RPO/RTO backup rehearsal (`G08`)
- Independent scientific/rights sign-off (`G05`), privacy erasure/retention legal approval (`G06`), target publication authorization (`G07`), SLA telemetry (`G10`), non-Chrome browser matrix acceptance, and explicit human rollout authorization (`G12`)
