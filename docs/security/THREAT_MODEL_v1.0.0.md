# Psychology Atlas v1.0.0 — System Threat Model

**Baseline:** `v1.0.0` (`main` integration + application-level security hardening)  
**Scope:** Django 5.2 / DRF 3.18 Backend (`/api/*`, `/api/admin/*`, `/account/*`, `/admin/*`), Next.js 16.4 Frontend (`frontend/app/**`), Private Storage (`CMS_ARTIFACT_ROOT`), Durable Workers (`cms_worker`), SQLite / PostgreSQL 17 Data Stores, and CI/Supply Chain.

---

## 1. Security Objectives & Critical Assets

| Asset Class | Examples | Confidentiality | Integrity / Authenticity | Availability / Safety |
|---|---|---|---|---|
| **CMS Credentials & MFA Secrets** | Staff passwords, `TOTPDevice.bin_key`, `StaticToken`, `AdminSession`, CSRF secrets | Critical (no exposure via API/admin) | Critical (`security_version`, device binding) | Throttled brute-force protection |
| **Learner Credentials & JWTs** | Learner passwords, `access` (30m), `refresh` (7d), blacklisted tokens | High (hashed PBKDF2, Bearer transport) | Critical (`security_version`, erasure check) | Rate-limited (`DRF_ANON_RATE` / `DRF_USER_RATE`) |
| **Learner Personal Workspace** | `UserNote`, bookmarks, `StudyPlan`, `StudyBlock`, `StudySession`, `CaseAttempt`, `PrivacyExport` | High (`request.user` & purpose-bound CMS) | Critical (server-authoritative scoring, legal holds) | Bounded queries & pagination |
| **Scientific & Editorial State** | Unpublished `ContentRevision`, `GovernanceRecord`, Frozen Manifests, DSM RAW payloads | High (fail-closed until approved/published) | Critical (ETag `If-Match`, append-only audit, 2-person checks) | Cached public projections with version invalidation |
| **Private File Artifacts** | Research intakes, v2 transfer zips/JSON, personal privacy exports | Critical (`CMS_ARTIFACT_ROOT`, 5MB/expiry) | Critical (SHA-256 verification, `O_NOFOLLOW`) | Bounded file counts/sizes (`TransferLimits`) |
| **Canonical Database** | Production / Canonical SQLite & PostgreSQL schemas (`0087_w14_privacy_erase_retention`) | High | Critical (fail-closed `503 DATABASE_SCHEMA_OUTDATED`) | Online backups & restore suppression reconciliation |

---

## 2. Actors & Privilege Levels

| Actor | Auth Mechanism | Reachable Surfaces | Explicit Non-Capabilities |
|---|---|---|---|
| **Anonymous Public Visitor** | None (`AllowAny`) | Public read-only Atlas `/api/*` projections, `/api/system-notice/`, `/api/auth/{login,refresh,register}/`, `/api/admin/auth/{csrf,login,account-recovery/redeem}/`, `/` | Cannot access `/api/*` `IsAuthenticated` routes, `/api/admin/*` non-auth routes, `/account/two_factor/*` profile/tokens, or `/admin/*` |
| **Authenticated Learner** | `VersionedJWTAuthentication` Bearer token | All public reads + owner-scoped learner endpoints (`/api/notes/`, `/api/study/*`, `/api/case-attempts/*`, `/api/auth/{me,logout}/`) | Rejected (`403 UNAUTHENTICATED`) by all `171` `/api/admin/*` endpoints and `/admin/*`; cannot access other learners' objects |
| **Pending-MFA Staff User** | Django session (`cms_pending_until`) + rotated CSRF | `/api/admin/auth/{verify,complete,logout}/`, `/account/two_factor/{setup,qrcode,setup/complete}/` (only during active 5m window) | Blocked from all `171` CMS APIs (`403 UNAUTHENTICATED`), `/account/two_factor/`, `/backup/tokens/`, `/disable/`, and `/admin/` |
| **Scoped / Role-Restricted CMS Operator** | `AdminSessionAuthentication` + confirmed TOTP/recovery | Subset of `/api/admin/*` matching explicit `RolePolicy` capabilities & domain/record assignments | Cannot self-escalate, exceed delegation ceiling, read `raw-preview` (`cms_research_raw_read`), read/export/erase learner PII, or access CMS Owner routes |
| **CMS Owner (`cms_owner`)** | `AdminSessionAuthentication` + TOTP + fresh `step_up` MFA | Role delegation, system settings with rollback, recovery generation, privacy/release gates | Cannot single-handedly demote the last owner; privacy erase/retention stays blocked when flags=`0`; cannot publish without non-conflicting attestations & gates |
| **Durable Background Worker** | Trusted CLI (`cms_worker`) / Django management commands | Processes leased `AdminJob` queues & privacy/transfer/intake workers | Re-verifies operator active status, capability, session validity, and `policy_lock()` before applying side effects |

