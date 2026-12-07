<div align="center">

# Psychology Atlas · اطلس روان‌شناسی

**A Persian-first, right-to-left (RTL) interactive learning platform, knowledge graph, and governed editorial CMS connecting psychological science across clinical disorders, concepts, therapies, neuroscience, assessments, and active study workflows.**

[![CI](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml)
[![CodeQL](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml)
[![Latest GitHub Release](https://img.shields.io/github/v/release/dibbed/psychology-atlas)](https://github.com/dibbed/psychology-atlas/releases)
![Version](https://img.shields.io/badge/version-1.1.0-0f766e)
![Stack](https://img.shields.io/badge/stack-Django%205.2%20%7C%20Next.js%2016.4-1e293b)

*اطلس روان‌شناسی یک وب‌اپ آموزشی فارسی و راست‌به‌چپ برای مطالعهٔ پیوسته، کاوش گراف دانش، تمرین فعال و مدیریت علمی نسخه‌مند مفاهیم و داده‌های روان‌شناسی است.*

</div>

> **Educational & Clinical Safety Notice:** Psychology Atlas is built strictly for educational study and scientific organization. Assessment pages present educational metadata rather than interactive questionnaires or clinical scoring. **It is not a medical device, diagnostic engine, therapeutic prescription tool, or substitute for professional clinical care.**

---

[Visual tour](#visual-tour) · [Local setup](#quick-start-windows--powershell) · [Usage and rights](#usage-notice--third-party-attribution)

![Actual local Psychology Atlas home screen](docs/images/home.png)

*Existing v1.0.0 local screenshot; no hosted public learner demo is offered. Educational content only, not a clinical tool. The repository is a technical showcase; no open-source code license is granted.*

## Table of Contents

- [Why Psychology Atlas](#-why-psychology-atlas)
- [Visual Tour](#-visual-tour)
- [Core Capabilities](#-core-capabilities)
- [Architecture & Security Boundaries](#-architecture--security-boundaries)
- [Technology Stack & System Requirements](#-technology-stack--system-requirements)
- [Repository Structure](#-repository-structure)
- [Quick Start (Windows / PowerShell)](#-quick-start-windows--powershell)
- [Database Migrations, Backups & Recovery](#-database-migrations-backups--recovery)
- [Admin Authentication & MFA](#-admin-authentication--mfa)
- [Testing, CI & Quality Assurance](#-testing-ci--quality-assurance)
- [Documentation Navigation](#-documentation-navigation)
- [v1.1.0 Maturity & External Release Gates](#-v110-maturity--external-release-gates)
- [Usage Notice & Third-Party Attribution](#-usage-notice--third-party-attribution)

---

## Why Psychology Atlas

Most psychology study sites act as isolated encyclopedias or disconnected quiz banks. Psychology Atlas models psychological knowledge as an **interconnected, provenance-backed learning system** with strict lifecycle separation:

1. **Persian-first RTL scholarship:** Native `dir="rtl"` typography, `fa-IR` formatting, bilingual scientific terminology, and Arabic/Persian orthographic normalization in search (`search_variants`) without altering underlying scientific identifiers.
2. **Evidence and rights before visibility:** Public readers fail closed whenever source attribution is archived, scientific review is incomplete, or material/translation rights are restricted or expired.
3. **Strict lifecycle isolation:** Public projections, private editorial drafts/manifests (`P00–P21`), and personal learner study/SRS/case attempts are isolated at the API, session, and data layers so editorial experimentation never mutates canonical public content or learner history.
4. **Honest scientific boundaries:** Where published hierarchy or rights data are partial (such as Brain Atlas functional associations or restricted psychological assessments), the platform records `not_established` or `unknown` explicitly instead of fabricating claims.

---

## Visual Tour

| Explorer | Knowledge Graph |
|---|---|
| ![Concepts Atlas](docs/images/concepts.png) | ![Interactive Knowledge Graph](docs/images/map.png) |
| *Concepts browser (`/concepts`) showing active concepts, SRS flashcards, and semantic links.* | *Knowledge Graph (`/map`) with path tracing across clinical, conceptual, neuroanatomical, and historical domains.* |

*Screenshots captured locally from the `v1.0.0` production Next.js + Django stack backed by a disposable SQLite database populated with `seed_mvp` and the pinned Brain/Assessment publication packages (`publish_curated_brain`, `publish_curated_assessments`). They do not include private accounts or claim production deployment.*

---

## Core Capabilities

### Public Atlas & Scientific Exploration

| Domain | Routes | Highlights & Data Boundaries |
|---|---|---|
| **Disorders & DSM Explorer** | `/disorders`, `/disorders/[slug]`, `/compare`, `/dsm`, `/dsm/[masterId]` | Canonical disorder pages paired with structural DSM MASTER records, chapter/classification filters, side-by-side comparison, differential notes, and source links. |
| **Concepts & Cognitive Distortions** | `/concepts`, `/concepts/[slug]`, `/cognitive-distortions` | Simple and academic definitions, examples/counterexamples, recognition cues, common confusions, related neighborhoods, and interactive cognitive distortion identification practice. |
| **Brain Atlas & Neuroscience** | `/brain`, `/brain/[slug]` | Curated anatomical entities, sourced child-to-parent `brain_part_of` hierarchy links, external identifiers (FMA/UBERON/Allen/RDoC), and standalone CBIG network metadata with no fabricated functional claims. |
| **Assessments Atlas** | `/assessments`, `/assessments/[slug]` | Educational metadata catalog for instrument families, editions, language forms, contextual findings, and explicit copyright/translation-rights status (no questionnaire delivery or diagnostic scoring). |
| **Therapies, History & Timeline** | `/therapies`, `/techniques/[slug]`, `/psychologists`, `/theories`, `/timeline` | Evidence-linked therapies and clinical techniques alongside historical figures, theoretical schools, and precision-aware chronology events. |
| **Knowledge Graph & Search** | `/map`, `/search` | Cross-domain node/edge explorer with shortest-path discovery and unified Persian/English search across public rights-cleared records. |

### Active Learning & Personal Workspace

- **Spaced Repetition & Quizzes (`/flashcards`, `/quizzes`):** Server-authoritative SRS scheduling queues, daily challenges, and quiz evaluation.
- **Branching Clinical Cases & Analytics (`/cases`, `/case-analytics`):** Deterministic, revision-pinned branching educational cases where in-progress attempts stay anchored to their exact started `CaseRevision`, paired with server-side analytics (`analytics_version=1`).
- **Study Planning, Blocks & Focus Mode (`/study`, `/study/plans`, `/study/session/[id]`):** Personalized exam/general study plans, weekday capacity modeling, deterministic StudyBlock scheduling, explainable Recommendations V2 (`/api/study/recommendations/`), and Today Command Center focus sessions.
- **Personal Knowledge Management (`/notes`, `/saved`, `/dashboard`):** Strictly owner-scoped (`request.user`) notes, bookmarks, and learning progress tracking isolated from anonymous and cross-user access.

### Admin CMS & Scientific Governance (`/admin-console`)

- **Role-Based Capabilities & Auth:** Capability-gated management console covering **188 ready capabilities** across **90 content kinds** and **104 governance resource types**, secured by password + TOTP/recovery MFA (`django-otp` / `django-two-factor-auth`), revocable `AdminSession` records, session-bound CSRF, and MFA + session binding on Django Admin (`/admin/`).
- **Editorial & Review Workflows:** Isolated revision drafts with server `ETag` (`If-Match`) optimistic concurrency, three-way field conflict detection, configurable `solo_owner` / `two_person` scientific & source review queues, and append-only decision logs.
- **Source & Rights Governance:** Structured bibliographic records (`SourceReference`), successor mapping (`SourceSuccessor`), and scope/expiry-aware material rights enforced identically in publication preflight and public readers.
- **Multi-Domain Publication & Withdrawal:** Preflight validation digests, immutable frozen manifests, independent conflict-checked reviewer attestations, atomic domain activation (`CMS_PUBLICATION_TARGET`), withdrawal/reinstatement receipts, and shared `PublicGraphGeneration` cache invalidation.
- **Portable Citation Transfer v2 & Privacy Ops:** Versioned `claim-context-v2` import/export packages across Quizzes, Flashcards, Daily Challenges, and Distortion Practice; purpose-bound privacy reads/exports, legal holds, atomic erasure workers, and restore suppression manifests (`reconcile_privacy_suppressions`) kept fail-closed until policy sign-off.
- **Operations & Auditability:** Durable background worker/job leases (`cms_worker`), study support diagnostics without learner history tampering, versioned settings (`SystemNotice`, review deadlines, transfer limits, privacy retention) with preview/rollback, and bounded CSV/JSON audit exports.

---

## Architecture & Security Boundaries

```mermaid
flowchart LR
    PublicUI["Next.js 16.4 Public & Learner UI<br/>(Persian RTL · CSP · no-store CMS)"] --> PublicAPI["Django REST Public API<br/>(/api/ · Versioned JWT · AllowAny Projections)"]
    CmsUI["Next.js /admin-console<br/>(Persian RTL · Same-Origin Rewrites)"] --> CmsAPI["Django CMS API & /admin/<br/>(/api/admin/ · MFA + AdminSession + CSRF)"]
    PublicAPI --> PubGate["PublicRights & Review Gate<br/>(Fail-Closed Redaction)"]
    CmsAPI --> PolicyLock["policy_lock & Capability RBAC<br/>(ETag / Audit / Worker Leases)"]
    PubGate --> ORM["Django 5.2 ORM"]
    PolicyLock --> ORM
    ORM --> DB["PostgreSQL 17 (primary) or explicit SQLite override"]
```

Key architectural invariants documented in [Architecture](docs/ARCHITECTURE.md) and [Engineering Decisions](docs/ENGINEERING.md):

- **Dual auth isolation:** Public/learner endpoints use JWT (`VersionedJWTAuthentication` with single-query erasure-suppression checking); CMS and Django Admin strictly enforce cookie-based `AdminSession`, MFA verification (`OTPMiddleware`), and origin-bound CSRF.
- **Schema safety on startup:** `CMSIntegrationMiddleware` fails closed with HTTP `503 DATABASE_SCHEMA_OUTDATED` and pending migration diagnostics when started against an unmigrated database instead of leaking raw `OperationalError` 500s or auto-migrating silently.
- **Notice rate isolation:** `/api/system-notice/` uses an independent `NoticeRateThrottle` bucket (`DRF_NOTICE_RATE`) so layout notice fetches never exhaust the anonymous API throttle.
- **Security headers:** [next.config.ts](frontend/next.config.ts) enforces `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store` on `/admin-console/*`.

---

## Technology Stack & System Requirements

| Layer | Verified Stack | Notes / Versions |
|---|---|---|
| **Backend** | Python · Django · DRF | Python `3.12+`, `Django >=5.2.17,<6`, `djangorestframework >=3.18.3,<4`, `djangorestframework-simplejwt >=5.3,<6` (`PyJWT >=2.15.1,<3`), `django-cors-headers >=4.4,<5`, `python-dotenv >=1.2.4,<2`, `psycopg[binary] >=3.2,<4` |
| **Admin MFA** | OTP & 2FA | `django-two-factor-auth[phonenumberslite]==1.18.1`, `django-otp==1.7.3` |
| **Frontend** | Next.js · React · TypeScript | `next 16.4.6` (Turbopack), `react 19.3`, `typescript ^5.7.0`, `lucide-react`, Node.js `>=20.9` (`22` tested in CI) |
| **Database** | PostgreSQL 17 (primary) | PostgreSQL `17` (`DB_ENGINE=postgresql` default, fail-closed without silent fallback); explicit `DB_ENGINE=sqlite` (`IMMEDIATE` mode) for isolated demos/CI; schema `0087_w14_privacy_erase_retention` (`201` managed tables) |

---

## Repository Structure

```text
psychology-atlas/
├── backend/
│   ├── atlas/                 # Models, migrations (0001..0087), public APIs, CMS modules, audits & tests
│   │   └── management/commands/  # seed_mvp, import_dsm_master, publish_curated_*, cms_worker, cms_release_gate
│   ├── config/                # Django settings.py, urls.py, wsgi.py
│   ├── .env.example           # Safe configuration template
│   └── requirements.txt       # Python backend dependencies
├── frontend/
│   ├── app/                   # Next.js App Router pages (public atlas, study center, /admin-console)
│   ├── components/            # Public RTL components & modular CMS UI components
│   ├── lib/                   # Typed API clients (api.ts, cms.ts, cmsDomains.ts, assessment.ts)
│   └── next.config.ts         # CSP, security headers & same-origin /api/admin/ rewrites
├── scripts/                   # Model inventory checks, PG QA runner, Playwright CMS & a11y harnesses
├── docs/                      # Architecture, recovery runbooks, dataset dossiers, handoffs & release notes
├── .github/workflows/         # CI (10 jobs), CodeQL (python & js/ts), Dependabot & Dependency Review
├── CHANGELOG.md               # Repository change history
├── PROJECT_SPEC.md            # Product specification and domain invariants
└── BUILD_MANIFEST.json        # Machine-readable build & verification manifest (v1.1.0)
```

---

## Quick Start (Windows / PowerShell)

Primary local and production deployments run on **PostgreSQL 17** (`backend/.env.example`, managed via [pg_local.ps1](scripts/pg_local.ps1) and documented in [PostgreSQL 17 Migration Guide](docs/POSTGRESQL_MIGRATION.md)). For a **quick clean disposable demo** without setting up PostgreSQL first, explicitly opt into `$env:DB_ENGINE = "sqlite"` as shown below:

### 1. Configure & Start the Backend (Terminal 1)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

$env:DEBUG = "1"
$env:DB_ENGINE = "sqlite"
$env:SQLITE_PATH = Join-Path $env:TEMP ("atlas-demo-" + [guid]::NewGuid().ToString("N") + ".sqlite3")

.\.venv\Scripts\python.exe manage.py migrate --noinput
.\.venv\Scripts\python.exe manage.py seed_mvp
# Optional curated Brain & Assessment publication packages on the disposable DB:
.\.venv\Scripts\python.exe manage.py publish_curated_brain `
  --expected-dossier-sha256 50b6e33e25b76a77b6ef735503487ac5fab7832d7474e45ad6beb7acdc25a557 `
  --expected-manifest-sha256 3f3538fd4f8195b0dbe1c8631d61674cd84c629e7bea1018ba29b91329a3920d --apply
.\.venv\Scripts\python.exe manage.py publish_curated_assessments --apply

.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

### 2. Configure & Start the Frontend (Terminal 2)

```powershell
cd frontend
npm ci
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000/api"
npm run dev -- --hostname 127.0.0.1
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000) to browse disorders, concepts, knowledge graph, brain anatomy, assessments, and study tools.

> **Important Configuration Notes:** Keep environment files (`backend/.env`), `.sqlite3` databases, `.local-runtime/`, and credentials untracked. Primary runtime configuration defaults to **PostgreSQL 17** (`DB_ENGINE=postgresql` in [backend/.env.example](backend/.env.example)) and fails closed when `POSTGRES_*` variables are incomplete or unreachable (use `DB_ENGINE=sqlite` only for isolated demo/CI fixtures). Keep browser origin and Django origin hostnames aligned (`127.0.0.1` or `localhost`) so session/CSRF cookies match, and keep `CMS_PRIVACY_ERASE_ENABLED=0` / `CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=0`.

---

## Database Migrations, Backups & Recovery

- **PostgreSQL 17 primary workflow:** Configure `backend/.env` for PostgreSQL 17 (`POSTGRES_DB=psychology_atlas`, `POSTGRES_TEST_DB=test_psychology_atlas`), manage the local loopback cluster and verified `pg_dump`/`pg_restore` backups with [pg_local.ps1](scripts/pg_local.ps1), and follow [PostgreSQL 17 Migration Guide](docs/POSTGRESQL_MIGRATION.md).
- **Never delete, flush, or blindly re-seed an existing canonical database.** When migrating an existing canonical SQLite snapshot into PostgreSQL, preserve the original file read-only, create an online SHA-256-verified backup first, apply `manage.py migrate --noinput`, and run `manage.py migrate_sqlite_to_postgres --source ... --apply` + `--verify-only` to validate all `201` tables, sequences, and `369` foreign keys.
- **Migration graph:** Schema state spans `0001_initial` through `0087_w14_privacy_erase_retention` (`201` managed runtime tables).

---

## Admin Authentication & MFA

- Navigate to `/admin-console` on the matching host (`http://127.0.0.1:3000/admin-console`). An unauthenticated `GET /api/admin/me/` returning `403 UNAUTHENTICATED` is expected behavior before sign-in so the console renders the login screen.
- **First-time TOTP enrollment:** Enter username/password, follow the enrollment link (`/account/two_factor/setup/`), confirm the TOTP device, and finish session binding (`/api/admin/auth/complete/`).
- **Django Admin (`/admin/`):** Requires **both** verified MFA and an active CMS `AdminSession`; direct login loops without an `AdminSession` fail closed with `403 CMS_SESSION_REQUIRED`.
- **Offline Owner Recovery:** Use `manage.py changepassword` and `manage.py cms_recover_owner --user-id <id> --reason <ticket> --identity-verified` on a backed-up database; see [Development & Recovery Guide](docs/README.md) and [Target-Account Recovery Architecture](docs/cms-account-recovery.md).

---

## Testing, CI & Quality Assurance

All automated checks run via [GitHub Actions CI](.github/workflows/ci.yml) and [CodeQL](.github/workflows/codeql.yml) across SQLite, PostgreSQL 17, Next.js build/typecheck, headless Chromium E2E, and PR Dependency Review:

```powershell
# Backend static checks & test suite (PostgreSQL 17 default or explicit DB_ENGINE=sqlite)
cd backend
.\.venv\Scripts\python.exe manage.py check --fail-level WARNING
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test atlas --noinput
.\.venv\Scripts\python.exe ../scripts/cms_p20_model_inventory.py --check

# Frontend typecheck, unit contracts & production build
cd ..\frontend
npm run typecheck
node components/cms/CmsDomains.test.cjs
node --test components/cms/CmsJobs.test.cjs
node --experimental-strip-types app/assessments/assessment.selfcheck.mjs
npm run build
```

Historical browser reports and per-milestone verification logs belong in `docs/` rather than duplicating volatile counts here; see [P22 Release Handoff](docs/v1.0-p22-release-handoff.md) and [Acceptance Evidence Ledger](docs/v1.0-p20-acceptance-evidence-ledger.md).

---

## Documentation Navigation

| Document | Purpose |
|---|---|
| [v1.1.0 Release Notes](docs/RELEASE_NOTES_v1.1.0.md) | PostgreSQL 17 primary database migration, asset hardening, and rollback guide (`1.1.0`) |
| [v1.0.0 Release Notes](docs/RELEASE_NOTES_v1.0.0.md) | Baseline `1.0.0` feature summary, upgrade notes, and external gate boundaries |
| [Security Policy](SECURITY.md) | Supported versions, trust boundaries, scope, and private vulnerability reporting |
| [Application Security Audit Report](docs/security/SECURITY_AUDIT_v1.0.0.md) | Comprehensive `v1.0.0` security audit, remediations (`SEC-01`–`SEC-05`), and threat/verification links |
| [Development & Canonical Recovery Guide](docs/README.md) | Developer commands, canonical SQLite recovery, MFA setup, and admin troubleshooting |
| [Architecture](docs/ARCHITECTURE.md) | Service boundaries, ORM isolation, and public vs. editorial separation |
| [Engineering Decisions](docs/ENGINEERING.md) | Key technical trade-offs and contributor review expectations |
| [P22 Release Handoff & Rollback Runbook](docs/v1.0-p22-release-handoff.md) | Release checklist, verification ledger, and rollback procedure |
| [Acceptance Evidence Ledger](docs/v1.0-p20-acceptance-evidence-ledger.md) | Full `A01–A48` and `OP01–OP34` acceptance coverage matrix |
| [PostgreSQL 17 Migration Guide](docs/POSTGRESQL_MIGRATION.md) | Primary PostgreSQL runtime, SQLite transfer, `pg_dump`/`pg_restore`, and rollback procedure |
| [Target-Account Recovery (P14.04)](docs/cms-account-recovery.md) | Verified-channel recovery adapter contract and security invariants |
| [Public Repository Operations](docs/PUBLIC_REPOSITORY_OPERATIONS.md) | Protected branch rules, CI gates, CodeQL, and Dependabot configuration |
| [Contributing Guide](CONTRIBUTING.md) | Workflow, safety rules, and verification expectations for contributors |
| [Changelog](CHANGELOG.md) | Chronological release and fix history |
| [Product Specification](PROJECT_SPEC.md) | Detailed behavioral contracts across v0.5–v1.0.0 |
| [Historical Reference Archive](docs/README-history.md) | Archived pre-v1.0 public README & historical feature documentation |

---

## v1.1.0 Maturity & External Release Gates

Engineering milestones **`P00–P21`** (`22/23`) and **`W22-01`** release preparation are integrated on `main` (`0087_w14_privacy_erase_retention`, `201` managed tables). **Source-code milestone status** (`W22-02` / GitHub Releases) is distinct from **production deployment and clinical/scientific/legal approval** (`W22-03` / `cms_release_gate`, which intentionally fails closed until real operational, legal, and scientific gates close):

- Production owner MFA identity provisioning (`G01`) & HTTPS/TLS/secrets/CSRF configuration (`G02`)
- Target supervised worker & private artifact storage adapters (`G03`), shared multi-instance cache topology (`G04`), and representative backup/restore + RPO/RTO verification (`G08`)
- Independent scientific/rights sign-off (`G05`), privacy retention & Legal Hold policy approval (`G06`), target publication authorization (`G07`), production SLA monitoring (`G10`), non-Chrome browser matrix acceptance, and explicit human rollout authorization (`G12`)

---

## Usage Notice & Third-Party Attribution

This public repository is provided as a **technical showcase and portfolio reference**. **No open-source license is granted.** No public permission to copy, modify, redistribute, sublicense, or create derivative works from this codebase is granted beyond rights inherent in GitHub's Terms of Service; contact the repository owner for explicit written permission.

Third-party scientific datasets retain their original licenses, including adapted **Foundational Model of Anatomy (FMA)** data (**CC BY 4.0**) and **CBIG** cortical network metadata (**MIT**). See [Third-Party Notices](docs/research/brain/v0.9.2c/THIRD_PARTY_NOTICES.md), [Brain Dataset](docs/research/brain/v0.9.2c/README.md), and [Assessments Dataset](docs/research/assessments/v0.9.4/README.md).


[Start here: use cases, examples and limitations](docs/START_HERE.md)
