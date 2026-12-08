# Changelog

All notable changes to Psychology Atlas. This project follows Semantic Versioning; a version listed here is not released until an authorized tag and GitHub Release exist.

## [Unreleased]

## [1.4.0] (Experience Architecture)

- Reorganize navigation around explore, study, practice and personal workspaces; add responsive mobile navigation and guest/member starting paths.
- Preserve safe learner return paths through sign-in, registration and account recovery; add readiness guards and private library filtering.
- Preserve partial global search results, URL-backed categories, keyboard search and reader section history; unify scientific reader navigation and comparison tables.
- Guide study-plan setup through explicit steps; improve time display, practice focus, quiz review and case navigation.
- Group CMS workspaces by existing permissions; surface queue summaries and schema field shortcuts without changing review, MFA or publication controls.
- Scope practice styles to prevent legacy exercise overflow; avoid speculative homepage navigation requests and record lab measurements.
- Add targeted browser and logic regressions. See [release notes](docs/RELEASE_NOTES_v1.4.0.md) and [local QA evidence](docs/ui/EXPERIENCE_ARCHITECTURE_QA_v1.4.0.json). Release and target production clearance remain independently gated.

## [1.3.0] (Reliability & Quality)

### User experience

- Add six keyboard-accessible DSM section links, ordered knowledge-graph paths with available source metadata, accessible graph selection and a clear empty DSM map state.
- See [release notes](docs/RELEASE_NOTES_v1.3.0.md) for exact verification scope and remaining limitations.

### Maintenance

- Integrate the reviewed frontend dependency and pinned GitHub Actions updates in a single candidate for current-main validation; retain the existing Django 5.2 dependency range.
- Require every backend, PostgreSQL, frontend and browser CI job to succeed before the existing required repository-hygiene check can pass.
- Preserve the existing social preview artwork alongside the expanded onboarding documentation.

### Verification

- Added registry-wide CMS API boundary tests for every content kind and governance resource, covering MFA, view-only restrictions, malformed proposals, missing domain permissions, denied audit events and unchanged record counts.
- Extended the synthetic PostgreSQL restore rehearsal with before/after snapshot markers and measured local recovery intervals. Production RPO/RTO and approval gates remain unverified.
- Added the production acceptance workstream with explicit remaining per-operation, staging, accessibility, scientific, rights and privacy criteria.

### Documentation

- Reorganized the repository landing page around the product, screenshots, Persian and English learner guides, and clear feedback paths. Added role-based setup, developer, operations and release-readiness guides, plus an index of historical evidence.
- Clarified active security maintenance, source-release versus deployment status, and safe isolated demo and database recovery instructions. No application or schema change is implied by these documentation updates.

## [1.2.0] — 2026-12-07 (UI/UX Redesign, Design System, Typography & Performance Overhaul)

### Added

- 2026-12-07 — Implemented a three-layer CSS design-token system (`frontend/styles/tokens.css`, `frontend/styles/components.css`) supporting **Warm Parchment Daylight Reading Mode** (default `[data-theme="light"]`) and **Calm Mineral Ink Dark Mode** (`[data-theme="dark"]`) with zero-flicker pre-paint theme initialization in `frontend/app/layout.tsx` and accessible `<ThemeToggle />` controls in `frontend/components/Nav.tsx` and `frontend/components/cms/CmsShell.tsx`.
- 2026-12-07 — Self-hosted SIL OFL 1.1 `Vazirmatn Variable` and `Inter Variable` `.woff2` fonts in `frontend/app/fonts/` loaded via `next/font/local` with zero external CDN requests (`font-src 'self' data:` CSP preserved).
- 2026-12-07 — Added reusable `<PaginationBar />` (`frontend/components/ui/PaginationBar.tsx`) across overgrown index directories (`/disorders`, `/concepts`, `/therapies`, `/psychologists`, `/theories`, `/timeline`, `/compare`), inline search form + quick query chips + 6-domain pathway grid + geometric SVG Brand Mark & Knowledge Constellation on `/`, balanced two-column Auth showcase with show/hide password toggle (`/login`, `/register`), and design documentation (`docs/ui/UI_UX_AUDIT_v1.2.0.md`, `docs/ui/DESIGN_SYSTEM.md`, `docs/RELEASE_NOTES_v1.2.0.md`, light/dark SVG repository banners).

### Changed

