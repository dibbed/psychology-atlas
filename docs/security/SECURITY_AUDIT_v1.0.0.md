# Psychology Atlas v1.0.0 — Application Security Audit Report

**Audit Date:** 2026-12-06  
**Target Baseline:** `v1.0.0` (`main` integration commit `4e6520e360d2109809ec66b23a2c730a9c17101c` + hardening branch `fix/v1.0.0-app-security-audit`)  
**Standards Applied:** OWASP ASVS v4.0 (Auth, Session, Access Control, Input Validation, File/Storage), OWASP API Security Top 10 (API1–API10), CWE, GitHub CodeQL (`security-extended`), PyPI OSV & `npm audit`

---

## 1. Executive Summary

Prior to finalizing the `v1.0.0` source-code tag and GitHub Release, Psychology Atlas underwent a comprehensive codebase and runtime application-level security audit extending beyond dependency upgrades (`PR #67`). All **851** live Django URL patterns (`177` `/api/admin/*`, `98` `/api/*`, `7` `/account/*`, `568` `/admin/*`, `1` `/` redirect) and **107** Next.js App Router files (`frontend/app/**`) were programmatically enumerated, inspected in source, and exercised with controlled automated tests against disposable SQLite instances plus headless Chrome browser journeys.

The baseline architecture was found to be **exceptionally well segmented** across public projections, owner-scoped learner APIs, MFA-bound CMS sessions, and private filesystem storage. Five concrete hardening findings (**`SEC-01`–`SEC-05`**) were identified during source inspection and dynamic attack-surface fuzzing/probing; **all five were fixed cleanly, covered by permanent regression tests (`backend/atlas/tests_v100_security_audit.py`), and verified green without mutating the canonical database.**

> **Release Scope Boundary:** This audit certifies source-code and local/CI engineering controls for milestone `W22-02`. Production rollout (`W22-03`), live privacy erasure/retention activation (`G06`), external recovery messaging (`G01`), TLS proxy tuning, and independent scientific/legal content approvals (`G05`, `G07`, `G12`) remain intentionally fail-closed and externally gated.

---

## 2. Attack-Surface Enumeration & Architectural Controls Verified

Full route-by-route metadata, methods, auth classes, capabilities, ownership constraints, validation, data exposure, and test coverage status are documented in [Exhaustive Endpoint & Route Security Matrix](ENDPOINT_SECURITY_MATRIX.md).

### Key Verified Defensive Baseline

1. **Zero Unprotected Privileged Endpoints (`171 / 171`):** Programmatic inspection and 4-actor live request sweeps (`tests_v100_security_audit.py`) confirm every non-auth `/api/admin/*` route inherits `AdminAPIView` (`AdminSessionAuthentication` + `AdminPermission` + non-null `capability`), sets `Cache-Control: no-store`, validates session-bound CSRF, sanitizes `DatabaseError` / unhandled exceptions (`WRITE_FAILED` / `INTERNAL_ERROR`), and rejects anonymous callers, normal learners, inactive staff, and password-only pending-MFA sessions with `403 UNAUTHENTICATED`.
2. **Learner BOLA/IDOR Isolation (`52 / 52` authenticated `/api/*` routes):** All learner personal APIs (notes, bookmarks, study plans/blocks/sessions, case attempts, case analytics, SRS reviews, daily challenge `POST`) scope queries strictly to `request.user` and fail closed (`401`) for anonymous or revoked/erased JWT callers (`test_every_learner_authenticated_endpoint_denies_anonymous`, 17-endpoint cross-user IDOR matrix).
3. **Public Rights & Draft Fail-Closed Enforcement:** `cms_public_rights.py` enforces archived-source, incomplete-review, and restricted material/text redaction identically across detail, compare (`disorder`, `therapy`), graph, search, Brain, DSM, Assessments, Cases, and Learning readers.
4. **Injection & File Handling Hygiene:** Zero raw string-interpolated SQL statements, zero `dangerouslySetInnerHTML` / `eval` / `Function` sinks across Next.js frontend components, CSV audit/domain exports contain only whitelisted non-formula metadata tokens, and all artifact I/O is confined inside resolved `CMS_ARTIFACT_ROOT` via `os.O_NOFOLLOW`, 5 MB size caps, `.json`-only upload restriction, and SHA-256 checksums.
5. **Fail-Closed Operational Switches:** `CMS_PRIVACY_ERASE_ENABLED=False`, `CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=False`, `CMS_ACCOUNT_RECOVERY_PROVIDER=""`, `DEBUG` defaults safe (`0` for deployment checks), and `cms_release_gate` remains fail-closed (`RELEASE_BLOCKED`).

