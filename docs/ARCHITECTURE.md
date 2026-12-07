# Architecture

```text
Next.js 16.4 App Router UI (Persian RTL · Design Tokens Light/Dark · Self-Hosted Vazirmatn & Inter · Strict CSP)
   ↓ HTTP / JSON (Public Projections + Learner JWT | Same-Origin Cookie/MFA/CSRF Admin CMS Rewrites)
Django 5.2 REST API (PublicRights & Review Gate | Capability RBAC + policy_lock | Schema Guard)
   ↓
Application Services & Domain Modules (atlas/*)
   ↓
Django ORM
   ↓
PostgreSQL 17 (primary, fail-closed)  |  SQLite (explicit DB_ENGINE=sqlite override for isolated CI/demos)
```

## Important Boundaries

- **Frontend / Database Isolation:** Next.js communicates exclusively via HTTP/JSON APIs and never touches database engines directly.
- **UI Design System Layering (`frontend/styles/`):** Central `tokens.css` (Layer 1 primitives, Layer 2 `[data-theme="light"]` / `[data-theme="dark"]` semantic tokens, Layer 3 geometry) and `components.css` sit independently of business logic, enforcing a minimum `12px` typography floor, `>= 44px` interactive touch targets, logical RTL CSS, and self-hosted `Vazirmatn` + `Inter` variable fonts matching strict CSP (`font-src 'self' data:`).
- **Dual Auth & Session Isolation:** Public/learner endpoints use JWT (`VersionedJWTAuthentication` with erasure suppression checks). `/admin-console/*` and `/admin/` strictly isolate via cookie-bound `AdminSession`, `django-otp` MFA (`TOTPDevice`/`StaticDevice`), and origin-bound CSRF with `Cache-Control: no-store`.
- **Fail-Closed Publication & Rights Gate:** Public views and serializers pass through `public_rights` / `public_resources` / `public_visible`, preventing draft leakage or rights-restricted material display.
- **Deterministic Slugs & Server Scoring:** Seed and curated publication data rely on stable slugs/master IDs (`DSM5TR-*`); quiz, case, and study-session evaluations run strictly server-side scoped to `request.user`.