---

## 3. Trust Boundaries & Attack Vectors (STRIDE)

```mermaid
flowchart TB
    Internet["Untrusted Browser / API Client"] -->|HTTPS / Reverse Proxy| NextProxy["Next.js 16.4 Edge / Rewrites<br/>CSP · XFO: DENY · no-store CMS"]
    Internet -->|Bearer JWT + ?q=...| PublicAPI["Django REST Public & Learner API<br/>(98 routes · VersionedJWT · AnonRateThrottle)"]
    NextProxy -->|"Same-origin Cookie + X-CSRFToken<br/>(/api/admin/*, /account/*)"| CMSAPI["Django CMS & Two-Factor Gate<br/>(177 + 7 routes · AdminSession + MFA)"]
    CMSAPI -->|CMS_ARTIFACT_ROOT| Files["Private JSON Storage<br/>(os.O_NOFOLLOW · SHA-256 · 5MB)"]
    CMSAPI --> DB["ORM / policy_lock()<br/>(SQLite / PostgreSQL 17 · 201 tables)"]
    PublicAPI --> DB
    Worker["cms_worker (Leased Jobs)"] --> DB
    Worker --> Files
```

### Key Threat Scenarios & Mitigations Verified in `v1.0.0`

| ID | Threat / Abuse Vector | Impact | Implemented Control & Hardening |
|---|---|---|---|
| **T-01** | **Spoofed `X-Forwarded-For` header bypassing `AnonRateThrottle` / brute-force IP buckets** | Password stuffing & availability exhaustion via disposable IP rotation | **`SEC-01` Fixed:** `NUM_PROXIES` defaults to `0` (`DRF_NUM_PROXIES=0`) in `backend/config/settings.py` so DRF keys rate limits by `REMOTE_ADDR` (unless explicitly opted in behind a trusted proxy). CMS login/recovery throttles already key strictly on `REMOTE_ADDR`. |
| **T-02** | **Direct `/account/login/` OTP wizard bypassing CMS `AdminSession` lifecycle to access 2FA management** | Accessing `/account/two_factor/` profile or hitting Django Admin loop outside bound `AdminSession` | **`SEC-02` Fixed:** `CMSIntegrationMiddleware` enforces active `current_session()` on `/account/two_factor/` (`ProfileView`), `/backup/tokens/`, and `/disable/`, and requires live `cms_pending_until > now` or `cms_verified_at` on `/account/two_factor/setup/complete/` as well as `setup/` and `qrcode/`. |
| **T-03** | **Cross-user refresh-token DoS & 500 error on deleted-user token refresh** | Learner B blacklisting Learner A's refresh token; unhandled `DoesNotExist` 500 on `/api/auth/refresh/` | **`SEC-03` Fixed:** `views.logout` enforces `str(token.get("user_id")) == str(request.user.pk)` (`400` mismatch). `VersionedTokenRefreshSerializer.validate()` verifies `User.objects.filter(pk=user_id, is_active=True).exists()` inside `policy_lock()` returning clean `401` on deleted/inactive accounts. |
| **T-04** | **Unbounded `?q=` substring queries across public catalog list views** | Excessive DB `LIKE '%...%'` string scanning across multi-field queries | **`SEC-04` Fixed:** Uniform `MAX_SEARCH_QUERY_LENGTH = 255` (`bound_search_query`) enforced across `search_variants()`, `TherapyListView`, `TechniqueListView`, `PsychologistListView`, `TheoryListView`, `TimelineEventListView`, `DisorderListView`, `ConceptListView`, `DSMRecordListView` (even on empty corpus), and `study_scope_catalog_view` (matching existing `200`-char CMS limits). |
| **T-05** | **Cross-User BOLA/IDOR on personal notes, bookmarks, study plans, blocks, sessions, and branching cases** | Reading or corrupting another learner's study/assessment state | All `52` authenticated learner routes scope DB queries explicitly by `user=request.user`; cross-user attempts return `404`/`400` leaving target state intact (verified across 17-endpoint IDOR matrix in `tests_v100_security_audit.py`). |
| **T-06** | **Pre-auth route enumeration / parser side-channel on `/api/admin/content/<kind>/` and `/api/admin/artifacts/`** | Unauthenticated kind probing (`404` vs `403`) or `415` masking CSRF errors | Fixed `ContentCreateView.get_permissions` to resolve unknown `<kind>` after auth (`403 UNAUTHENTICATED`), and fixed `PendingSessionAuthentication.enforce_csrf` to pass `request._request` so invalid CSRF rejects `403 CSRF_FAILED` before parser inspection. |
| **T-07** | **Public exposure of unapproved drafts, restricted text, or superseded rights through compare/graph/search** | Premature or copyright-restricted scientific content exposure | `cms_public_rights.py` enforces source, scientific-review, and material-rights checks identically at public query and serializer boundaries (`DisorderCompare`, `TherapyCompare`, `Brain`, `DSM`, `Assessments`, `Cases`, `Search`). |
| **T-08** | **Path traversal, symlink upload/download escape, and XSS/SVG/HTML payload injection via artifacts** | Arbitrary server file read/write or stored browser script execution | Server-generated UUID storage keys inside resolved `CMS_ARTIFACT_ROOT`, strict `.json`-only + 5MB caps, `os.O_NOFOLLOW` open/stat verification, SHA-256 checksums, `JSONRenderer`-only CMS responses, and `Content-Disposition: attachment`. |
| **T-09** | **PostgreSQL/SQLite query-param DoS or missing-table masked 500s on unmigrated deployments** | Raw traceback/SQL leakage or silent inconsistent state | Fail-closed HTTP `503 DATABASE_SCHEMA_OUTDATED` in `CMSIntegrationMiddleware`, sanitized `AdminAPIView.handle_exception`, positive bounded pagination (`AtlasPagination` <= 100), and single-query JWT security checks. |