- 2026-12-07 — Replaced hardcoded dark hex surfaces across `frontend/app/globals.css`, `frontend/app/redesign.css`, `frontend/app/admin-console/cms.css`, and `backend/atlas/templates/two_factor/_base.html` with semantic tokens (fixing `/map` dark node card contrast, unifying fluid `H1` scales, elevating minimum typography to `>= 12px` globally, raising interactive hit targets toward `44px`, wrapping `/admin-console` cards in a multi-column grid with a single-row scrollable mobile sidebar ribbon, and translating `"جدیدترین anchor"` -> `"جدیدترین ثبت"` in `CategoryList.tsx`).
- 2026-12-07 — Refactored `README.md`, `docs/README.md`, `docs/ARCHITECTURE.md`, `PROJECT_SPEC.md`, and `BUILD_MANIFEST.json` to `1.2.0` with updated screenshots (`docs/images/`) and theme-aware GitHub banners.

### Performance

- 2026-12-07 — Isolated homepage overview fetching and reserved layout space during loading. Final local Lighthouse runs measured zero CLS, desktop LCP of 655 ms, and simulated mobile LCP of 2,765 ms. Loading Inter on demand reduced the first homepage transfer by about 49 KB.
- 2026-12-07 — Optimized `dsm_study_kit()` (`backend/atlas/dsm_views.py`) to project fields with `.values("self_test", "exam_tip", "display_type")`, cutting SQL query count on `/api/dsm/study-kit/` from **`441` to `3`** while preserving identical JSON contracts and `public_dsm_records` rights filtering (guarded by `assertNumQueries(3)` in `backend/atlas/tests_dsm.py`).

### Fixed

- 2026-12-07 — Restored shareable DSM page and filter state, handled duplicate search parameters and missing public DSM data, and kept keyboard focus during pagination.
- 2026-12-07 — Preserved study-plan context after sign-in and kept the public shell usable when browser storage is unavailable.
- 2026-12-07 — Added keyboard operation to chronology tabs, restored public landmark focus, improved mobile concept reflow and Brain Atlas label size, and added a focused 320px CMS regression check.

## [1.1.0] — 2026-12-06 (PostgreSQL 17 Primary Database Migration & Hardening)

### Changed

- 2026-12-06 — Switched primary runtime database configuration in `backend/config/settings.py` and `backend/.env.example` from SQLite to PostgreSQL (`DB_ENGINE=postgresql`, `CONN_HEALTH_CHECKS=True`, `POSTGRES_CONN_MAX_AGE`, `POSTGRES_TEST_DB=test_psychology_atlas`) backed by `psycopg[binary]>=3.2,<4` in `backend/requirements.txt`. Missing or unreachable PostgreSQL configuration fails closed instead of silently falling back to SQLite; isolated SQLite mode remains available only when `DB_ENGINE=sqlite` is explicitly set (updated CI/browser QA scripts under `scripts/` accordingly).
- 2026-12-06 — Updated documentation (`README.md`, `docs/README.md`, `docs/POSTGRESQL_MIGRATION.md`, `docs/ENGINEERING.md`, `BUILD_MANIFEST.json`, `docs/RELEASE_NOTES_v1.1.0.md`) for PostgreSQL 17 operations, backup/restore, data transfer, and rollback while preserving `v1.0.0` history and release artifacts intact.

### Added

- 2026-12-06 — Added management command `migrate_sqlite_to_postgres` (`backend/atlas/management/commands/migrate_sqlite_to_postgres.py`) providing read-only SQLite integrity/FK prechecks, migration parity validation, duplicate-import guards, atomic topological data transfer (`SET CONSTRAINTS ALL DEFERRED` -> `IMMEDIATE`), sequence synchronization, and normalized per-table SHA-256 verification (`--verify-only`) across all `201` managed tables and `369` validated foreign keys.
- 2026-12-06 — Added local PostgreSQL 17 cluster lifecycle and `pg_dump` / `pg_restore` helper script (`scripts/pg_local.ps1`) and regression suite (`backend/atlas/tests_v100_pg_migration.py`).

### Fixed

- 2026-12-06 — Added `frontend/app/favicon.ico` matching the platform SVG icon and overridden `backend/atlas/templates/two_factor/_base.html` with self-hosted RTL styling and an inline icon (removing external `cdnjs.cloudflare.com` CDN script/stylesheet links) to eliminate `/favicon.ico` console 404 errors across public, learner, and `/account/two_factor/` routes.