---

## 3. Remediated Findings (`SEC-01` through `SEC-05`)

| ID | Severity | CWE / OWASP | Affected Files & Symbols | Root Cause & Security Impact | Remediation & Regression Evidence |
|---|---|---|---|---|---|
| **`SEC-01`** | Medium | CWE-290 / API4 | `backend/config/settings.py` (`REST_FRAMEWORK["NUM_PROXIES"]`), `backend/.env.example` | `NUM_PROXIES` was unset (`None`), causing DRF `AnonRateThrottle` & `NoticeRateThrottle` to trust client-supplied `X-Forwarded-For` headers directly (`XFF` rotation bypassed login/register/search throttling). | Configured `"NUM_PROXIES": int(os.getenv("DRF_NUM_PROXIES", "0"))` (`DRF_NUM_PROXIES=0` default) so throttling binds to `REMOTE_ADDR` until explicitly configured behind a verified reverse proxy. Verified by `test_num_proxies_zero_prevents_xff_rate_limit_bypass`. |
| **`SEC-02`** | Medium | CWE-287 / ASVS V2.8 | `backend/atlas/cms_integration.py` (`CMSIntegrationMiddleware.process_view`) | Direct `/account/login/` OTP authentication allowed reaching `/account/two_factor/` (`ProfileView`) without an active CMS `AdminSession`, and `/account/two_factor/setup/complete/` lacked explicit active pending-window (`cms_pending_until > now` / `cms_verified_at`) verification. | Required active `current_session()` on `/account/two_factor/`, `/backup/tokens/`, and `/disable/`; required active `cms_pending_until > now` or verified marker on `setup/`, `qrcode/`, and `setup/complete/`. Verified by `test_two_factor_profile_and_setup_complete_require_valid_cms_session_or_pending_window` and live Chromium `cms_browser_qa.cjs` (`47/47`). |
| **`SEC-03`** | Medium | CWE-639, CWE-755 / API1 | `backend/atlas/cms_jwt.py` (`VersionedTokenRefreshSerializer`), `backend/atlas/views.py` (`logout`) | `/api/auth/refresh/` threw unhandled `500 DoesNotExist` if the subject user row was hard-deleted outside suppression tracking and omitted explicit `is_active=True` pre-validation; `/api/auth/logout/` did not verify the submitted refresh token belonged to `request.user` (`str(token['user_id']) == str(request.user.pk)`), letting another authenticated learner blacklist someone else's refresh token if obtained. | Added active user check (`User.objects.filter(pk=user_id, is_active=True).exists()`) returning clean `401` before `super().validate()`, and enforced string-normalized `token['user_id']` ownership inside `views.logout`. Verified by `test_jwt_refresh_deleted_inactive_and_cross_user_logout_isolation` & `JWTRevocationTests`. |
| **`SEC-04`** | Low–Medium | CWE-770 / API4 | `backend/atlas/search_utils.py`, `backend/atlas/views.py`, `backend/atlas/dsm_views.py` | Multiple public catalog list views (`Therapy`, `Technique`, `Psychologist`, `Theory`, `Timeline`, `Disorder`, `Concept`, `DSMRecord`, `study/scope-catalog/`) accepted unbounded `?q=` query strings (`search_variants()` only bounded when called from global search, and `DSMRecordListView` checked corpus before `?q=`). | Added centralized `MAX_SEARCH_QUERY_LENGTH = 255` + `bound_search_query()` across `search_variants()` and every public list/search view (validated before empty-corpus early returns in `DSMRecordListView`). Verified by `test_search_query_length_bounds_reject_oversized_q` across 12 routes. |
| **`SEC-05`** | Low | CWE-200, CWE-352 / ASVS V4.1 | `backend/atlas/cms_content_views.py` (`ContentCreateView.get_permissions`), `backend/atlas/cms_views.py` (`PendingSessionAuthentication.enforce_csrf`) | Discovered by exhaustive 171-route fuzz/probe tests: (a) `ContentCreateView.get_permissions` resolved `REGISTRY` via `capability(kind)` before `AdminPermission`, returning `404` instead of `403` to unauthenticated callers on unknown `<kind>`; (b) `PendingSessionAuthentication.enforce_csrf` passed DRF `Request` to `CSRFCheck`, triggering `MultiPartParser` (`415`) on `POST /api/admin/artifacts/` with JSON + invalid CSRF before rejecting CSRF (`403`). | Deferred unknown `<kind>` lookup to authenticated view execution (`capability = "cms_enter"` fallback in `get_permissions`), and passed `getattr(request, "_request", request)` to `CSRFCheck` in `PendingSessionAuthentication.enforce_csrf`. Verified in `test_every_non_auth_cms_route_fails_closed_for_anon_learner_inactive_and_pending_mfa`. |

