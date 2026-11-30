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

## Scientific data and historical records

- [Brain attribution and publication dataset](research/brain/v0.9.2c/README.md)
- [Assessment dataset](research/assessments/v0.9.4/README.md)
- [Changelog](../CHANGELOG.md)
- [Historical implementation and API reference](README-history.md)
- [Repository operations](PUBLIC_REPOSITORY_OPERATIONS.md)

Dated handoffs, browser reports and v1.0 milestone files remain in this directory. Treat them as evidence for their specific source and test environment, not as current release status.
