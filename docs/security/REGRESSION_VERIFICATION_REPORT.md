# Psychology Atlas v1.0.0 — Security & Regression Verification Report

**Report Date:** 2026-12-06  
**Target State:** `fix/v1.0.0-app-security-audit` (branched from merged `main` commit `4e6520e360d2109809ec66b23a2c730a9c17101c`)  
**Database Safety:** All runtime, migration, and browser verification commands executed exclusively against disposable SQLite databases in OS temporary directories; the canonical SQLite database remained untouched (`SHA256=dbab13465d5507942d3c76c4266582beaf4b3f97e7db83e0c56b3fa975f29927`).

---

## 1. Local Post-Edit Verification Results

| Check / Suite | Scope & Conditions | Exact Result | Disposition |
|---|---|---|---|
| `manage.py check --fail-level WARNING` | Post-edit Django system configuration checks | **PASS** (0 issues, exit `0`) | Pass |
| `manage.py makemigrations --check --dry-run` | Post-edit migration graph (`0001`–`0087`) | **PASS** (`No changes detected`, exit `0`) | Pass |
| `scripts/cms_p20_model_inventory.py --check` | Live Django model/route/capability introspection | **PASS** (`187` Atlas + `14` infra = `201` tables, `90` content kinds, `104` governance types, `188` ready capabilities, `0` unassigned) | Pass |
| Focused Security + Core Auth/Revision/Artifact/Job/Privacy Suites | `tests_v100_security_audit`, `tests_search_validation`, `tests_v100_runtime_recovery`, `tests_v100_p01`, `tests_v100_p02`, `tests_v100_p06_artifacts`, `tests_v100_p06_jobs`, `tests_v100_p14_privacy`, `tests_v100_p14_privacy_export` (disposable SQLite) | **141 tests run in 131.387s — OK (`138 PASS`, `3 SKIP`, `0 FAIL/ERROR`)** | `3` skips are `has_select_for_update` PostgreSQL-only concurrency tests in `p14_privacy` / `p14_privacy_export` (covered in hosted CI PostgreSQL 17 job). |
| Frontend `tsc --noEmit` (`npm run typecheck`) | TypeScript strict typecheck | **PASS** (exit `0`) | Pass |
| `node frontend/components/cms/CmsDomains.test.cjs` | CMS schema/concurrency/ETag/reconciliation unit contracts | **PASS (`11/11`)** | Pass |
| `node --test frontend/components/cms/CmsJobs.test.cjs` | CMS upload/CSRF/session rotation unit contracts | **PASS (`11/11`)** | Pass |
| `node --experimental-strip-types frontend/app/assessments/assessment.selfcheck.mjs` | Assessment query/filter/pagination validation | **PASS** | Pass |
| `npm run build` (`NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api`) | Next.js `16.4.6` production build | **PASS** (`72/72` static/app routes built cleanly) | Pass |
| `node scripts/cms_browser_qa.cjs` | Production Next.js + real Django + Chrome (`158.0.8127.108`) + disposable SQLite | **PASS (`47/47` checks, `0` browser errors)** — includes `"Maintained MFA profile is reachable through same-origin proxy"`, `HttpOnly`/`SameSite=Lax` cookie checks, no `localStorage` CMS tokens, `320px` RTL overflow checks | Chromium-only; local HTTP. |
| `node scripts/cms_w13_transfer_v2_browser_qa.cjs` | Production Next.js + real Django + Chrome + disposable SQLite (4-family Transfer v2) | **PASS (`15/15` checks, `0` browser errors)** | Synthetic SQLite (`G05` remains external). |
| `python -m compileall -q atlas config` & `pip check` | Bytecode compilation & dependency consistency | **PASS** (`No broken requirements found`) | Pass |
| PyPI OSV Batch Advisory Query (`.venv`) | Live query across all `21` installed Python packages | **PASS (`0` vulnerabilities across `21` packages)** | Pass |
| `npm audit --audit-level=low` | Frontend `package-lock.json` tree | **PASS (`found 0 vulnerabilities`)** | Pass |
| `manage.py check --deploy` | Disposable `DEBUG=0`, non-default `SECRET_KEY`, `ALLOWED_HOSTS=127.0.0.1` | **PASS** (exit `0`; `2` expected optional warnings: `security.W005` HSTS subdomains & `security.W021` HSTS preload) | Target HTTPS/domain policy decided on deployment (`G02`). |
| `manage.py cms_release_gate` | Disposable `0087` SQLite release-gate audit | **Fail-closed `RELEASE_BLOCKED` (exit `1`)** — `201/201` tables, `1942/1942` columns, `1547/1547` NOT NULLs, `35/35` uniques, `369/369` FKs (`missing 0`) | Intended (`W22-03` external blockers active). |

