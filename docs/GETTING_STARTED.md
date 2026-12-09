# Getting started

[Project home](../README.md) · [راهنمای فارسی](USER_GUIDE_FA.md) · [Developer guide](DEVELOPMENT.md)

This guide is for authorized local evaluation of Psychology Atlas v1.4.0. There is no verified public application URL. Read the [usage notice](../README.md#usage-notice--attribution) before reusing the source.

## Choose a local environment

| Option | Best for | Database |
| --- | --- | --- |
| Isolated demo | Exploring the interface and learning features | Temporary SQLite file, explicitly selected |
| Full development | Database integration, locking, concurrency and maintenance | PostgreSQL 17 |

Requirements: Git, Python 3.12 or newer, Node.js 22 (the CI-tested version), npm, and access to the authorized source checkout. PostgreSQL 17 is required for the full runtime, not the isolated demo.

## 1. Start an isolated demo

Open a terminal at the repository root. These commands create a fresh temporary database; they do not import or modify an existing canonical database.

### Windows (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DEBUG = "1"
$env:DB_ENGINE = "sqlite"
$env:SQLITE_PATH = Join-Path $env:TEMP ("atlas-demo-" + [guid]::NewGuid().ToString("N") + ".sqlite3")
$env:CMS_ARTIFACT_ROOT = Join-Path $env:TEMP ("atlas-artifacts-" + [guid]::NewGuid().ToString("N"))
$env:SECURE_SSL_REDIRECT = "0"
$env:SESSION_COOKIE_SECURE = "0"
$env:CSRF_COOKIE_SECURE = "0"
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py seed_mvp
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

### macOS / Linux (Bash or Zsh)

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export DEBUG=1 DB_ENGINE=sqlite
demo_dir="$(mktemp -d)"
export SQLITE_PATH="$demo_dir/atlas-demo.sqlite3"
export CMS_ARTIFACT_ROOT="$demo_dir/artifacts"
export SECURE_SSL_REDIRECT=0 SESSION_COOKIE_SECURE=0 CSRF_COOKIE_SECURE=0
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py seed_mvp
.venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
```

Use these insecure HTTP settings only on the local loopback demo. Keep the terminal open. Stop and investigate if any command fails; do not proceed with a partially migrated database.

## 2. Open the frontend

Open another terminal at the repository root.

Windows:

```powershell
cd frontend
npm ci
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api"
npm run dev -- --hostname 127.0.0.1
```

macOS / Linux:

```bash
cd frontend
npm ci
export NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api
npm run dev -- --hostname 127.0.0.1
```

Visit [http://127.0.0.1:3000](http://127.0.0.1:3000). Start with Concepts, Disorders, Search or Study. Choose a reading theme in the header.

Keep the frontend and backend on the same hostname (do not mix localhost and 127.0.0.1), particularly for CMS authentication.

## 3. Understand demo content

The seed covers the core atlas and learner activities. The DSM reference and chronology require separately provisioned source data. Brain and Assessment curated publication fixtures are separate packages and are not necessary for the basic demo. Empty states do not imply that a route is broken.

Do not seed, flush, publish or import into a canonical or production database merely to fill the UI. Authorized maintainers can follow the dataset-specific documentation for disposable fixture validation: [Brain](research/brain/v0.9.2c/README.md) and [Assessments](research/assessments/v0.9.4/README.md).

## 4. Use PostgreSQL for full development

Install PostgreSQL 17 and configure a dedicated local database and application role. Copy `backend/.env.example` to an untracked `backend/.env` only if no existing environment file would be overwritten. Set `DB_ENGINE=postgresql`, the database name, user, password, host and actual port. Use a separate test database whose name begins with `test_`.

The repository example uses a Windows local cluster on port 55432; a standard PostgreSQL installation may use 5432. Confirm the port rather than assuming it.

For an empty authorized development database, apply migrations, then seed only if the database is intentionally a disposable fixture. For existing data, read the [migration guide](POSTGRESQL_MIGRATION.md) and [local operations guide](LOCAL_OPERATIONS.md) before making any changes.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| PostgreSQL configuration incomplete | Set the required PostgreSQL variables, or explicitly select the temporary SQLite demo. There is no automatic fallback. |
| Database schema outdated (HTTP 503) | Confirm the intended database and migration plan before applying migrations. |
| Frontend cannot fetch data | Verify the backend is listening on 127.0.0.1:8000 and the frontend API URL ends in /api. |
| CMS returns 403 before login | This can be the expected unauthenticated response; use the documented MFA flow. |
| Empty DSM or Assessments | The demo does not include every governed corpus; do not bypass rights or approval gates. |
| Port already in use | Stop only your own demo process or select a different local port and update both origins consistently. |

When finished, stop each demo server with Ctrl+C. Temporary data can be removed after confirming that no process is using it and that it is not the canonical database.

Next: [user guide](USER_GUIDE.md) · [developer guide](DEVELOPMENT.md) · [local operations](LOCAL_OPERATIONS.md).