## [1.0.0] — 2026-12-06 (Admin CMS, Scientific Governance & Hardening — Source-Code Release)

### Security

- 2026-12-06 — Completed pre-release application-level security audit across all `851` Django URL routes (`177` CMS, `98` public/learner, `7` two-factor, `568` admin, `/` redirect) and `107` Next.js App Router files; remediated 5 concrete findings (`SEC-01`–`SEC-05`): set `REST_FRAMEWORK["NUM_PROXIES"]` default to `0` (`DRF_NUM_PROXIES=0`) preventing `X-Forwarded-For` throttle spoofing; tightened `CMSIntegrationMiddleware` on `/account/two_factor/` (`current_session()`) and `/account/two_factor/setup/complete/` (`cms_pending_until` / `cms_verified_at`); validated active user existence in `VersionedTokenRefreshSerializer` (eliminating `500 DoesNotExist` on hard-deleted user refresh) and normalized `str(token["user_id"])` ownership checks in `views.logout`; unified `MAX_SEARCH_QUERY_LENGTH = 255` (`bound_search_query`) across all public list/search endpoints including `DSMRecordListView` prior to empty-corpus checks; and fixed post-auth `<kind>` resolution in `ContentCreateView.get_permissions` plus `request._request` CSRF validation in `PendingSessionAuthentication.enforce_csrf`. Added `tests_v100_security_audit.py`, root `SECURITY.md`, and `docs/security/` (`SECURITY_AUDIT_v1.0.0.md`, `THREAT_MODEL_v1.0.0.md`, `ENDPOINT_SECURITY_MATRIX.md`, `REGRESSION_VERIFICATION_REPORT.md`).
- 2026-12-06 — Raised minimum dependency floors in `backend/requirements.txt` to `Django>=5.2.17,<6`, `djangorestframework>=3.18.3,<4` (remediating `CVE-2026-114138`, `CVE-2026-114136`, `CVE-2026-114137` present in `3.18.0`), `PyJWT>=2.15.1,<3` (remediating 15 PyPI/OSV advisories affecting `2.13.0`), and `python-dotenv>=1.2.4,<2`; added security regression coverage in `tests_v100_runtime_recovery.py` verifying nested-header/`alg=none` JWT rejection (`401`), non-text codec charset rejection (`400`, `charset=bz2_codec`), pathological `Accept` header handling, and anonymous fail-closed `POST /api/daily-challenge/` (`401`).

### Changed

- 2026-12-06 — Aligned release metadata (`BUILD_MANIFEST.json` Next.js `16.4.6`, `README.md` dependency matrix, `docs/RELEASE_NOTES_v1.0.0.md`, and `docs/v1.0-p22-release-handoff.md`) with merged `main` baseline `b4f8bf8` (`PR #65`) and separated source-code milestone release readiness (`W22-02` / `G09`, `G11`) from open production rollout and scientific/legal gates (`W22-03` / `G01–G08`, `G10`, `G12`).
- 2026-12-04 — Finalized `v1.0.0` application metadata (`frontend/package.json`, `frontend/package-lock.json`, `PROJECT_SPEC.md`, `BUILD_MANIFEST.json`), added [docs/RELEASE_NOTES_v1.0.0.md](docs/RELEASE_NOTES_v1.0.0.md), removed stale `v0.8.1` UI version text in `frontend/app/study/plans/page.tsx`, aligned `backend/.env.example` with `CSRF_TRUSTED_ORIGINS`, `DRF_NOTICE_RATE`, and fail-closed privacy flags, redesigned `README.md`, refreshed public showcase screenshots in `docs/images/`, and reconciled `docs/README.md`, `docs/README-history.md`, and `docs/v1.0-p22-release-handoff.md` with `origin/main` (`#63`) while preserving original commit ancestry (`no tag/release/deploy`).

### Fixed

