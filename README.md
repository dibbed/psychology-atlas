# Psychology Atlas

A Persian-first, right-to-left learning platform for psychology students. It connects scientific concepts, disorders, therapies, brain anatomy and assessment metadata with interactive study tools.

اطلس روان‌شناسی، یک وب‌اپ فارسی برای مطالعه، مرور و کشف ارتباط میان مفاهیم روان‌شناسی است.

[![CI](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml)
[![CodeQL](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml)
[![Releases](https://img.shields.io/github/v/release/dibbed/psychology-atlas)](https://github.com/dibbed/psychology-atlas/releases)

## What you can explore

- Concepts, disorders, symptoms, therapies, techniques and cognitive distortions.
- Psychologists, theories, historical timeline, Brain Atlas and Assessments Atlas.
- Global search and a knowledge graph connecting related records.
- Flashcards, quizzes, branching educational cases, study planning and progress tracking.
- A separate editorial CMS under development for source tracking, review and controlled publication.

Assessment records are educational metadata, not questionnaires or diagnostic scoring. The platform is not a medical device, a substitute for professional care or a clinical decision system.

## Demo

![Psychology Atlas home page](docs/images/home.png)

[Concepts browser screenshot](docs/images/concepts.png). Captured locally on 2026-11-30 from an existing production build of a separate local v1.0 development checkout, backed by a fresh disposable SQLite database seeded with `seed_mvp`. These screenshots are not evidence of deployment or the complete curated dataset.

## Architecture

```mermaid
flowchart LR
    UI["Next.js / React · Persian RTL"] --> API["Django REST API"]
    API --> S["Learning and editorial services"]
    S --> ORM["Django ORM"]
    ORM --> DB["SQLite or PostgreSQL"]
    API --> P["Public content projections"]
```

Python 3.12, Django REST Framework, Next.js, React and TypeScript. The backend owns user-data scoping and educational scoring; the UI does not access the database directly. Scientific content, editorial drafts and personal learning records have distinct lifecycles. See [architecture](docs/ARCHITECTURE.md) and [engineering decisions](docs/ENGINEERING.md).

## Run locally

Use a fresh checkout with Python 3.12 and Node.js (see CI for the tested version). These commands are for a disposable development database, not an existing installation.

**Backend (PowerShell):**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DEBUG = "1"
$env:DB_ENGINE = "sqlite"
$env:SQLITE_PATH = Join-Path $env:TEMP ("atlas-demo-" + [guid]::NewGuid() + ".sqlite3")
.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py seed_mvp
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

**Frontend (new terminal):**

```powershell
cd frontend
npm ci
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api"
npm run dev -- --hostname 127.0.0.1
```

Open http://localhost:3000. Try the concepts browser, search, and the knowledge graph. The baseline seed does not reproduce every curated scientific dataset; see the [development guide](docs/README.md). Keep secrets in local environment configuration.

## Verification and project status

The published release history is available on [GitHub Releases](https://github.com/dibbed/psychology-atlas/releases). The public source includes CMS development work; local development branches may contain additional unpublished changes. Neither branch implementation nor local test evidence proves a published release or deployment.

See [CI](.github/workflows/ci.yml) for backend tests, migration checks, scientific dataset validation and frontend checks. Historical test counts and milestones are preserved separately in the [implementation archive](docs/README-history.md).

## Documentation

- [Contributing](CONTRIBUTING.md)
- [Documentation index and development guide](docs/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Engineering decisions](docs/ENGINEERING.md)
- [PostgreSQL migration](docs/POSTGRESQL_MIGRATION.md)
- [Changelog](CHANGELOG.md)

## Usage and licensing

This public repository is a portfolio and technical showcase. **No open-source license is granted.** No public permission to copy, modify, redistribute, sublicense or create derivative works is granted beyond applicable GitHub Terms of Service; obtain written permission from the rights holder for other uses.

Third-party scientific data retain their own licenses, including selected FMA data (CC BY 4.0) and CBIG network metadata (MIT). See [third-party attribution](docs/research/brain/v0.9.2c/THIRD_PARTY_NOTICES.md).