---

## 4. Residual Architectural Trade-offs (Tracked for Future Releases)

1. **Learner JWT storage in browser `localStorage` (`frontend/lib/auth.ts`):** Learner access (`30m`) and refresh (`7d`) tokens reside in `localStorage` rather than `HttpOnly` cookies (unlike Admin CMS sessions which strictly use `HttpOnly` `SameSite=Lax` cookies). Mitigated by CSP and React escaping; moving learner sessions to `HttpOnly` cookies is tracked for post-`v1.0.0`.
2. **Next.js App Router `'unsafe-inline'` in `script-src` (`frontend/next.config.ts`):** Retained for static Next.js App Router hydration compatibility; no `dangerouslySetInnerHTML`, `eval`, or `Function` sinks exist in application code, verified by static review and CodeQL JS/TS analysis. Nonce-based CSP requires dynamic server rendering per request.
3. **Learner login rate limiting (`AnonRateThrottle` `120/min`) vs. CMS account lockout (`5/5min`):** Learner `/api/auth/login/` relies on IP throttling (hardened with `NUM_PROXIES=0`) rather than CMS's dual account+IP DB lockouts; adding per-account backoff without enabling email-enumeration / lock-out DoS is tracked post-`v1.0.0`.
4. **Externally Gated Operational & Legal Controls (`W22-03` / `G01–G12`):** `CMS_PRIVACY_ERASE_ENABLED=0`, `CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=0`, `CMS_ACCOUNT_RECOVERY_PROVIDER=""`, `DEBUG` / TLS proxy headers (`DRF_NUM_PROXIES` behind real TLS reverse proxy), and `cms_release_gate` remain fail-closed until target infrastructure and human legal/scientific sign-offs occur.