- 2026-12-04 — Updated `verify_v2_download_rights()` in `backend/atlas/cms_learning_transfer_v2.py` to reconstruct the selected item list from the originating export job's durable `v2_export_binding` checkpoint instead of re-reading the temporary input selection manifest bytes, keeping unexpired v2 exports downloadable (and download-time live rights checks enforced) even after the input manifest expires and is cleaned up; added regression test `test_v2_export_download_succeeds_and_stays_rights_gated_after_input_manifest_cleanup` in `tests_v100_w13_transfer_v2.py`.
- 2026-12-04 — Updated `LearningTransferV2Panel.tsx` to await list refreshes before clearing `busy` after stage creation, rights resolution, and v2 import submission so in-flight `GET` requests never race MFA `step-up` session rotation (`request.session.cycle_key()`), and replaced the CodeQL-flagged domain substring check in `scripts/cms_p21_synthetic_sqlite_restore_qa.py` with an email `@` identity leak check.
- 2026-12-04 — Scoped the post-erasure reload check in `scripts/cms_w14_erase_retention_browser_qa.cjs` to the privacy region (`getByRole('region', { name: 'نگه‌داری قانونی و پاک‌سازی کنترل‌شده' }).getByText(/erased-/)`) to eliminate a Playwright strict-mode locator collision when both the account header and privacy region finish rendering before `.waitFor()`.
- 2026-12-04 — Removed stale `"بخش‌های بعدی"` / `"رابط آماده نشده"` sidebar placeholders from `frontend/components/cms/CmsShell.tsx` and unused `.cms-future` rules from `frontend/app/admin-console/cms.css` now that Brain, Assessment, Cases, and Publication Preflight workspaces are implemented; added the capability-gated `"صف انتشار"` (`/admin-console/publication-preflight`) sidebar link for users with both `cms_<domain>_view` and `cms_publication_validate_<domain>` (even without `cms_dashboard`), and added live Chromium sidebar assertions in `scripts/cms_p14_browser_qa.cjs`.
- 2026-12-04 — Completed local canonical SQLite migration recovery (`0048` -> `0087_w14_privacy_erase_retention`, zero data loss after online backup and rehearsal), isolated `/api/system-notice/` from the shared anonymous DRF bucket via `NoticeRateThrottle` (`DRF_NOTICE_RATE=600/min`) so multi-route browser navigation avoids `429 Too Many Requests` exhaustion, returned fail-closed actionable HTTP `503 DATABASE_SCHEMA_OUTDATED` diagnostics (with pending migration count, without auto-migrating or exposing raw `OperationalError` 500s) in `CMSIntegrationMiddleware.process_exception`, and blocked `/account/login/?next=/admin/` OTP-without-`AdminSession` redirect loops with `403 CMS_SESSION_REQUIRED` in `CMSAdminSite.login`. Updated local PowerShell recovery/auth instructions in `README.md` and `docs/README.md` and added `tests_v100_runtime_recovery.py`.
- 2026-12-03 — Fixed `VersionedJWTAuthentication.get_user()` in `cms_jwt.py` to join `privacy_restore_suppression` alongside `accountsecuritystate` via `select_related`, eliminating two redundant per-request suppression queries while preserving account erasure enforcement and restoring `<= 3` SQL queries on `/api/case-analytics/overview/` (`test_v0741_case_analytics_query_budget_is_bounded`, `test_v0743_large_personal_history_keeps_query_budget_and_response_caps`). Completed clean post-edit P20/P21 full-candidate verification (`1,390` tests SQLite & PG17 with `0` failures, `201`-table inventory, `cms_release_gate`, CI dossier/profile scripts, `npm run build` + `audit`, Windows public+a11y Chromium `104/104`, P14/W18/W19 Chromium) and reconciled `docs/v1.0-p20-acceptance-evidence-ledger.md` and `docs/v1.0-p22-release-handoff.md`.
- 2026-12-03 — Completed P18 & P19 local verification and integration: added zero-PII `privacy_retention` operational counts in `cms_operations_health.py` and `/admin-console/operations`, aligned `/admin-console/help` (`W19-02`) with W13-02 (`/content/learning-transfer`) and W14 (`/settings/retention`) capability-gated links and scope copy, and added post-restore W14 suppression manifest reconciliation (`reconcile_privacy_suppressions`) to both `cms_p21_synthetic_sqlite_restore_qa.py` and `cms_p21_synthetic_pg_restore_qa.py`. Verified SQLite & PG17 (56/56 each), synthetic SQLite & PG17 restore+suppression drills, and all 9 W18/W19 Chromium journeys (106/106 checks, 0 errors).
- 2026-12-03 — Completed P17 candidate preview `_SEARCH_FIELDS`/`_GRAPH_FIELDS` field-surface alignment (`disorder-symptom`, `dsm-corpus`, `dsm-record`, Core/Therapy graph links) and expanded `signals.py` `GRAPH_MODELS` + `public_scope` cache invalidation across Brain network/assessment child models, domain aliases/sources, Learning items, `GovernanceDecision`, `SourceSuccessor`, and `ContentState`.
- 2026-12-03 — Fixed `cms_artifacts.scoped_datasets()` omitting `"categories"` from research dataset section visibility so all nine explicit `cms_research_promotion.KINDS` (`categories`, `disorders`, `symptoms`, `concepts`, `therapies`, `techniques`, `psychologists`, `theories`, `timeline_events`) resolve consistently through review, promotion binding, and atomic publication lineage.
- 2026-12-03 — Fixed P14 durable privacy erasure worker finalization after intentional `revoke_account()` security-version bump, session/prior-export revocation, lost-response retry idempotency before subject bump, `AdminAuditEvent` non-UUID `request_id` crash during CLI suppression reconciliation, and `cms_release_readiness.py` `LearningTransferMappingDecision` unique column name (`stage_id`).
- 2026-12-03 — Hardened P13 Portable Citation Transfer v2 against post-export mutation, evidence detachment/replacement, source version drift, `SourceSuccessor` superseded sources, unrelated manual source mappings without persistent identifiers, cross-operator stage/step-up/import access, and purged-stage listing crashes; verified reconstructed target claim fingerprints across all four learning families and added full regression and 4-family browser QA coverage.
- 2026-11-30 — Frozen Brain and Assessment review manifests enforce reviewer independence against the selected proposals' draft authors as well as the person who froze the plan. Historical attestations remain visible and are excluded from current eligibility when the reviewer had an authorship conflict.
- 2026-11-30 — Creating or revoking a private publication attestation requires a fresh, single-use MFA confirmation bound to the manifest and exact decision. Retrying the same recorded decision returns its original receipt.

