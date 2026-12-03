# Changelog

All notable changes to Psychology Atlas. This project follows Semantic Versioning; a version listed here is not released until an authorized tag and GitHub Release exist.

## [Unreleased] — v1.0.0 (Admin CMS)

### Fixed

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
- Multi-domain publication, withdrawal, and restore mechanics are locally and CI verified across Case and the 7 editorial/learning domains (`P07–P13`, `P16`), while real scientific/rights attestations (`G05`), publishing authority (`G07`), legal/retention activation flags (`G06`), worker supervision/storage/representative backup/TLS/secrets (`G01–G03`, `G08`, `G10`), maintainer PR review/skip sign-off on `main` (`G09`), and explicit release/deployment authorization (`G11–G12`) remain `BLOCKED_EXTERNAL`.
- Real scientific/rights attestations, retention/legal-hold policy, representative backup/restore, target TLS/secrets, hosted CI and per-model end-to-end acceptance remain open.
- No v1.0.0 tag, release, deployment or public publication has been performed.
