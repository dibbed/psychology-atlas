# Psychology Atlas v1.2.0 Release Notes

**Release Scope:** UI/UX Redesign, Centralized Light/Dark Design System, Self-Hosted Persian Typography, Accessibility & Frontend/Backend Performance Overhaul (built atop preserved `v1.1.0` PostgreSQL 17 primary database & `v1.0.0` governance baseline)  
**Target Version:** `1.2.0` (`v1.0.0` and `v1.1.0` tags/releases preserved untouched)

---

## Highlights & Improvements

### 1. Three-Layer Design System (`Light Paper Default + Dark Ink Mode`)
- Introduced `frontend/styles/tokens.css` implementing Primitive (`--raw-*`), Semantic (`--bg`, `--surface`, `--text`, `--accent`, `--border-control`, etc.), and Component tokens across **Warm Parchment Daylight Reading Mode** (`[data-theme="light"]`, default) and **Calm Mineral Ink Dark Mode** (`[data-theme="dark"]`).
- Added accessible `ThemeToggle` controls in both public `<Nav />` (desktop + mobile panel) and `<CmsShell />`, hydrated synchronously pre-paint in `frontend/app/layout.tsx` (`localStorage("pa-theme")` + `prefers-color-scheme`) with zero flash.
- Migrated scattered dark-only hardcoded colors across `globals.css`, `redesign.css`, `cms.css`, and Django `two_factor/_base.html` to semantic variables (including resolving unreadable dark node cards on `/map` and hover surfaces).

### 2. Self-Hosted Bilingual Persian Typography & WCAG 2.2 AA Legibility
- Bundled SIL Open Font License 1.1 **`Vazirmatn Variable`** (`46.3 KB`) and **`Inter Variable`** (`48.3 KB`) in `frontend/app/fonts/` loaded via `next/font/local` (`--font-persian`, `--font-latin`) — zero third-party font CDNs, full `font-src 'self' data:` CSP compatibility.
- Eliminated sub-`12px` micro-text (`0` nodes `< 12px` across public, learner, and CMS routes; down from `794` on `/psychologists`, `553` on `/theories`, `433` on `/timeline`, `345` on `/concepts`, `302` on `/dsm`, `247` on `/therapies`).
- Unified inconsistent `H1` headings (`70px/54px/34px/42px`) into a calibrated fluid editorial clamp (`40px` domain titles, `48px` homepage hero) and raised interactive control hit targets to `44px`.

### 3. Information Architecture, Reader Ergonomics & Core Web Vitals (`CLS: 0.00`)
- Replaced `/`'s `Suspense`-blocking async fetch with an isolated `<Suspense>` boundary around overview counts (`AtlasNumbersSection`), stabilized `<HomeStudyEntry />` skeleton geometry, and reserved scrollbar gutter space (`scrollbar-gutter: stable`) — dropping Homepage **CLS from `0.62–1.00` to `0.00`** and **LCP from `388 ms` to `165 ms`**, reaching **`100 / 100 / 100 / 100`** on both Desktop and Mobile Lighthouse audits.
- Added instant search + quick topic chips + 6-domain pathway grid + original inline SVG Knowledge Constellation on `/`.
- Paginated all overflowing atlas directories (`/disorders`, `/concepts`, `/therapies`, `/dsm`, `/psychologists`, `/theories`, `/timeline`) via reusable `<PaginationBar />` (cutting `/disorders` height from `29,991px` to `3,817px`), repaired `/compare` card metadata separation, replaced redundant 12-item header chrome with contextual breadcrumbs, balanced `/login` and `/register` into two-column cards with password visibility toggles, laid out `/admin-console` into a 2-column grid with a compact `1`-row horizontal mobile navigation ribbon and localized CMS sort options (`"جدیدترین ثبت"` / `"قدیمی‌ترین ثبت"`).

### 4. Backend Query Optimization (`/api/dsm/study-kit/`)
- Eliminated `438` redundant deferred-field ORM queries inside `dsm_study_kit()` (`backend/atlas/dsm_views.py`) by projecting fields directly with `.values("self_test", "exam_tip", "display_type")`, preserving identical public rights filtering and JSON payload while cutting query count from **`441` -> `3` (`-99.3%`)** and locking it with an explicit `assertNumQueries(3)` regression check in `backend/atlas/tests_dsm.py`.

---

## Preserved Contracts & Compatibility

- Zero schema/migration alterations (`0001_initial` through `0087_w14_privacy_erase_retention`, `201` managed tables).
- PostgreSQL 17 remains the fail-closed primary database; all canonical user accounts, CMS workflows, MFA/CSRF boundaries, public rights gates, and Playwright QA selector hooks remain intact.
- External production rollout & clinical/legal sign-offs (`W22-03` / `G01–G12`) remain separate from this `v1.2.0` source-code release.
