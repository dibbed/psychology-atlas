# Security Policy

> **Educational & Clinical Safety Notice:** Psychology Atlas is an educational study and scientific-governance platform. It is **not** a medical device, diagnostic service, psychological scoring engine, or substitute for qualified clinical care.

---

## Supported Versions

| Version / Branch | Security Support Status | Notes |
|---|---|---|
| `main` (current source) | **Active maintenance branch** | Security fixes, dependency review, CodeQL and regression verification through protected pull requests. |
| Latest published source release | Current source-code milestone | See [GitHub Releases](https://github.com/dibbed/psychology-atlas/releases/latest) and `main` for subsequent fixes. |
| Older tags | Not independently maintained | Preserved for traceability; use the current release or `main` as appropriate. |

See the [latest release](https://github.com/dibbed/psychology-atlas/releases/latest), [public repository operations](docs/PUBLIC_REPOSITORY_OPERATIONS.md) and [release readiness](docs/RELEASE_READINESS.md).

---

## Reporting a Vulnerability

Please **do not open a public GitHub issue, discussion, or pull request** containing exploit payloads, credentials, or undisclosed vulnerability details.

Instead, submit reports privately via **GitHub Private Vulnerability Reporting** under the repository's **Security** tab (Security Advisories -> *Report a vulnerability*). When available, include:

- The affected route, Django view, Next.js page/rewrite, dependency, or commit SHA;
- Clear, reproducible proof-of-concept steps against a disposable local instance;
- Expected versus observed authorization, validation, or isolation behavior;
- Realistic attack preconditions and impact;
- Sanitized logs or screenshots with all credentials, tokens, cookies, and personal data removed.

Please avoid including private health information, live tokens, or sensitive personal data in reports. Allow reasonable time for validation, fix verification, and advisory coordination prior to public disclosure.

---

## Architecture & Trust Boundaries

Psychology Atlas separates public educational discovery, personal learner study state, and privileged editorial/privacy administration across isolated boundaries:

1. **Public Atlas APIs (`/api/*`, read-only `GET`)** — Served under DRF `AllowAny` with `VersionedJWTAuthentication` optional identification. Content visibility fails closed on unapproved revisions, archived sources, incomplete scientific reviews, or expired/restricted material rights (`cms_public_rights.py`).
2. **Learner Workspace (`/api/*`, `IsAuthenticated`)** — Uses short-lived JWT `access` (`30m`) and `refresh` (`7d`) tokens bound to per-user `security_version` (`VersionedJWTAuthentication`) and single-query erasure suppression checks (`PrivacyRestoreSuppression`). Every learner-owned resource (notes, bookmarks, case attempts, study plans, blocks, sessions) is strictly scoped to `request.user`.
3. **Privileged Admin CMS (`/api/admin/*`)** — Completely isolated from learner JWTs. Every non-auth endpoint inherits `AdminAPIView` (`AdminSessionAuthentication` + `AdminPermission` + explicit non-empty `capability`), enforces `HttpOnly` `SameSite=Lax` cookie sessions (`AdminSession` in DB), MFA via TOTP or one-time static recovery tokens (`django-otp` / `django-two-factor-auth`), rotated session-bound CSRF tokens, `Cache-Control: no-store`, ETag optimistic concurrency (`If-Match`), and step-up MFA for high-risk actions.
4. **Django Admin (`/admin/*`) & Two-Factor Endpoints (`/account/*`)** — Gated by `CMSIntegrationMiddleware` and `CMSAdminSite`: `/admin/` requires both verified MFA and an active CMS `AdminSession` (failing closed with `403 CMS_SESSION_REQUIRED`); `/account/two_factor/`, `/backup/tokens/`, and `/disable/` require an active `AdminSession`; setup/QR/completion routes require an active `cms_pending_until` enrollment window.
5. **Private File Storage & Async Jobs** — JSON-only uploads and server-generated exports are confined within `CMS_ARTIFACT_ROOT`, opened with `os.O_NOFOLLOW`, hashed with SHA-256 on write and download, and processed by lease-fenced `cms_worker` handlers that re-verify live sessions, permissions, and `policy_lock` before applying effects.
6. **Production Privacy & Content Gates** — Destructive privacy erasure (`CMS_PRIVACY_ERASE_ENABLED=0`), retention enforcement (`CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=0`), external recovery delivery (`CMS_ACCOUNT_RECOVERY_PROVIDER=""`), and public release apply (`cms_release_gate`) remain fail-closed (`0` / blocked) until external legal, privacy, infrastructure, and scientific sign-offs (`G01–G08`, `G10`, `G12`) are completed.

---

## Scope Notes

### In Scope
- Authentication, MFA binding, session revocation, step-up enforcement, and JWT/CSRF bypasses
- Broken Object-Level Authorization (BOLA/IDOR), privilege escalation, capability bypass, or cross-operator leakage
- Rights-restriction or unapproved draft/private-dossier leakage through public readers, compare endpoints, search, or graph APIs
- Injection (SQLi, XSS, SSTI, CSV formula injection), path traversal, symlink escape, SSRF, or unsafe redirects
- Rate-limit bypasses (e.g., proxy header spoofing), unbounded query/request memory exhaustion, or sensitive trace/error exposure
- Verified vulnerable dependencies in `backend/requirements.txt` or `frontend/package-lock.json`

### Out of Scope
- Scientific-content disagreements, DSM educational summaries, or non-security UX feature requests
- Self-XSS requiring manual browser console paste or attacks requiring physical access to an already unlocked administrator session
- Reports solely claiming missing production deployment gates (`G01–G12`) that are intentionally documented as disabled/fail-closed in source configuration
- Automated vulnerability scanner output without a clear, relevant finding against current source

---

## Historical security evidence

These v1.0.0 audits record the scope and results of that release. They are not a guarantee of current or future security; report new findings against the affected revision.

- [Application Security Audit Report (`v1.0.0`)](docs/security/SECURITY_AUDIT_v1.0.0.md)
- [System Threat Model (`v1.0.0`)](docs/security/THREAT_MODEL_v1.0.0.md)
- [Exhaustive Endpoint & Route Security Matrix](docs/security/ENDPOINT_SECURITY_MATRIX.md)
- [Security Regression Verification Report](docs/security/REGRESSION_VERIFICATION_REPORT.md)
