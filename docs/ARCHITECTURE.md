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
- **UI design system.** The root layout loads `tokens.css`, `globals.css`, `redesign.css`, then `components.css`. Domain styles extend the shared tokens. The public header measures its rendered height with `ResizeObserver` so sticky reading tabs and anchor scrolling account for wrapped breadcrumbs. Vazirmatn and Inter are self-hosted under the same-origin font policy.
- **URL and data state.** Global Search and the DSM explorer keep the search draft responsive and update browser history after typing settles. DSM derives the committed query, filters, and page from the URL, aborts superseded requests, and uses the same page size for its API request and page count. The overview renders an empty-reference state when Django reports that no public corpus is available.
- **Dual Auth & Session Isolation:** Public/learner endpoints use JWT (`VersionedJWTAuthentication` with erasure suppression checks). `/admin-console/*` and `/admin/` strictly isolate via cookie-bound `AdminSession`, `django-otp` MFA (`TOTPDevice`/`StaticDevice`), and origin-bound CSRF with `Cache-Control: no-store`.
- **Fail-Closed Publication & Rights Gate:** Public views and serializers pass through `public_rights` / `public_resources` / `public_visible`, preventing draft leakage or rights-restricted material display.
- **Deterministic Slugs & Server Scoring:** Seed and curated publication data rely on stable slugs/master IDs (`DSM5TR-*`); quiz, case, and study-session evaluations run strictly server-side scoped to `request.user`.
