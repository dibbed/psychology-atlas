# Psychology Atlas v1.0.0 Release Notes

- **Version:** `1.0.0` (Source-Code Milestone)
- **Schema baseline:** `0087_w14_privacy_erase_retention` (`201` managed runtime tables)
- **Integration status:** Integrated on `main` and security-hardened for `v1.0.0` source-code tagging (`W22-02`); **production deployment (`W22-03`), live privacy-erasure activation (`G06`), and independent scientific/legal content publication (`G05`, `G07`, `G12`) remain externally gated**.

> **Educational disclaimer:** Psychology Atlas is an educational study platform. It is not a medical device, diagnostic system, questionnaire scoring service, or substitute for qualified clinical care.

---

## Highlights in v1.0.0

### 1. Capability-Based Admin CMS & Authentication (`P01–P03`)
- Dedicated Persian RTL management workspace under `/admin-console` backed by isolated `/api/admin/` endpoints and session-bound CSRF (`AdminSession` + `django-otp` / `django-two-factor-auth`).
- Django Admin (`/admin/`) hardening requiring both verified MFA and an active CMS `AdminSession` (fail-closed `403 CMS_SESSION_REQUIRED` instead of redirect loops).
- Granular RBAC model across `188` ready capabilities, explicit `policy_lock` checks, ETag optimistic concurrency (`If-Match`), and append-only `AdminAuditEvent` logs.

### 2. Scientific Authoring, Source/Rights Governance & Multi-Domain Publication (`P04–P13`, `P16–P17`)
- Authoring, validation, candidate preview, version history, and review queues across **90 content kinds** and **104 governance resource types**, covering Core concepts/disorders/symptoms, DSM corpus & MASTER records, Therapies/Techniques, History (Psychologists, Theories, Timeline), Brain Atlas, Assessments Atlas, Clinical Cases, and Learning resources.
- Source registry and time-bound/scope-bound material rights governance enforced on both CMS publication preflight and public reader APIs (fail-closed redaction on revoked rights, archived sources, or stale reviews).
- Frozen manifest publication workflow, independent reviewer attestations with authorship-conflict detection, atomic multi-domain activation, withdrawal/reinstatement, and cross-process cache invalidation (`PublicGraphGeneration` + `signals.py`).
- Portable Citation Transfer v2 (`claim-context-v2` fingerprints across Quizzes, Flashcards, Daily Challenges, and Cognitive Distortion Practice) preserving learner history and preventing cross-operator leakage.

### 3. Privacy, Operational Resilience & Administration (`P14–P15`, `P18–P21`)
- Purpose-bound privacy reads/exports, single-query JWT erasure suppression checks, atomic/reconcilable privacy erasure workers, `PrivacyLegalHold` exclusions, and restore suppression manifests (`reconcile_privacy_suppressions`) — with destructive switches (`CMS_PRIVACY_ERASE_ENABLED`, `CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED`) fail-closed (`0`) until external policy sign-off.
- Durable job queue (`cms_jobs`, `cms_worker`) with leases, retry fencing, receipt-drift checks, bounded audit exports, and study-support operational diagnostics across `23` kind-action pairs without mutating canonical learner history.
- Versioned runtime configuration catalogs (`ReviewPolicy`, review deadlines, `SystemNotice` with isolated `NoticeRateThrottle`, transfer limits, privacy retention) with preview, history, and rollback.
- Fails closed with HTTP `503 DATABASE_SCHEMA_OUTDATED` when running against an unmigrated SQLite schema instead of masking missing-table errors or auto-migrating.
- Enforces security-patched dependency floors (`Django >=5.2.17,<6`, `djangorestframework >=3.18.3,<4`, `PyJWT >=2.15.1,<3`, `python-dotenv >=1.2.4,<2`, `next 16.4.6`) and application-level security hardening (`DRF_NUM_PROXIES=0`, strict `/account/two_factor/` `AdminSession`/pending gates, refresh active-user & logout ownership checks, uniform `255`-char `?q=` bounds, post-auth `<kind>` resolution, and [Security Audit v1.0.0](security/SECURITY_AUDIT_v1.0.0.md)).

---

## Upgrade & Migration Notes

When upgrading an existing canonical local database (such as a `0048` checkpoint) to `0087_w14_privacy_erase_retention`:

1. Stop local dev servers and take an online SQLite backup (`sqlite3.Connection.backup()`).
2. Rehearse `python manage.py migrate --noinput` against a disposable copy first.
3. Apply `python manage.py migrate --noinput` to the target database, then verify `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and `python manage.py check --fail-level WARNING`.
4. Never run flush, recreate, or blind `seed_mvp` commands against a live canonical database. See [Development & Recovery Guide](README.md) and [PostgreSQL Migration](POSTGRESQL_MIGRATION.md).

---

## Known Limitations & External Release Gates

Engineering milestones `P00–P21` and `W22-01` handoff preparation are integrated on `main`. Official production rollout (`W22-03`) and public content publication remain blocked pending external operational, legal, and scientific gates (`cms_release_gate` remains intentionally fail-closed with `release_ready=false` and `public_apply_authorized=false`):

- Target owner identity/MFA operational setup (`G01`) and HTTPS/TLS/secrets/CSRF configuration (`G02`)
- Target private artifact storage & supervised worker runtime (`G03`), shared multi-instance cache topology (`G04`), and representative backup/restore + RPO/RTO rehearsal (`G08`)
- Independent scientific/rights sign-off (`G05`), privacy retention/Legal Hold approval (`G06`), target publication authorization (`G07`), production SLA telemetry (`G10`), non-Chrome browser matrix acceptance, and explicit production deployment approval (`G12`)