> **Prior Baseline Security Hardening (`PR #67`, merged at `4e6520e`):** Dependency floors raised in `backend/requirements.txt` (`Django>=5.2.17,<6`, `djangorestframework>=3.18.3,<4` fixing `CVE-2026-114138`/`114136`/`114137`, `PyJWT>=2.15.1,<3` resolving 15 OSV advisories, `python-dotenv>=1.2.4,<2`), `POST /api/daily-challenge/` anonymous `401`, nested-header/`alg=none` JWT rejection (`401`), and `bz2_codec` non-text charset rejection (`400`) verified in `tests_v100_runtime_recovery.py`.

---

## 4. Supply Chain, Static Analysis & Database Integrity

- **Python Packages:** `.venv` audited against PyPI OSV (`21` installed packages, **0 vulnerabilities**), `pip check` clean, `python -m compileall -q atlas config` clean.
- **Node Packages:** `npm audit --audit-level=low` reports **0 vulnerabilities** across frontend dependencies (`Next.js 16.4.6`).
- **GitHub Security Alerts (`origin/main` baseline):** **0** open CodeQL code-scanning alerts, **0** open Dependabot alerts, **0** Secret Scanning alerts (`REGRESSION_VERIFICATION_REPORT.md` tracks post-merge verification after PR merge).
- **Canonical SQLite Database:** Verified untouched (`backend/data/psychology_atlas.sqlite3`), schema head `0087_w14_privacy_erase_retention`, `SHA256=dbab13465d5507942d3c76c4266582beaf4b3f97e7db83e0c56b3fa975f29927`, `PRAGMA integrity_check=ok`, `foreign_key_check=[]`.

---

## 5. Residual Risks & Operational Recommendations

1. **Reverse-Proxy Configuration (`DRF_NUM_PROXIES`):** When deploying behind Nginx, Cloudflare, or a load balancer, operators must set `DRF_NUM_PROXIES` to the exact trusted proxy hop count and strip external `X-Forwarded-For` headers at the edge so rate-limit keying remains unspoofable.
2. **Learner Token Storage (`localStorage`):** Learner JWTs (`30m` access / `7d` refresh) are stored in browser `localStorage` rather than `HttpOnly` cookies (unlike Admin CMS `AdminSession` cookies). Keep strict CSP and dependency hygiene until post-`v1.0.0` `HttpOnly` cookie migration.
3. **Learner Credential Brute-Force:** Learner `/api/auth/login/` relies on `AnonRateThrottle` (`120/min`, IP-bound) without CMS-style dual account+IP lockouts; evaluate per-account exponential backoff post-`v1.0.0`.
4. **Nonce-Based CSP:** Next.js App Router retains `'unsafe-inline'` in `script-src` for static route compatibility; consider dynamic nonce middleware in future dynamic deployments.

See [Threat Model v1.0.0](THREAT_MODEL_v1.0.0.md), [Endpoint Security Matrix](ENDPOINT_SECURITY_MATRIX.md), and [Security Regression Verification Report](REGRESSION_VERIFICATION_REPORT.md) for full details.