---

## 2. Targeted Security Test Additions (`atlas/tests_v100_security_audit.py`)

`backend/atlas/tests_v100_security_audit.py` establishes permanent CI/local regression coverage for:

1. **`test_every_non_auth_cms_route_fails_closed_for_anon_learner_inactive_and_pending_mfa`** — Walks `get_resolver().url_patterns` dynamically across all non-auth `/api/admin/*` endpoints and tests `anon`, authenticated learner, inactive staff, and password-only `pending_mfa` callers, verifying `403` fail-closed denial, post-auth unknown `<kind>` resolution (`403` unauth vs `404` owner), and pre-parser CSRF enforcement (`403` instead of `415` on `/api/admin/artifacts/`).
2. **`test_every_learner_authenticated_endpoint_denies_anonymous`** — Dynamically enumerates every `IsAuthenticated` learner `/api/*` endpoint (`52` routes) and asserts unauthenticated requests receive `401`.
3. **`test_trace_and_unauth_options_never_succeed_or_leak`** — Verifies `TRACE` returns `403`/`405` and unauthenticated `OPTIONS /api/admin/me/` fails closed (`403 UNAUTHENTICATED`).
4. **`test_num_proxies_zero_prevents_xff_rate_limit_bypass`** — Verifies `NUM_PROXIES=0` prevents `X-Forwarded-For` IP spoofing from bypassing DRF throttling (`429`).
5. **`test_two_factor_profile_and_setup_complete_require_valid_cms_session_or_pending_window`** — Verifies `/account/two_factor/` denies direct `/account/login/` sessions (`403`), permits live `AdminSession` (`200`), revokes immediately upon `AdminSession` revocation (`403`), and rejects expired `cms_pending_until` on `/account/two_factor/setup/complete/` (`403`).
6. **`test_jwt_refresh_deleted_inactive_and_cross_user_logout_isolation`** — Verifies cross-user `POST /api/auth/logout/` is rejected (`400`) without blacklisting another user's refresh token, and inactive or hard-deleted user refresh attempts fail cleanly with `401` (never `500`).
7. **`test_registration_mass_assignment_and_serializer_fields_are_restricted`** — Confirms `/api/auth/register/` ignores injected `is_staff`/`is_superuser`/`is_active` flags and `/api/auth/me/` exposes `{id, email}` only.
8. **`test_cross_user_bola_idor_matrix_blocks_learner_b_across_personal_endpoints`** — Exercises 17 learner object endpoints across notes, case attempts/analytics, study plans/blocks/sessions verifying cross-user isolation.
9. **`test_search_query_length_bounds_reject_oversized_q`** — Verifies 256-character `?q=` triggers `400` across all 11 public catalog/search endpoints and `/api/study/scope-catalog/`.
10. **`test_upload_extension_content_type_and_privacy_fail_closed_defaults`** — Verifies path traversal / HTML upload rejection (`INVALID_UPLOAD`) and fail-closed `CMS_PRIVACY_ERASE_ENABLED=False` / `CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=False`.

---

## 3. Canonical Database Integrity Verification

- File: `backend/data/psychology_atlas.sqlite3`
- SHA-256: `dbab13465d5507942d3c76c4266582beaf4b3f97e7db83e0c56b3fa975f29927`
- Migration state: `0087_w14_privacy_erase_retention` (0 pending migrations; verified integrity & foreign keys prior to and untouched throughout audit).

---

## 4. Full-Suite CI & Security Scanning Gate

This branch is submitted via pull request into protected `main` so GitHub Actions executes the full 10-job matrix across SQLite (`ubuntu-latest`), **PostgreSQL 17** (`ubuntu-latest`, exercising all `has_select_for_update` concurrency tests), Chromium release QA + extended CMS QA, repository hygiene, `CodeQL` (`python` + `javascript-typescript`), and `Dependency Review` prior to merge and prior to `v1.0.0` tagging.