### Added

- 2026-12-03 — Delivered full v1.0 implementation and CI parity on `feature/v1.0-roadmap` through commit `6f5703870f05fcab97a629239185e2f52ecd1f25` (`1a72bc3`, `c3e71a8`, `b05c960`, `3f969fc`, `4355de6`, `6f57038`): portable Chrome/Linux browser QA fixes (`CORS_ALLOWED_ORIGINS`, `channel: "chrome"` only on `win32`, portable `.venv`/symlink handling, controlled outage `/api/system-notice/` exemption in `release_browser_qa.cjs`), POSIX fail-closed `CLEANUP_PLATFORM_UNAVAILABLE` guard in `tests_v100_w13_transfer_v2.py`, and CI verification of `CmsJobs.test.cjs`, `cms_p20_model_inventory.py --check`, and fail-closed `cms_release_gate` schema integrity on SQLite & PostgreSQL 17. Hosted GitHub Actions `CI` (`47183744689`, all 10 jobs `success`, including `Backend tests` 1,390 SQLite / `35` skipped and `Brain PostgreSQL` 1,390 PG17 / `15` skipped) and `CodeQL` (`47183744620`, `python` & `javascript-typescript` `success`) passed on `6f5703870f05fcab97a629239185e2f52ecd1f25`.
- 2026-12-03 — Completed P14 operational privacy retention enforcement (`cms_privacy_retention.py`, `apply_privacy_retention` CLI gated by `CMS_PRIVACY_RETENTION_ENFORCEMENT_ENABLED=0` and active `PrivacyLegalHold` exclusions), zero-PII restore suppression manifest export/reconciliation (`reconcile_privacy_suppressions --export-manifest/--manifest`), 2-hop FK/`NON_FK_SUBJECT_DISPOSITIONS` disposition coverage verification, and strict capability isolation separating `cms_privacy_erase`, `cms_privacy_export`, and `cms_privacy_sensitive_read`.
- 2026-12-02 — Reviewed Learning publication supports version-bound source and rights attestations, independent approval, fresh MFA, atomic activation and immutable receipts across four content kinds, with revocation-aware learner readers and history preservation.
- 2026-11-30 — Core and DSM releases require scoped scientific and rights decisions, explicit environment-bound approval and fresh MFA. Atomic Apply records an immutable receipt, activates a staged DSM corpus without rewriting prior versions, and updates public readers only after commit.
- 2026-11-30 — Core/Concept and DSM draft proposals can enter the private publication review queue, with scoped selection, immutable preparation dossiers, and live dependency rechecks.
- 2026-11-30 — Core and DSM dossiers support private, immutable review manifests with current public-reader impact, revision and archive intent, and a dry-run that leaves canonical content intact.
- Turn 08 W16-02: exact revision-bound, immutable private frozen review manifests for Learning, Brain and Assessment, with safe dry-run, idempotent freeze, actor-scoped receipt, a schema-checked digest, Persian UI and migration `0061`. **Review-only:** no public Apply/clearance or candidate data is exposed.
- Turn 08 W16-03: independent reviewer source/scientific/rights **attestation records** for W16 frozen manifests, per-kind capability and two-person gates, append-only evidence/revocation, fresh policy and source checks, redacted API status and Persian reviewer form, migration `0062`. Attestations are **not** legal/scientific publication clearance or authority for Apply.
- W16 plan-lineage schema preparation: migration `0063` adds a nullable self-reference and changes dossier binding to a foreign key for a possible later reinstatement plan. **No generic reinstatement operation is implemented.**
- Turn 07 W13-02 follow-up: versioned `claim-context-v2` evidence fingerprints cover prompts, answer keys, choices and linked Concept/Disorder state across all four Learning authoring kinds; original explanation-only evidence stays marked for review after additive migration `0060`.
- Permission-aware, paged, append-only Learning evidence history includes per-revision actor, timestamp, source changes/removal reasons and current-rights redaction. Historical source and learner data are not rewritten.
- W13 private, versioned source locators for individual QuizQuestion explanations, Flashcards, Daily Challenges and Distortion Practice, with stale-source/rights indicators and no automatic scientific approval or publication. Legacy Learning transfer fails closed for actively sourced content until a provenance-preserving transfer format is authorized.
- W13 Daily Challenge admin contract documents server-local date rotation, eligible-pool order and historical answer pinning; the existing scheduling engine is unchanged.
- Capability-based Admin CMS with MFA, revocable sessions, append-only audit, permission-aware Persian/RTL navigation and owner/curator/delegate roles.
- Canonical editors and governance for core content, concepts, DSM, therapy, history, Brain, Assessment, Learning, cases and privacy operations.
- Source and rights governance with scoped material/use decisions, evidence, expiry, review and public-read enforcement.
- CaseRevision publication workflow: review, frozen manifest, independent approval, MFA apply, idempotent receipts, withdrawal and **reinstatement**.
- Immutable P16 preparation dossiers with live dependency, source and rights rechecks for Learning, Brain and Assessment proposals.
- Turn 08: selection snapshots now bind current editorial-review and source-metadata-rights statuses, with bounded source inspection and fail-closed stale/missing-baseline rechecks.
- Turn 08: `GET /api/admin/publication/preparations/{id}/candidate-preview/` projects the **exact sealed private candidate** only to a scope-authorized admin; public payload, approval and publication remain unavailable.
- Turn 08 continuation: revision-pinned private candidate field-change footprint, bounded reader-impact topology for the Brain/Assessment/Learning selection kinds, permission-scoped exact-alias ambiguity, and debounced slug-only private autocomplete. Public post-Apply projection is still unavailable without a frozen authorized manifest.
- Turn 08 W17 follow-up: private candidate impact now lists **only registered public Reader routes** and marks missing Brain Network / Flashcard detail and Brain/Assessment Compare routes honestly. A read-only witness checks existing public Brain/Assessment roots via canonical public selectors, including the old and proposed parents of a retargeted relation, without exposing drafts or granting publication.
- Public Search now disambiguates exact Brain/Assessment aliases present in already visible rights-cleared search results, reporting capped pages as incomplete and rendering Persian links to the distinct public identities. Uses already prefetched payloads to preserve the historical 13-query budget; no extra alias SQL queries. Final local QA: SQLite Atlas 1,248 (1,221 PASS/27 SKIP), PostgreSQL17 211/211 PASS, Chrome 32/32 PASS (3 screenshots, 0 JS errors).
- Durable job queue with leases, fenced retries, queue triage, worker-poll evidence and receipt-drift detection.
- Release-readiness API and fail-closed `cms_release_gate` CLI.
- P20 model/content/governance inventory and migration, FK, UNIQUE and NOT NULL integrity gates.
- P22 release handoff, deployment preparation, rollback runbook and owner acceptance checklist.

