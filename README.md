<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/images/banner-light.svg" />
  <img src="docs/images/banner-light.svg" alt="Psychology Atlas · اطلس روان‌شناسی — Persian-first RTL Learning Platform & Knowledge Graph" width="900" />
</picture>

<br />

[![CI](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml)
[![CodeQL](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml)
[![Latest GitHub Release](https://img.shields.io/github/v/release/dibbed/psychology-atlas)](https://github.com/dibbed/psychology-atlas/releases)
![Version](https://img.shields.io/badge/version-1.2.0-0F5E56)
![Database](https://img.shields.io/badge/PostgreSQL-17-336791)
![Stack](https://img.shields.io/badge/stack-Django%205.2%20%7C%20Next.js%2016.4-1E293B)

# Psychology Atlas · اطلس روان‌شناسی

**A Persian-first, right-to-left (RTL) interactive learning platform, knowledge graph, and governed editorial CMS connecting psychological science across clinical disorders, DSM MASTER structures, concepts, therapies, neuroanatomy, assessments, and active spaced-repetition study workflows.**

*اطلس روان‌شناسی یک وب‌اپ آموزشی فارسی و راست‌به‌چپ برای مطالعهٔ پیوسته، کاوش گراف دانش، تمرین فعال و مدیریت علمی نسخه‌مند مفاهیم و داده‌های روان‌شناسی است.*

</div>

> **Educational & Clinical Safety Notice:** Psychology Atlas is built strictly for educational study and scientific organization. Assessment pages present educational metadata rather than interactive questionnaires or clinical scoring. **It is not a medical device, diagnostic engine, therapeutic prescription tool, or substitute for professional clinical care.**

---

## Table of Contents

- [Why Psychology Atlas](#why-psychology-atlas)
- [Visual Tour](#visual-tour)
- [Design System & Accessibility (`v1.2.0`)](#design-system--accessibility-v120)
- [Core Capabilities](#core-capabilities)
- [Architecture & Security Boundaries](#architecture--security-boundaries)
- [Technology Stack & System Requirements](#technology-stack--system-requirements)
- [Quick Start (Windows / PowerShell)](#quick-start-windows--powershell)
- [Database Migrations, Backups & Recovery](#database-migrations-backups--recovery)
- [Admin Authentication & MFA](#admin-authentication--mfa)
- [Testing, CI & Quality Assurance](#testing-ci--quality-assurance)
- [Documentation Navigation](#documentation-navigation)
- [v1.2.0 Maturity & External Release Gates](#v120-maturity--external-release-gates)
- [Usage Notice & Third-Party Attribution](#usage-notice--third-party-attribution)

---

## Why Psychology Atlas

Most psychology study platforms act as isolated encyclopedias or disconnected quiz banks. Psychology Atlas models psychological knowledge as an **interconnected, provenance-backed learning system** with strict lifecycle separation:

1. **Persian-first RTL scholarship:** Self-hosted `Vazirmatn Variable` & `Inter Variable` typography (`font-src 'self' data:`), Warm Parchment Daylight Reading + Calm Mineral Ink Dark modes, `>= 12px` minimum legibility floor, `fa-IR` formatting, and Persian orthographic search normalization (`search_variants`) without altering underlying scientific identifiers.
2. **Evidence and rights before visibility:** Public readers fail closed whenever source attribution is archived, scientific review is incomplete, or material/translation rights are restricted or expired.
3. **Strict lifecycle isolation:** Public projections, private editorial drafts/manifests (`P00–P21`), and personal learner study/SRS/case attempts are isolated at the API, session, and data layers so editorial experimentation never mutates canonical public content or learner history.
4. **Honest scientific boundaries:** Where published hierarchy or rights data are partial (such as Brain Atlas functional associations or restricted psychological assessments), the platform records `not_established` or `unknown` explicitly instead of fabricating claims.

---

## Visual Tour

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/home-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/images/home.png" />
    <img src="docs/images/home.png" alt="Psychology Atlas home page in Persian RTL with instant search and 6 domain pathways" width="880" />
  </picture>
</p>

| Disorders Catalog (Paginated + Chapter Rail) | Editorial Disorder Reader (`66ch` Measure) |
|---|---|
| ![Disorders Explorer](docs/images/disorders.png) | ![Disorder Detail Reader](docs/images/disorder-reader.png) |
| *Disorders browser (`/disorders`) featuring DSM chapter navigation, grid/compact switcher, and paginated catalog navigation.* | *Disorder reader (`/disorders/acute-stress-disorder`) isolating `66ch` study prose alongside contextual tabs and non-clinical scope notice.* |

| Concepts Explorer | Interactive Knowledge Graph |
|---|---|
| ![Concepts Atlas](docs/images/concepts.png) | ![Knowledge Graph](docs/images/map.png) |
| *Concepts browser (`/concepts`) showing taxonomy filters, flashcards, and paginated concept links.* | *Cross-domain Knowledge Graph (`/map`) with path discovery across clinical, conceptual, neuroanatomical, and historical records.* |

*Screenshots captured locally from the `v1.2.0` production Next.js + Django stack backed by PostgreSQL 17 populated with canonical public datasets and pinned Brain/Assessment publication packages, with zero private accounts or PII shown.*

---

## Design System & Accessibility (`v1.2.0`)

Details and verified token contrast matrices are documented in [Design System Specification](docs/ui/DESIGN_SYSTEM.md) and [v1.2.0 Baseline UI/UX Audit](docs/ui/UI_UX_AUDIT_v1.2.0.md):

- **Three-Layer CSS Token Architecture (`frontend/styles/tokens.css`, `components.css`):** Primitive -> Semantic -> Component tokens supporting **Warm Parchment Daylight Reading Mode** (default `[data-theme="light"]`, `#F7F5F0` / `#FFFFFF` / `#0F5E56`) and **Calm Mineral Ink Dark Mode** (`[data-theme="dark"]`, `#0D151B` / `#131F28` / `#5ED1B7`) with pre-paint hydration (zero FOUC).
- **Self-Hosted SIL OFL 1.1 Fonts (`frontend/app/fonts/`):** `Vazirmatn Variable` (`46.3 KB`) for Persian prose and `Inter Variable` (`48.3 KB`) for Latin/clinical terms loaded via `next/font/local` with zero external CDN requests.
- **Measured Performance & Core Web Vitals:** Homepage streaming `<Suspense>` isolation + skeleton geometry eliminated initial CLS (`0.62–1.00` -> **`0.00`**) and cut LCP (`388 ms` -> **`165 ms`**), achieving **`100 / 100 / 100 / 100`** on Desktop and Mobile Lighthouse audits; `/api/dsm/study-kit/` query count dropped from **`441` -> `3`**.

---

## Core Capabilities

### Public Atlas & Scientific Exploration

| Domain | Routes | Highlights & Data Boundaries |
|---|---|---|
| **Disorders & DSM Explorer** | `/disorders`, `/disorders/[slug]`, `/compare`, `/dsm`, `/dsm/[masterId]` | Paginated disorder catalog (`grid`/`compact`), DSM MASTER structural explorer, side-by-side comparison, differential notes, and source citations. |
| **Concepts & Cognitive Distortions** | `/concepts`, `/concepts/[slug]`, `/cognitive-distortions` | Simple and academic definitions, examples/counterexamples, recognition cues, common confusions, related neighborhoods, and distortion identification practice. |
| **Brain Atlas & Neuroscience** | `/brain`, `/brain/[slug]` | Curated anatomical entities, sourced child-to-parent `brain_part_of` hierarchy links, external identifiers (FMA/UBERON/Allen/RDoC), and standalone CBIG network metadata with no fabricated claims. |
| **Assessments Atlas** | `/assessments`, `/assessments/[slug]` | Educational metadata catalog for instrument families, editions, language forms, contextual findings, and explicit copyright/translation-rights status. |
| **Therapies, History & Timeline** | `/therapies`, `/techniques/[slug]`, `/psychologists`, `/theories`, `/timeline` | Evidence-linked therapies and clinical techniques alongside historical figures, theoretical schools, and precision-aware chronology events. |
| **Knowledge Graph & Search** | `/map`, `/search` | Cross-domain node/edge explorer with shortest-path discovery and unified Persian/English search across public rights-cleared records. |

### Active Learning & Personal Workspace

- **Spaced Repetition & Quizzes (`/flashcards`, `/quizzes`):** Server-authoritative SRS scheduling queues, daily challenges, and quiz evaluation.
- **Branching Clinical Cases & Analytics (`/cases`, `/case-analytics`):** Deterministic, revision-pinned branching educational cases paired with server-side analytics (`analytics_version=1`).
- **Study Planning, Blocks & Focus Mode (`/study`, `/study/plans`, `/study/session/[id]`):** Personalized exam/general study plans, weekday capacity modeling, deterministic StudyBlock scheduling, explainable Recommendations V2, and Today Command Center focus sessions.
- **Personal Knowledge Management (`/notes`, `/saved`, `/dashboard`):** Strictly owner-scoped (`request.user`) notes, bookmarks, and learning progress tracking.

### Admin CMS & Scientific Governance (`/admin-console`)

- **Role-Based Capabilities & Auth:** Capability-gated console covering **188 ready capabilities** across **90 content kinds** and **104 governance resource types**, secured by password + TOTP/recovery MFA (`django-otp` / `django-two-factor-auth`), revocable `AdminSession` tokens, session-bound CSRF, and MFA + session binding on Django Admin (`/admin/`).
- **Editorial, Review, Publication & Privacy:** Revision drafts (`If-Match` ETag), three-way conflict detection, `solo_owner`/`two_person` queues, source & material rights governance, frozen manifests, portable citation transfer v2, purpose-bound privacy ops (`CMS_PRIVACY_ERASE_ENABLED=0` by default), background worker leases (`cms_worker`), and bounded audit exports.

---

## Architecture & Security Boundaries

```mermaid
flowchart LR
    PublicUI["Next.js 16.4 Public & Learner UI<br/>(Persian RTL · Light/Dark Tokens · Strict CSP)"] --> PublicAPI["Django REST Public API<br/>(/api/ · Versioned JWT · AllowAny Projections)"]
    CmsUI["Next.js /admin-console<br/>(Persian RTL · Same-Origin Rewrites · no-store)"] --> CmsAPI["Django CMS API & /admin/<br/>(/api/admin/ · MFA + AdminSession + CSRF)"]
    PublicAPI --> PubGate["PublicRights & Review Gate<br/>(Fail-Closed Redaction)"]
    CmsAPI --> PolicyLock["policy_lock & Capability RBAC<br/>(ETag / Audit / Worker Leases)"]
    PubGate --> ORM["Django 5.2 ORM"]
    PolicyLock --> ORM
    ORM --> DB["PostgreSQL 17 (primary) or explicit SQLite override"]
```

- **Dual auth isolation:** Public/learner endpoints use JWT (`VersionedJWTAuthentication` with single-query erasure-suppression checking); CMS and Django Admin strictly enforce cookie-based `AdminSession`, MFA verification (`OTPMiddleware`), and origin-bound CSRF.
- **Schema safety on startup:** `CMSIntegrationMiddleware` fails closed with HTTP `503 DATABASE_SCHEMA_OUTDATED` instead of silently auto-migrating or exposing raw `OperationalError` 500s.
- **Security headers:** [next.config.ts](frontend/next.config.ts) enforces `Content-Security-Policy` (`font-src 'self' data:`, `style-src 'self' 'unsafe-inline'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Cache-Control: no-store` on `/admin-console/*`.

---

## Technology Stack & System Requirements

| Layer | Verified Stack | Notes / Versions |
|---|---|---|
| **Backend** | Python · Django · DRF | Python `3.12+`, `Django >=5.2.17,<6`, `djangorestframework >=3.18.3,<4`, `PyJWT >=2.15.1,<3`, `psycopg[binary] >=3.2,<4` |
| **Admin MFA** | OTP & 2FA | `django-two-factor-auth[phonenumberslite]==1.18.1`, `django-otp==1.7.3` |
| **Frontend** | Next.js · React · TypeScript | `next 16.4.6`, `react 19.3`, `typescript ^5.7.0`, `lucide-react`, self-hosted `Vazirmatn` & `Inter` WOFF2 |
| **Database** | PostgreSQL 17 (primary) | PostgreSQL `17` (`DB_ENGINE=postgresql` default, fail-closed); explicit `DB_ENGINE=sqlite` for isolated CI/demos; schema `0087_w14_privacy_erase_retention` (`201` tables) |

---

## Quick Start (Windows / PowerShell)

Primary deployments run on **PostgreSQL 17** (`backend/.env.example`, managed via [pg_local.ps1](scripts/pg_local.ps1) and [PostgreSQL 17 Migration Guide](docs/POSTGRESQL_MIGRATION.md)). For a **quick clean disposable demo** without setting up PostgreSQL first, explicitly opt into `$env:DB_ENGINE = "sqlite"`:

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

Open [http://127.0.0.1:3000](http://127.0.0.1:3000) and toggle between Light Paper and Dark Ink reading modes cleanly from the header. Keep `backend/.env`, `.sqlite3`, `.local-runtime/`, and credentials untracked, and match browser/backend hostnames (`127.0.0.1` vs `localhost`) for CMS session/CSRF cookies.

---

## Database Migrations, Backups & Recovery

- **PostgreSQL 17 primary workflow:** Configure `backend/.env` (`POSTGRES_DB=psychology_atlas`, `POSTGRES_TEST_DB=test_psychology_atlas`), manage backups with [pg_local.ps1](scripts/pg_local.ps1), and follow [PostgreSQL 17 Migration Guide](docs/POSTGRESQL_MIGRATION.md).
- **Never delete, flush, or blindly re-seed an existing canonical database.** Migrate canonical SQLite snapshots safely with `manage.py migrate_sqlite_to_postgres --source ... --apply` + `--verify-only` (`201` tables, sequences, and `369` foreign keys).

---

## Admin Authentication & MFA

- Navigate to `/admin-console` on the matching host (`http://127.0.0.1:3000/admin-console`). Initial unauthenticated `GET /api/admin/me/` returning `403 UNAUTHENTICATED` is expected so the MFA login flow renders.
- **TOTP enrollment:** Enter credentials, open `/account/two_factor/setup/`, confirm TOTP, and click `/api/admin/auth/complete/`.
- **Django Admin (`/admin/`):** Requires both verified MFA and an active `AdminSession`.

---

## Testing, CI & Quality Assurance

Automated checks run via [GitHub Actions CI](.github/workflows/ci.yml) and [CodeQL](.github/workflows/codeql.yml) across SQLite, PostgreSQL 17, Next.js build/typecheck, headless Chromium E2E, and PR Dependency Review:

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

---

## Documentation Navigation

| Document | Purpose |
|---|---|
| [v1.2.0 Release Notes](docs/RELEASE_NOTES_v1.2.0.md) | UI/UX redesign, Light/Dark tokens, typography, CLS & DSM query performance overhaul (`1.2.0`) |
| [Design System Specification](docs/ui/DESIGN_SYSTEM.md) | Three-layer palette, contrast verification matrix, bilingual RTL scale & component rules |
| [v1.2.0 UI/UX Baseline Audit](docs/ui/UI_UX_AUDIT_v1.2.0.md) | Evidence-based baseline findings (`CLS`, micro-typography, viewport & IA matrix) |
| [v1.1.0 Release Notes](docs/RELEASE_NOTES_v1.1.0.md) | PostgreSQL 17 primary database migration, asset hardening, and rollback guide (`1.1.0`) |
| [v1.0.0 Release Notes](docs/RELEASE_NOTES_v1.0.0.md) | Baseline `1.0.0` feature summary, upgrade notes, and external gate boundaries |
| [Security Policy](SECURITY.md) | Supported versions, trust boundaries, scope, and private vulnerability reporting |
| [Application Security Audit Report](docs/security/SECURITY_AUDIT_v1.0.0.md) | Comprehensive `v1.0.0` security audit, remediations (`SEC-01`–`SEC-05`), and threat links |
| [Development & Canonical Recovery Guide](docs/README.md) | Developer commands, canonical recovery, MFA setup, and admin troubleshooting |
| [Architecture](docs/ARCHITECTURE.md) | Service boundaries, design system layering, and public vs. editorial separation |
| [PostgreSQL 17 Migration Guide](docs/POSTGRESQL_MIGRATION.md) | Primary PostgreSQL runtime, SQLite transfer, `pg_dump`/`pg_restore`, and rollback procedure |
| [P22 Release Handoff & Rollback Runbook](docs/v1.0-p22-release-handoff.md) | Release checklist, verification ledger, and rollback procedure |
| [Acceptance Evidence Ledger](docs/v1.0-p20-acceptance-evidence-ledger.md) | Full `A01–A48` and `OP01–OP34` acceptance coverage matrix |
| [Changelog](CHANGELOG.md) | Chronological release and fix history |
| [Product Specification](PROJECT_SPEC.md) | Detailed behavioral contracts across `v0.5–v1.2.0` |

---

## v1.2.0 Maturity & External Release Gates

Engineering milestones **`P00–P21`**, **`v1.1.0` PostgreSQL 17 primary migration**, and **`v1.2.0` UI/UX & performance overhaul** are integrated on `main`. **Source-code milestone status** (`GitHub Releases`) remains distinct from **production deployment and clinical/scientific/legal approval** (`cms_release_gate`, which intentionally fails closed until real external operational, legal, and scientific gates `G01–G12` close).

---

## Usage Notice & Third-Party Attribution

This public repository is provided as a **technical showcase and portfolio reference**. **No open-source license is granted.** No public permission to copy, modify, redistribute, sublicense, or create derivative works from this codebase is granted beyond rights inherent in GitHub's Terms of Service; contact the repository owner for explicit written permission.

- Fonts: `Vazirmatn Variable` & `Inter Variable` bundled cleanly under the **SIL Open Font License 1.1** (`frontend/app/fonts/VAZIRMATN-OFL-1.1.txt`, `frontend/app/fonts/INTER-OFL-1.1.txt`).
- Scientific datasets retain their original licenses, including adapted **Foundational Model of Anatomy (FMA)** data (**CC BY 4.0**) and **CBIG** cortical network metadata (**MIT**). See [Third-Party Notices](docs/research/brain/v0.9.2c/THIRD_PARTY_NOTICES.md), [Brain Dataset](docs/research/brain/v0.9.2c/README.md), and [Assessments Dataset](docs/research/assessments/v0.9.4/README.md).
