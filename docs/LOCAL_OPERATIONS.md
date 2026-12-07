# Local runtime and operations

[Documentation home](README.md) · [Getting started](GETTING_STARTED.md) · [PostgreSQL migration](POSTGRESQL_MIGRATION.md)

This guide is for authorized maintainers of a local installation. It is not a production deployment runbook or permission to operate on someone else's data.

## Start an existing PostgreSQL installation

Check that `backend/.env` points to the intended database and that a current verified backup exists. Never delete, flush, recreate or reseed canonical data as a troubleshooting shortcut.

From the repository root, for a Windows cluster already provisioned with the repository script:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action status
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action start
powershell -ExecutionPolicy Bypass -File scripts\pg_local.ps1 -Action backup
```

Then check configuration and migration status from `backend/`:

```powershell
.\.venv\Scripts\python.exe manage.py check --fail-level WARNING
.\.venv\Scripts\python.exe manage.py showmigrations --plan
```

If migrations are pending, confirm the target, backup, compatibility and maintenance plan before applying `manage.py migrate --noinput`. Outdated schemas fail closed rather than automatically changing the database.

Start the backend:

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

In a second terminal at the repository root:

```powershell
cd frontend
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api"
npm run dev -- --hostname 127.0.0.1
```

Use the [getting started guide](GETTING_STARTED.md) for a fresh isolated demo or dependency installation.

## CMS sign-in and MFA

1. Open `/admin-console` on your local frontend. The initial `GET /api/admin/me/` can return `403 UNAUTHENTICATED`; that is expected before authentication.
2. Sign in with an authorized editorial account. If MFA enrollment is required, use the displayed setup action to open `/account/two_factor/setup/`, enroll TOTP and complete the CMS sign-in.
3. Django Admin at `/admin/` requires both verified MFA and an active CMS AdminSession. Direct login without the required CMS session can correctly return `403 CMS_SESSION_REQUIRED`.

Use the same hostname for both origins. Cookies do not cross between localhost and 127.0.0.1.

## Recovery

Offline password or owner MFA recovery requires independently verified identity, explicit authorization and a backup. Authorized local operators can inspect the commands with `manage.py changepassword --help` and `manage.py cms_recover_owner --help`; do not run recovery on an account without a verified identity and audit reason.

Target-account recovery remains disabled until its real verified delivery-channel adapter is approved. See [account recovery contract](cms-account-recovery.md). Never deploy the synthetic QA adapter.

## Backup and readiness

Use the [migration and backup guide](POSTGRESQL_MIGRATION.md) to create and rehearse a restore against a separate target. Before a live rollout, follow [release readiness](RELEASE_READINESS.md) and the existing governance gates. A GitHub release is not permission to deploy publicly.