### Changed

- Public readers fail closed on stale reviews, revoked rights, archived sources, restricted text or restricted metadata.
- Restricted Symptom descriptions are redacted from Disorder detail instead of only from Symptom endpoints.

### Fixed

- 2026-11-21: Materialize the rights-checked SourceReference IDs for the public Brain hierarchy graph before executing the per-link provenance query. This preserves all scientific/rights filters while preventing PostgreSQL from repeatedly inlining expensive source-validation predicates into correlated hierarchy checks. Reproduced GitHub's 60-second statement timeout; the identical 41-test integration suite now passes on a fresh disposable PostgreSQL cluster with matching timeouts.
- W13-02: ETag changes on relevant source/right/context drift, repeated identical source submissions do not generate duplicate revisions, source removal without a real reason is rejected, and a failed AuditEvent insert rolls back the whole evidence revision.
- W13-02: Persian Learning Evidence UI refetches after parent content saves, discards stale asynchronous responses, protects both staged/unadded inputs and changed source locators from unintended navigation, and reuses current source/rights state during history pagination.
- W13-01: Admin Distortion Practice snapshots and simulations now revalidate active target/choice Concept dependencies after subtype and active-state drift and deny invalid previews without writing learner history.
- Turn 08 W16-00 (F03): P16 Learning publication dependency fingerprints now include Concept `subtype` even without an `updated_at` change; invalid target/active choice Concept types reject stale preparation while preserving historical choices.
- Turn 08 W16-00 follow-up: inactive historical choices remain fingerprinted without incorrectly blocking new preparation when current options are eligible.
- Turn 08 W16-01 follow-up: immutable Selection snapshots now invalidate on ReviewTask version/decision-context drift and Learning claim evidence/source metadata/rights drift.
- 2026-11-13: Allow fresh reviews for withdrawn case revisions and unblock review renewal after source changes while retaining stale-manifest and MFA gates.
- 2026-11-13: Expose case reinstatement to authorized administrators and refresh publication plan and revision-history statuses after actions.
- Withdrawn case revisions can be reinstated through a fresh, separately approved and MFA-guarded plan, preserving the original publication timestamp and historical attempts.
- Learning previews and preparation reject whitespace-only active choices.
- Preparation dossiers become stale when a learning item or its dependency loses public visibility.
- Physical foreign-key, uniqueness and idempotency-key nullability drift is reported as a release blocker instead of silently accepted.

### Security

- 2026-11-21: Upgrade pinned Next.js from `16.4.3` to `16.4.6` (including the npm lockfile) to address all five then-open GitHub Dependabot alerts affecting Next.js on `main` (2 critical, 1 high, 2 moderate). Local `npm audit --audit-level=low` now reports **0 vulnerabilities**. Alert closure on the default branch must be verified after the actual merge and Dependabot re-scan; this code change is not a release or production deployment.
- Public rights scopes are applied consistently across list, detail, search, graph and nested serializers, including embedded Symptom text.
- Publication actions require a live admin session, capability checks, independent approval where policy requires it, and single-use MFA step-up bound to the manifest.
- No scientific, legal or rights approval is fabricated by fixtures or tests.

### Known limitations

- Portable citation/provenance transfer v2 (`0086_w13_portable_transfer_v2`) is implemented and verified locally and in hosted CI across all four learning families (`quiz`, `flashcard`, `daily`, `distortions`), while real legal/editorial redistribution clearance (`G05`) remains externally gated. Existing v1 transfer continues to reject source-bound exports with 409 rather than silently lose provenance.
- W17 candidate preview and public Search/Graph/Compare parity are locally and CI verified (`tests_v100_w17_*`, `cms_turn08_browser_qa.cjs`), while target multi-instance shared cache topology (`G04`) stays externally gated.
- Multi-domain publication, withdrawal, and restore mechanics are locally and CI verified across Case and the 7 editorial/learning domains (`P07–P13`, `P16`), while real scientific/rights attestations (`G05`), publishing authority (`G07`), legal/retention activation flags (`G06`), worker supervision/storage/representative backup/TLS/secrets (`G01–G03`, `G08`, `G10`), non-Chrome browser matrix acceptance, and production deployment authorization (`G12` / `W22-03`) remain `BLOCKED_EXTERNAL`.
- Real scientific/rights attestations, retention/legal-hold policy, representative backup/restore, target TLS/secrets, production monitoring, and per-model end-to-end acceptance remain open (`cms_release_gate` continues to fail closed by design).
- Source-code release tagging (`W22-02`) is tracked on GitHub Releases once `main` integration and security checks pass; no production deployment or public content publication has been performed (`W22-03`).
