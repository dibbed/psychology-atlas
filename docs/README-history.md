# Archived public README

Historical reference from the public main branch before the portfolio documentation revision. Current status belongs in the root README and release records.

# Psychology Atlas — v0.9 · Brain Atlas + Assessments Atlas

[![CI](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml)
[![CodeQL](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml)
[![Latest release](https://img.shields.io/github/v/release/dibbed/psychology-atlas?display_name=tag)](https://github.com/dibbed/psychology-atlas/releases)

یک وب‌اپ Full-Stack فارسی و RTL برای یادگیری تعاملی روان‌شناسی. پیاده‌سازی v0.9 اطلس مغز و اطلس ابزارهای سنجش را با هویت‌های مستقل، منابع علمی، حقوق ثبت‌شده و جست‌وجو/گراف سراسری ارائه می‌کند. این اطلس‌ها محتوای آموزشی‌اند؛ پرسش‌نامه، نمره‌گذاری یا استنتاج تشخیصی ارائه نمی‌کنند. قراردادهای StudyPlan، StudyBlock، StudySession و موتورهای یادگیری نسخه‌های پیشین حفظ شده‌اند.

The v0.9 implementation targets **v0.9.0**, following the repository's full-SemVer annotated-tag convention. The [2026-10-09 release audit](../docs/Psychology_Atlas_v0.9_Final_Release_Audit_2026-10-09.md) records scientific/data verification, measured performance and the final production-browser/accessibility gates. [GitHub Releases](https://github.com/dibbed/psychology-atlas/releases) is the authority for published tags and release status; implementation records do not imply deployment.

> این نرم‌افزار آموزشی است و ابزار تشخیص، درمان، ارزیابی صلاحیت بالینی یا جایگزین ارزیابی حرفه‌ای نیست.

## Usage and licensing

این repository برای **نمایش عمومی، portfolio و بررسی فنی** منتشر شده است و انتشار عمومی آن به معنی open-source بودن پروژه نیست.

**No open-source license is granted.** مگر با اجازه کتبی جداگانه از صاحب حقوق، مجوز عمومی برای استفاده، کپی، تغییر، بازتوزیع، sublicense یا ساخت derivative work از کد اعطا نشده است؛ به‌جز دسترسی‌ها و قابلیت‌هایی که Terms of Service خود GitHub برای میزبانی، مشاهده و قابلیت‌های پلتفرم مانند fork الزاماً فراهم می‌کند.

اگر برای استفاده‌ای خارج از این محدوده به مجوز نیاز داری، ابتدا باید اجازه صریح صاحب repository را دریافت کنی.

This code usage notice does not override licenses on credited third-party scientific data. The selected Brain FMA data are adapted under CC BY 4.0; CBIG network metadata retain their MIT notice. Those licenses permit commercial reuse within their respective scopes. See the [Brain data attribution](../docs/research/brain/v0.9.2c/THIRD_PARTY_NOTICES.md).

## V1.0-P09 — History/Attribution/Chronology controlled authoring · 2026-10-31

P09 is locally completed for **34 History kinds** (Psychologist, Theory, Timeline, directional relations, aliases and claim-source links); four kinds are legitimately empty. This is **private editorial authoring and review**, not canonical scientific publication. Chronology respects exact date precision and citation debt; source_checked does not imply final scientific review.

A reproducible direct-import cycle in the P09 registry was fixed and isolated regression added. Final local checks after that patch: **880 SQLite backend tests with 0 failures and 9 PG-only skips**, **72/72 disposable PostgreSQL 17 tests**, **13/13 Chromium QA**, **22/22 frontend CMS Node assertions**, frontend typecheck/build, no high-severity npm audit issues and Django migration drift zero.

The real local SQLite was migrated to **0046_v100_p09_history_domains** after backed-up disposable rehearsal: **1,385 History anchors** and matching revisions, total **6,226 ContentState**; all **4,841 previous states and revisions** and **166 other tables** were preserved; SQLite integrity and FK checks passed. The backup is retained. Public psychology/history list APIs and anonymous admin denial were smoke-tested after migration.

**Boundary:** uncommitted local source, no GitHub CI/PR/release or deployment. Owner MFA is still not verified; P16 handles dynamic publication. Next: P10 Brain curator. See [P09 handoff](../docs/v1.0-p09-handoff.md) and [P09 browser report](../docs/v1.0-p09-browser-report.json).
## V1.0-P08 — Therapy/Technique controlled authoring · 2026-10-31

Local P08 extends the existing CMS to **34 typed content kinds**, including all **17 Therapy/Technique taxonomy, alias, relation and source-link models**. Scoping, atomic revision/audit, scientific/source re-review, immutable history, source/rights binding and Persian editor are shared with P01–P07. TherapyBookmark and TherapyNote remain outside editorial writes. The admin public Therapy comparison reuses the existing public endpoint's canonical projection, now intersecting P05 resource rights; it is not therapeutic ranking, publication or a draft showcase.

The actual local SQLite advanced to additive migration `0045_v100_p08_therapy_domains` only after a verified backup, disposable DB rehearsal and backend tests. The comparison confirmed all 166 unrelated tables, 4,124 older anchors and user-owned data were retained; **717 new therapy anchors**, total **4,841**. Full backend: 871 tests without failures, 9 PG-only skips; isolated PostgreSQL 17: 63/63 passed; P08 live synthetic browser: 13/13 passed, 3 screenshots; frontend Next 16.4.3 build/typecheck and Node tests passed, `npm audit` 0 vulnerabilities. A final rights-focused 36-test suite passed after the full run.

Actual local Owner MFA enrollment is still outstanding, and CI/PR/production/release/P16 publication have not been executed. See the [P08 handoff](../docs/v1.0-p08-handoff.md) and [browser report](../docs/v1.0-p08-browser-report.json).

## V1.0-P07 — Core, Concept and DSM authoring · 2026-10-31

The **local implementation** now covers 17 typed Category/Disorder/Symptom/Concept/DSM entity and relation kinds. Persian/RTL admin routes support scoped list/detail, explicit field and relation editors, immutable revision history, versioned draft creation/edit, scientific/source review, server-side validation, private candidate preview and audited archive intent. DSM has scoped corpus tree, corpus metadata comparison, graph neighborhood, study preview and guarded raw archive access. Drafts, review decisions and archive requests **do not publish, activate, delete or withdraw canonical content**; P16 owns that capability.

The original local SQLite was backed up and then advanced from `0043` to `0044_v100_p07_content_domains`. All 165 unrelated table contents and schema fingerprints matched the pre-migration backup; existing accounts and all 17 canonical/anchor counts were preserved. Backend acceptance: **860 tests, zero failures, nine intentional PostgreSQL-only skips**. Disposable PostgreSQL 17 acceptance: **52 passed, zero skips**, including P02/P04 concurrency. Chromium production-mode P07 acceptance: **16 passed and three screenshots**, with a real synthetic MFA session and no canonical changes. Next.js was raised to **16.4.3** after a critical advisory on 16.3.8, and `npm audit` reports **zero known vulnerabilities**; production build, typecheck and all 11 P07 frontend transport tests passed.

**Important remaining boundary:** the local real Owner account exists and retains its capability but does not yet have a confirmed MFA device. The synthetic browser owner has MFA and proves the UI/API flow, not the real Owner's enrollment. Remote CI, PR/commit, production deployment and publication have not been performed. See the [P07 handoff](../docs/v1.0-p07-handoff.md), [P07 work contract](../docs/v1.0-p07-work-contract.md) and [sanitized browser evidence](../docs/v1.0-p07-browser-report.json).

## V1.0-P06 — Durable jobs, private artifacts and research intake · 2026-10-30

Locally verified: private JSON upload/quarantine/validation, scoped downloads, durable intake jobs and immutable staging decisions are connected to the existing CMS. Explicit expired-file cleanup uses native Windows handles and retains files with historical dependencies; physical cleanup is unavailable on other platforms. Source/rights dependencies retain the existing scientific/publication boundaries. Final checks:813 SQLite tests (9 PostgreSQL-only skips),245 PostgreSQL tests (no skips),90 production-browser checks, build and typecheck passed. No canonical promotion or deployment is implied. See the [P06 handoff and verification ledger](../docs/v1.0-p06-handoff.md) and [browser evidence](../docs/v1.0-p06-browser-report.json). Run the separately managed worker with `python manage.py cms_worker --once` for one eligible job; no worker is started by importing the application.

## V1.0-P05 — Sources, scoped rights and Persian terminology · 2026-10-11

`/admin-console/sources` manages bibliography and dependency impact through persisted, versioned source plans. Preview and apply share validation under the existing policy and Brain locks; checked Assessment/Brain provenance remains protected. Merge/split require explicit identity, field choices and consumer mappings. The bibliography list loads impact in the scoped detail view.

`/admin-console/rights` and `/admin-console/terminology` bind immutable proposals and explicit reviewer decisions to the exact resource version. Rights distinguish unknown, restricted, conflict, expiry and revocation for each material/use scope. Public consumers intersect effective rights with existing scientific/public gates; pending proposals grant no permission or withdrawal. Persian proposals retain EN/FA, alternatives, source locators and RTL preview without changing canonical scientific/Assessment authorization fields. Additive migration `0041_v100_p05_source_governance` creates no legacy approvals or rights backfill.

See the [P05 handoff](../docs/v1.0-p05-handoff.md), [source API](../docs/v1.0-p05-source-api.md), [governance API](../docs/v1.0-p05-governance-api.md) and [browser evidence](../docs/v1.0-p05-browser-report.json). Run `node scripts/cms_governance_browser_qa.cjs` after the same production QA build used by P03/P04. Its evidence and rights fixtures are explicitly synthetic, non-scientific and isolated. Private evidence uploads are covered by the P06 section above; deployment and canonical publication remain later milestones.

## V1.0-P04 — Scientific review workflow · 2026-10-10

`/admin-console/reviews` connects the current Category/Disorder proposal adapters to a real queue, scoped reviewer assignment, evidence/source locator forms and immutable decision history. Submit, source check and scientific approval are separate commands. Decisions bind the exact draft revision hash, canonical base, source identities and locators, Disorder source-link membership/notes, Category dependency and review policy version. Stale approval blocks further decisions and requires an explicit reopen/resubmission; it never changes legacy canonical visibility or grants publication.

Solo-owner requires explicit self-review acknowledgement. Two-person excludes every author of the proposal from its review, including owners and superusers. The core policy page requires owner authority, a separate settings capability, exact ETag, bound MFA step-up and an audited reason; switching the policy back does not revive old approvals. Migration `0040_v100_p04_review_workflow` adds review tasks/decisions/policy history without creating decisions for legacy content.

See the [P04 handoff](../docs/v1.0-p04-handoff.md) and [browser report](../docs/v1.0-p04-browser-report.json). Run `node scripts/cms_review_browser_qa.cjs` with the same production build/runtime setup as P03. It uses guarded synthetic data, real session/CSRF/services and demonstrates draft → source check → approval → source invalidation → independent two-person re-review. Broader domain editors, source mutation UI, rights/terminology decisions and canonical publication retain their later milestone ownership.

## V1.0-P03 — Admin console and Category journey · 2026-10-10

`/admin-console` provides a Persian/RTL shell, capability-aware navigation, server-measured dashboard, a real Category list/detail/draft editor/preview/history and read-only audit. It reuses the frontend's CSS tokens, card/button patterns and installed dependencies. Scientific review is delivered by P04; publication remains a separate milestone. CMS sessions and snapshots never use the public JWT/localStorage client.

The P02 proposal API is preserved. P03 adds its planned bounded collection GET and dashboard GET, with existing capability checks and scoped counts. CMS responses bypass gzip so strong revision ETags survive the actual browser journey. Saves retain `If-Match`, canonical digest, current permission/session checks and atomic revision/audit.

Next proxies `/api/admin/` and maintained `/account/` routes to the configured `NEXT_PUBLIC_API_URL` backend origin, preserving upstream trailing slashes and cookies. For local split-port development, explicitly set backend `CSRF_TRUSTED_ORIGINS` to the exact frontend origin (e.g. `http://127.0.0.1:3000`) and use the same hostname throughout. The production contract remains one HTTPS origin; target proxy/cookie rehearsal is pending. Install existing backend requirements and apply migrations through `0039` on a backed-up target before using the console; this phase did not migrate the original local database.

See the [P03 handoff](../docs/v1.0-p03-handoff.md) for executed checks, routes, state behavior and precise browser limits. The reproducible synthetic journey is `node scripts/cms_browser_qa.cjs`; build with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8023/api`, expose the existing Playwright tooling through `NODE_PATH`, and set `CMS_QA_PYTHON` if the project's backend virtualenv is not used. The harness starts/stops ports 3023/8023, migrates only its guarded temporary SQLite database, and writes a sanitized report/screenshots to `CMS_QA_OUTPUT`.

## V1.0-P02 — Admin audit and revision foundation · 2026-10-10

CMS proposals now use immutable `ContentRevision` snapshots, a versioned `ContentState` anchor and an append-only successor to the existing P01 event table. Saves require `If-Match` and the server's canonical digest; authority, precondition, revision and success audit share one transaction. Denied and failed events commit separately after rollback. Audit and conflict responses contain field names and safe metadata rather than text values or credentials.

The initial resolver supports only Category and Disorder, with explicit text-field allowlists. Creating or editing a draft does not create or change public canonical content. Managed raw-admin entries are read-only; publication, other domain adapters, exports and the P03 console retain their later phase ownership. See the [P02 handoff](../docs/v1.0-p02-handoff.md) for APIs, migration preservation, checks and limits.

## V1.0-P01 — Admin authentication foundation · 2026-10-09

`/api/admin/` now uses explicit Django sessions, CSRF, mandatory package-backed TOTP/recovery and a closed Django Permission vocabulary. Grants have delegation ceilings, bound step-up and a shared transactional last-owner guard. Raw Django auth administration is read-only. Public JWT response contracts remain stable; server-side generations revoke old access and refresh tokens immediately without increasing existing authenticated query budgets.

Only seven P01 capabilities are marked ready. Scientific CMS writes, the P03 console and production readiness remain pending. See the [P01 handoff](../docs/v1.0-p01-handoff.md) for tested APIs, migration/recovery steps and environment gates.

## Implemented v0.9.5 — Assessment UI, Global Search and Knowledge Graph · 2026-10-08

`/assessments` and `/assessments/[slug]` now expose the existing reviewed registry with API-supported search, filters, pagination, exact versions/forms, contextual evidence and scoped rights. Global Search adds canonical Brain/Assessment results while preserving its existing domains. The graph adds public anatomical and instrument nodes plus sourced child-to-parent anatomical hierarchy; instruments remain isolated and no scientific cross-domain relationship is inferred.

Loading, retryable service failure, empty corpus, no matches, invalid addresses and absent optional evidence remain separate. See the [implementation and validation record](../docs/Psychology_Atlas_v0.9.5_Assessment_Search_Graph_2026-10-08.md) for runnable browser checks, measured query/payload costs and corpus limitations. No schema migration or final v0.9 release/tag is introduced.

Legacy relation counts use isolated correlated aggregates to avoid PostgreSQL join-product/JIT overhead while preserving filters and serialized counts. Next.js receives the 16.3.8 security patch with no new dependency.

## Historical v0.9.4 slice — Assessment metadata foundation · 2026-10-07

Read-only `/api/assessments/` and `/api/assessments/<slug>/` expose a curated educational registry of four instrument families and five exact versions. Six distinct language forms, two Persian PHQ-9 study contexts, two contextual reliability findings, eight aliases and ten sources preserve version, language, population and provenance. Six access records retain three unknown permissions, two official questionnaire public-domain statements and one restricted publisher-access scope. Persian display titles do not imply authorized or validated test forms.

Additive migration `0037` separates family, version, language form, study, finding, access, alias, relation and source models. Explicit hash-pinned publication supports atomic dry runs, conflict detection, provenance verification and zero-write repeats; `seed_mvp` does not publish Assessments. No protected questionnaire content, scoring, diagnosis, frontend, global search/graph or Study integration is included. See the [scientific extraction, rights register and commands](../docs/research/assessments/v0.9.4/README.md).

## Historical v0.9.3 slice — Brain Atlas frontend · 2026-10-06

`/brain` browses the public reviewed corpus with server-backed English/Persian/alias search, kind/laterality filters, pagination and published-parent navigation. `/brain/[slug]` presents bilingual names, sourced descriptions, hierarchy claims, aliases, identifiers and scientific provenance. The main atlas navigation includes Brain on desktop and mobile.

The optional `GET /api/brain-anatomy/?roots=true` filter selects public entities without an active primary parent; `roots=false` preserves the normal list. Roots can combine with search/kind/laterality, but not a parent filter. Existing response shapes and publication gates are unchanged. No missing parents, translations, coordinates, functions or network memberships are inferred. Licensed FMA attribution is visible in both routes; no anatomical images or meshes are distributed.

The interface uses existing CSS tokens, native GET forms/disclosures, canonical API helpers and ScientificMeta. Registry discovery informs filter grouping and progressive disclosure without adding Tailwind or a component runtime. Only the vulnerable locked transitive sharp/libvips and source-map-js versions are updated; direct dependencies are unchanged.

Runnable browser regression: pass the JavaScript function in [scripts/brain_browser_checks.js](../scripts/brain_browser_checks.js) to Playwright MCP's `browser_run_code_unsafe` against a local frontend (QA port 3015) and the real published backend (port 8015), with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8015/api` set during the frontend build. The check exercises real search, filters, roots, pagination, detail navigation, sources, keyboard, reduced motion and responsive reflow. For recovery QA, stop the local backend, open `/brain`, confirm the retryable error, restart the backend, then run the same check from that page. The CI **Browser release QA** job runs this and both Atlas harnesses automatically against disposable databases and retains browser evidence. Backend regressions: `python manage.py test atlas.tests_v092_brain_api --noinput`.

Assessment, Global Search/Knowledge Graph integration, Study authority, diagnosis and release/tag creation remain outside this slice.

The 2026-10-07 v0.9.3 hardening materializes PostgreSQL reviewed hierarchy-link checks once per SQL statement, preventing repeated provenance regex work when planner statistics underestimate a newly published corpus. Scientific filters and receipt verification remain unchanged. Brain CI reports its ten slowest tests and database setup/teardown times; the PostgreSQL health probe uses its configured test role and database. The 15-minute job limit is unchanged.

## Historical v0.9.2 slice — Brain infrastructure

Internal v0.9.2 adds Brain API, staging validation, audit, and scientific relation infrastructure. The **2026-10-01 v0.9.2C controlled publication selection** contains 87 reviewed anatomical entities, 70 sourced hierarchy links, seven versioned network definitions, 50 aliases and 94 identifiers. FMA 5.1.0 replaces the rights-blocked Allen annotation provenance with independently checked human structural ontology data under CC BY 4.0. Publication requires the exact reviewed dossier and manifest hashes; `seed_mvp` and the read-only staging promoter never publish Brain data. See the [publication record and commands](../docs/research/brain/v0.9.2c/README.md) and the [historical infrastructure record](../docs/Psychology_Atlas_v0.9.2_Brain_Infrastructure_2026-09-30.md). No final v0.9 release/tag is created by this phase.

## v0.8.4 — Today Study Mode + Study Sessions

```text
one active, owner-scoped StudySession per user             ✅
idempotent start and terminal lifecycle                    ✅
read-only Today API and deterministic Next Action           ✅
Persian/RTL Today Command Center and Focused Study Mode    ✅
additive StudySession migration 0032                       ✅
47/47 focused and 327/327 full backend tests               ✅
31/40 measured Today SQL query budget                      ✅
desktop 1280x800 and mobile 390x844 Chromium QA            ✅
```

`GET /api/study/today/` assembles study-local date, capacity, Plans, today/overdue Blocks, SRS review counts, current Session, Daily Challenge and the existing Recommendation V2 result. `POST /api/study/sessions/` starts a Block-anchored Session using a client UUID; current/detail/complete/abandon routes recover and end it. `/study` is the Today Command Center, and `/study/session/[id]` shows one focused Block action with a separate explicit Block-completion control. All personal routes require authentication and ownership. See [the v0.8.4 release record](../docs/Psychology_Atlas_v0.8.4_Today_Study_Mode_Study_Sessions_2026-09-29.md) for contracts, migration and validation evidence.

The v0.8 Study Mode + Exam Planning + Advanced Recommendations roadmap family is complete across v0.8.1–v0.8.4. The v0.9 implementation now exists; final publication is governed by the release audit above. **v1.0 — Admin CMS, Scientific Review Workflow, Research / Source Management, Full Cross-Domain Integration and final production hardening** has local P01–P22 implementations, with P14–P21 still partial and P22 blocked on human/environment acceptance; v1.0.0 is **not** released. See the [P22 release handoff](../docs/v1.0-p22-release-handoff.md) for evidence, rollback and the owner checklist.

## v0.8.3 — Advanced Recommendations V2

```text
12 deterministic, explainable recommendation types           ✅
owner-scoped feedback; helpful / not helpful / 7-day dismiss ✅
stable fingerprint, deduplication and bounded response       ✅
additive RecommendationFeedback migration 0031              ✅
37/37 focused V2 backend tests                               ✅
280/280 full backend tests                                   ✅
real desktop 1280x800 and mobile 390x844 browser QA          ✅
```

The V2 endpoint is `GET /api/study/recommendations/?limit=8` (1–20); feedback is `POST /api/study/recommendations/<key>/feedback/`. The existing Study Center overview endpoint and legacy recommendation behavior remain available to existing consumers. See [the v0.8.3 release record](../docs/Psychology_Atlas_v0.8.3_Advanced_Recommendations_V2_2026-09-27.md) for signals, exclusions, API semantics and verification evidence.

## v0.8.2 — Study Blocks + Deterministic Scheduler

```text
StudyBlock explicit target and lifecycle integrity         ✅
deterministic bounded scheduling and no-op regeneration   ✅
concurrent generation convergence and stale-input tracking ✅
history-safe superseding; locked/manual/past work preserved ✅
capacity shortfall, backlog, unavailable scopes reported    ✅
owner-scoped reschedule / lock / unlock / skip / complete   ✅
canonical evidence required for quiz/case/distortion blocks ✅
read-only audit_study_plans command                         ✅
0028→0029 historical preservation + additive 0030 guards    ✅
focused backend tests: 26/26 PASS                          ✅
full backend suite: 243/243 PASS                            ✅
Next.js 16.3.5 production build: 26/26 PASS                 ✅
npm audit: 0 vulnerabilities                                ✅
Chromium workflow + mobile/desktop overflow: PASS           ✅
```

StudyBlock فقط یک planned intention برای برنامه مطالعه است. Flashcardهای runtime را SRS انتخاب می‌کند؛ Quiz و Case فقط با attempt واقعی و متعلق به همان کاربر کامل می‌شوند. Reading confirmation فقط adherence را ثبت می‌کند. این release StudySession یا Recommendation V2 اضافه نمی‌کند.

سند کامل release: `docs/Psychology_Atlas_v0.8.2_Study_Blocks_Deterministic_Scheduler_2026-09-26.md`.

## v0.8.1 — Study Planning Foundation

```text
UserStudySettings + valid IANA study timezone             ✅
StudyPlan general/exam intent model                       ✅
7-day deterministic StudyPlanAvailability                ✅
explicit-FK StudyPlanScope across 8 content domains       ✅
exactly-one-target + duplicate-target DB integrity        ✅
authenticated owner-scoped planning APIs                  ✅
scope catalog with active-content boundary                ✅
Draft / Active / Paused / Archived lifecycle              ✅
Persian/RTL /study/plans management UI                    ✅
existing /api/study/overview/ compatibility               ✅
Daily Challenge timezone behavior unchanged               ✅
migration 0028 + 0027→0028 preservation regression        ✅
fresh-install migration through 0028                      ✅
focused v0.8.1 tests: 28/28 PASS                          ✅
full backend suite: 217/217 PASS                          ✅
Next.js 16.3.5 production build: 26/26 PASS               ✅
npm audit: 0 vulnerabilities                              ✅
desktop 1280 + mobile 390 Chromium overflow audit         ✅
```

`v0.8.1` فقط **intent/configuration layer** را می‌سازد. `StudyPlan` هیچ mastery، SRS due date، Quiz score یا Case result را کپی نمی‌کند. Scope فقط می‌گوید چه محتوایی داخل برنامه مطالعه قرار دارد و `priority` صرفاً ورودی برنامه‌ریز آینده است، نه ارزیابی علمی یا آمادگی امتحان.

Migration `0028_v081_study_plan_foundation.py` چهار مدل `UserStudySettings`, `StudyPlan`, `StudyPlanAvailability`, `StudyPlanScope` را به‌صورت additive اضافه می‌کند. کاربران موجود به‌طور خودکار Plan یا Settings دریافت نمی‌کنند؛ Settings در اولین استفاده به‌صورت lazy ساخته می‌شود. regression تاریخی از 0027 به 0028 ثابت می‌کند UserProgress قبلی حفظ می‌شود.

رابط کاربری جدید در `/study/plans`, `/study/plans/new` و `/study/plans/[id]` قرار دارد. Plan فعال برای تغییر Scope یا Availability باید ابتدا Pause شود. این مرز عمداً scheduler را از configuration جدا می‌کند تا v0.8.2 بتواند generation را روی state پایدار و auditپذیر بسازد.

سند کامل release:

```text
docs/Psychology_Atlas_v0.8.1_Study_Planning_Foundation_2026-09-19.md
```

## v0.7.5 — Clinical Case Integrity Patch

```text
CaseRevision as current public metadata authority         ✅
legacy linear submit revision-safe side effects          ✅
Case availability / entry-step ownership guards          ✅
Disorder -> Case reverse integration revision safety     ✅
Dashboard Case history revision metadata                 ✅
Atlas overview Case availability count                   ✅
analytics snapshot/FK/path-chain integrity               ✅
recent attempts ordered by latest activity               ✅
one in-progress attempt per user/Case DB constraint      ✅
SQLite concurrent start retry                            ✅
SQLite concurrent decision idempotency                   ✅
CaseRunner auth-expiry recovery                          ✅
pinned historical revision resume notice                 ✅
migration 0027 duplicate preflight / no silent repair    ✅
v0.6.2 -> v0.7.5 historical migration audit              ✅
fresh install + repeated seed audit                      ✅
Case-focused regression: 132/132 PASS                    ✅
full backend suite: 189/189 PASS                         ✅
```

این patch نتیجه audit کامل خط v0.7 است و feature جدیدی به roadmap اضافه نمی‌کند. `ClinicalCase` همچنان identity و slug پایدار کیس را نگه می‌دارد، اما title/summary/objective/difficulty/primary disorder قابل‌نمایش و side effectهای آموزشی از revision مربوط به همان read/attempt گرفته می‌شوند. بنابراین انتشار revision جدید، history یا progress یک attempt قدیمی را به metadata جدید متصل نمی‌کند.

برای concurrency، migration `0027_v075_case_attempt_concurrency_guard.py` یک unique constraint شرطی روی `(user, case)` برای `status=in_progress` اضافه می‌کند. قبل از ساخت constraint، دیتابیس قدیمی برای duplicate بررسی می‌شود؛ اگر corruption موجود باشد migration با پیام صریح متوقف می‌شود و هیچ attemptی را حذف، merge یا repair نمی‌کند. روی SQLite نیز transactionها با `IMMEDIATE` write intent، busy timeout و retry محدود اجرا می‌شوند تا raceهای start و decision بدون lock leakage مدیریت شوند؛ decision یکسان همزمان به همان event immutable برمی‌گردد، بدون double-score یا duplicate answer.

`audit_case_graphs` علاوه بر graph/revision ownership، پیوستگی eventها، entry point، state version، node kind، snapshot/FK consistency، completion semantics و `completed_at` را کنترل می‌کند. Personal Case Analytics فقط pathهایی را reconstruct می‌کند که snapshot و FKهای immutable با هم سازگار باشند.

Migration audit با historical model state واقعی Django از schema `0021` (v0.6.2) تا `0027` انجام شده و completed/in-progress attemptها و answerهای legacy حفظ شدند. fresh install نیز migrations کامل + دو اجرای seed را بدون drift پشت سر گذاشت.

v0.7.5 آخرین release برنامه‌ریزی‌شده برای خط v0.7 است. بعد از این patch، roadmap عادی مستقیماً به **v0.8 — Study Mode + Exam Planning + Advanced Recommendations** می‌رود؛ patch دیگری فقط در صورت کشف bug واقعی ساخته می‌شود.

سند کامل release:

```text
docs/Psychology_Atlas_v0.7.5_Clinical_Case_Integrity_Patch_2026-09-18.md
```

## v0.7.4 — Personal Case Analytics

```text
personal-only analytics API                         ✅
revision-aware dimension + branch aggregation       ✅
completed-path history with integrity validation    ✅
legacy/partial-history visibility                   ✅
Persian/RTL overview + per-Case detail              ✅
auth return-path + refresh-failure hardening        ✅
accessible semantic percentage meters               ✅
320px reduced-motion browser QA                     ✅
bounded analytics query budgets                     ✅
no schema migration                                 ✅
focused v0.7.4.3 tests: 11/11 PASS                  ✅
full backend suite: 179/179 PASS                    ✅
Next.js 16.3.5 production build: 24/24 PASS         ✅
npm audit: 0 vulnerabilities                        ✅
```

v0.7.4 تحلیل کیس را فقط از history واقعی همان کاربر می‌سازد. داده‌های revisionهای متفاوت بی‌صدا merge نمی‌شوند و completed path فقط وقتی معتبر است که event stream از state version صفر تا completion نهایی، پیوسته و سازگار باشد. history ناقص حذف یا repair نمی‌شود؛ به‌صورت صریح در compatibility counters باقی می‌ماند.

Frontend مسیرهای `/case-analytics` و `/case-analytics/[slug]` را به‌صورت فارسی/RTL ارائه می‌کند و percentage یا path جدیدی در client محاسبه نمی‌کند. login return-path برای analytics نیز با allowlist داخلی محدود شده است و expiry نامعتبر token به‌صورت 401 قابل‌پیش‌بینی مدیریت می‌شود.

Release freeze همچنین روی history حجیم query budget را ثابت نگه می‌دارد: overview حداکثر 3 query و detail حداکثر 4 query. recent attempts و completed path groups نیز هرکدام سقف 20 دارند.

سند کامل release:

```text
docs/Psychology_Atlas_v0.7.4_Personal_Case_Analytics_Release_2026-09-17.md
```

مرحله بعدی roadmap: **v0.8 Study Mode + Exam Planning + Advanced Recommendations**.

## v0.7.4.2 Development Slice — Persian/RTL Personal Case Analytics UI

> این development slice در زمان پیاده‌سازی روی baseline **v0.7.3** ساخته شد و اکنون به‌عنوان بخشی از release نهایی **v0.7.4** ادغام شده است.

```text
/case-analytics personal overview                 ✅
/case-analytics/[slug] per-Case detail            ✅
auth + safe login return                          ✅
backend-owned percentages only                    ✅
revision-aware dimension UI                       ✅
reached choice-distribution UI                    ✅
completed-path history UI                         ✅
recent attempt history                            ✅
legacy compatibility visibility                   ✅
Personal nav + Dashboard + Cases integration      ✅
completed Case -> analytics deep link             ✅
responsive Persian/RTL desktop + mobile           ✅
```

صفحه overview تعداد تلاش‌ها، نرخ تکمیل، میانگین تلاش‌های تکمیل‌شده، تعداد کیس‌های شروع‌شده و تصمیم‌های ثبت‌شده را نشان می‌دهد و برای هر کیس یک summary شخصی برمی‌گرداند. صفحه detail نیز dimensionهای آموزشی، انتخاب‌های واقعاً طی‌شده در branchها، pathهای تکمیل‌شده و recent attempts را بدون محاسبه موازی در frontend نمایش می‌دهد.

تمام درصدها و groupingها از API v0.7.4.1 می‌آیند. frontend فقط آن‌ها را نمایش می‌دهد و از mutable Case graph برای بازسازی history یا score استفاده نمی‌کند. history قدیمی با rubric/path ناکامل نیز صریح باقی می‌ماند و چیزی به‌صورت ساختگی backfill نمی‌شود.

Browser QA با user و attempt موقت روی desktop 1280px و mobile 390px انجام شد؛ overview/detail بدون horizontal overflow یا clipping بودند و userهای QA پس از تست حذف شدند.

سند development slice:

```text
docs/Psychology_Atlas_v0.7.4.2_Personal_Case_Analytics_UI_2026-09-16.md
```

مرحله بعدی این development slice، **v0.7.4.3 Analytics Hardening + Release Freeze** بود که در release نهایی v0.7.4 بسته شد.

## v0.7.4.1 Development Slice — Personal Case Analytics Foundation

> این development slice در زمان پیاده‌سازی foundation روی baseline **v0.7.3** ساخته شد و اکنون داخل release نهایی **v0.7.4** قرار دارد.

```text
personal analytics overview API                  ✅
personal per-Case analytics API                  ✅
attempt/completion summaries                     ✅
revision-aware dimension aggregation             ✅
reached branch-choice distribution               ✅
completed-path grouping                          ✅
legacy rubric_version=0 compatibility            ✅
inactive owned history preservation              ✅
malformed snapshot defensive normalization       ✅
bounded query-count contract                     ✅
no schema migration                              ✅
focused v0.7.4.1 tests: 10/10 PASS               ✅
full backend suite: 168/168 PASS                 ✅
```

APIهای این slice فقط برای کاربر authenticated هستند:

```text
GET /api/case-analytics/overview/
GET /api/case-analytics/cases/<slug>/
```

Analytics مستقیماً از `CaseAttempt` و `CaseAttemptEvent`های immutable ساخته می‌شود و state موازی یا score جدید ایجاد نمی‌کند. Overview تعداد attemptها، completion، Caseهای شروع‌شده و تصمیم‌های ثبت‌شده را خلاصه می‌کند. Detail هر Case نیز recent attempts، dimensionهای واقعاً طی‌شده، distribution انتخاب branchها و pathهای تکمیل‌شده را برمی‌گرداند.

گروه‌بندی‌ها revision-aware هستند؛ داده‌های revisionهای تاریخی با معنای متفاوت بی‌صدا ادغام نمی‌شوند. Case غیرفعال نیز اگر history متعلق به کاربر داشته باشد از analytics شخصی حذف نمی‌شود. برای rubricهای قدیمی v0، dimension ساختگی تولید نمی‌شود.

این خروجی فقط **آمار آموزشی شخصی** است و معیار صلاحیت بالینی، تشخیص، درمان، therapist fitness یا ranking هنجاری نیست. UI فارسی/RTL این contract در **v0.7.4.2** ساخته می‌شود.

سند development slice:

```text
docs/Psychology_Atlas_v0.7.4.1_Personal_Case_Analytics_Foundation_2026-09-16.md
```

## v0.7.3 Multi-dimensional Educational Scoring + Feedback

```text
CaseRevision.rubric_version                     ✅
revision-owned CaseScoringDimension              ✅
CaseQuestion -> primary scoring dimension        ✅
CaseAttemptEvent dimension snapshot + FK         ✅
CaseAttemptAnswer dimension preservation          ✅
path-scoped dimension aggregation                ✅
legacy rubric_version=0 compatibility            ✅
revision-safe seed upgrade + idempotency         ✅
Persian/RTL dimension result cards               ✅
migration 0026 applied                            ✅
focused v0.7.3 tests: 10/10 PASS                    ✅
full backend suite: 158/158 PASS                  ✅
```

قواعد اصلی v0.7.3:

- rubric به `CaseRevision` تعلق دارد؛ تغییر محتوای scoring برای seedهای رسمی revision جدید منتشر می‌کند و revision تاریخی را mutate نمی‌کند.
- هر سؤال تصمیم حداکثر یک بُعد آموزشی اصلی دارد. score همان `score_value` موجود است و عدد علمی یا psychometric جدیدی جعل نشده است.
- breakdown از eventهای immutable همان attempt ساخته می‌شود و فقط decisionهایی را جمع می‌کند که کاربر واقعاً در مسیر خود طی کرده است؛ branchهای بازدیدنشده در denominator وارد نمی‌شوند.
- `CaseAttemptEvent` علاوه بر FK بُعد، key/label/description/order را داخل snapshot نگه می‌دارد تا history قدیمی در برابر تغییرات بعدی قابل بازسازی بماند.
- attemptهای v0.7.2 و قدیمی‌تر با `rubric_version=0` همچنان معتبرند؛ API در آن‌ها breakdown خالی و توضیح compatibility برمی‌گرداند، بدون backfill ساختگی. revisionهای rubric v0 اجازه mapping فعال scoring dimension ندارند و aggregation نیز به‌صورت defensive چنین داده‌ای را نادیده می‌گیرد.
- UI فقط بعد از ثبت تصمیم، بُعد مربوط به آن event را در history نشان می‌دهد؛ current decision از rubric برای cue دادن به پاسخ استفاده نمی‌کند.
- detail عمومی Caseهای branching دیگر step/question/choiceهای branchهای آینده را برنمی‌گرداند؛ محتوای مسیر فقط از stateful attempt API و current step واقعی می‌آید.
- endpoint مربوط به current attempt در وضعیت corruption با بیش از یک attempt درحال‌اجرا خطا می‌دهد و یکی را به‌صورت تصادفی انتخاب نمی‌کند.
- نتیجه نهایی score/max_score کلی قبلی را حفظ می‌کند و در کنار آن کارت‌های dimension، درصد مسیر، تعداد تصمیم و feedback مرور را نشان می‌دهد.
- این breakdown یک **rubric آموزشی محصول** است، نه ابزار سنجش psychometric، تشخیص، درمان یا معیار صلاحیت بالینی.

موجودی runtime فعلی پس از seed v0.7.3:

```text
6 current Clinical Cases
12 total CaseRevisions (6 historical v1 + 6 current v2)
17 CaseScoringDimensions
36 total CaseSteps / 108 total CaseTransitions
18 current rubric-mapped decision questions
0 runtime test attempts/events/answers after cleanup
```

Runtime HTTP smoke روی `case-high-energy-04` سه تصمیم واقعی را از سرور عبور داد و breakdown نهایی را به‌صورت `information_gathering = 6/6` و `differential_reasoning = 3/3` برگرداند؛ user و attempt موقت در پایان حذف شدند.

سند release:

```text
docs/Psychology_Atlas_v0.7.3_Multidimensional_Educational_Scoring_2026-09-16.md
```

مرحله بعدی roadmap: **v0.7.4 Advanced Case Analytics**.

## v0.7.2 Server Attempt State + Stateful Branching Runner

```text
CaseAttempt.current_step             ✅
CaseAttempt.state_version            ✅
CaseAttemptEvent immutable history   ✅
start / resume                       ✅
server-resolved transitions          ✅
exact retry idempotency              ✅
stale / skip / foreign choice guard  ✅
completed-attempt immutability       ✅
revision-pinned resume               ✅
stateful Persian/RTL CaseRunner       ✅
read-only reached-path history        ✅
refresh resume                        ✅
login return-to-case                  ✅
migration 0025 applied                ✅
focused v0.7.2 tests: 11/11 PASS       ✅
```

APIهای stateful احراز هویت‌شده:

```text
POST /api/cases/<slug>/attempts/
GET  /api/cases/<slug>/attempts/current/
GET  /api/case-attempts/<id>/
POST /api/case-attempts/<id>/decisions/
```

قواعد اصلی v0.7.2:

- frontend هیچ `next_step_id` یا score authoritative ارسال نمی‌کند؛ backend فقط از `CaseTransition` معتبر next state را resolve می‌کند.
- هر mutation باید `step_id` جاری و `state_version` فعلی را داشته باشد؛ skip و stale/conflicting replay رد می‌شوند.
- retry دقیق همان decision idempotent است و score، progress، StudyActivity یا history دوباره ثبت نمی‌شود.
- هر attempt به همان `CaseRevision` شروع‌شده قفل می‌ماند، حتی اگر revision جدیدی منتشر شود.
- history تصمیم‌ها read-only است و Runner فقط eventهای واقعاً طی‌شده را نشان می‌دهد؛ branch آینده در UI مسیر نمایش داده نمی‌شود.
- decision node انتخاب می‌گیرد، information node transition خودکار دارد و terminal node پایان صریح مسیر را ثبت می‌کند.
- بعد از refresh یا بازگشت به صفحه، همان attempt در حال اجرا resume می‌شود.
- نتیجه نهایی فقط عملکرد در همان سناریوی آموزشی را خلاصه می‌کند و ادعای صلاحیت بالینی ندارد.
- endpoint خطی قدیمی `/cases/<slug>/submit/` برای backward compatibility باقی مانده، اما CaseRunner v0.7.2 دیگر از آن استفاده نمی‌کند.
- login از داخل Case یک `next` داخلی امن حمل می‌کند و پس از ورود کاربر را به همان Case برمی‌گرداند.

E2E واقعی production با یک branching fixture موقت انجام شد: register، start، انتخاب branch، refresh/resume، history، terminal completion، retry/new attempt و login return-to-case همگی از مرورگر Chromium و API واقعی عبور کردند؛ سپس user/attempt/case fixture موقت کامل پاک شد.

اسناد این release:

```text
docs/Psychology_Atlas_v0.7.2_Part1_Server_Attempt_Engine_2026-09-12.md
docs/Psychology_Atlas_v0.7.2_Server_Branching_Release_2026-09-16.md
```

مرحله بعدی roadmap: **v0.7.3 Multi-dimensional Educational Scoring + Feedback**.

## v0.7.1 Branching Case Architecture + Revision Safety

این slice هنوز runner تعاملی stateful یا analytics نهایی v0.7 را فعال نمی‌کند؛ هدف آن ساخت foundation درست برای v0.7.2+ است.

```text
CaseRevision                         ✅
CaseStep stable_key + node_kind      ✅
Explicit CaseTransition graph        ✅
CaseAttempt -> immutable revision    ✅
Legacy linear submit compatibility   ✅
Seed revision immutability           ✅
DAG/cycle/reachability audit         ✅
Current seed: 6 cases / 6 revisions / 18 nodes / 54 transitions
Backend tests: 136/136 PASS
Case API query budget: list <= 3 / detail <= 4
SQLite integrity_check: ok / foreign_key_check: 0
Frontend 0.7.1: typecheck PASS / build 23/23 / npm audit 0
Production case smoke: /cases + representative detail HTTP 200
```

قواعد اصلی v0.7.1:

- هر Case فعال یک `current_revision` دارد و هر Attempt به revision مشخص bind می‌شود.
- تغییر ساختار seed، revision قبلی را mutate نمی‌کند؛ revision جدید ساخته و قبلی `retired` می‌شود.
- nodeهای Case دارای `stable_key` و `node_kind` از نوع `decision`, `information`, `terminal` هستند.
- branchها از `CaseTransition` صریح می‌آیند؛ transition حدسی یا AI-inferred وجود ندارد.
- در v0.7.1 graph کیس DAG است و cycle در `python manage.py audit_case_graphs` failure محسوب می‌شود.
- validator همچنین entry point، unreachable node، transition خراب، choice متعلق به node دیگر، inactive transition content و نبود completion path را بررسی می‌کند.
- Case فعال بدون `published current_revision` و entry point معتبر از public API پنهان می‌ماند.
- `CaseAttemptAnswer` اجازه اتصال choice به question دیگر یا question به revision متفاوت Attempt را نمی‌دهد؛ audit موجودی تاریخی را هم بررسی می‌کند.
- API فعلی Case فقط `current_revision` را serialize می‌کند و `revision_number`, `structure_mode`, `stable_key`, `node_kind` را در contract قرار می‌دهد.
- endpoint قدیمی submit فقط برای Caseهای `linear` نگه داشته شده تا v0.7.2 runner stateful جایگزین آن شود.
- `seed_mvp` روی اجرای تکراری revision اضافه نمی‌سازد؛ فقط وقتی content hash تغییر کند revision جدید ایجاد می‌شود.

مرحله بعدی: **v0.7.2 Server-authoritative Attempt State + Start/Resume/Decision APIs**.

## v0.6.6 Final Hardening + Performance + Release Freeze

این slice feature domain جدیدی اضافه نمی‌کند؛ هدفش بستن امن v0.6 است.

```text
128/128 backend tests PASS
frontend 0.6.6 typecheck PASS
Next.js 16.3.3 production build PASS · 23/23 generation units
npm audit: 0 vulnerabilities
production HTTP crawl: 635/635 PASS
Chromium interaction audit: PASS
SQLite integrity_check: ok · foreign_key_check: 0
research archive verifier: exact hashes PASS
makemigrations --check --dry-run: No changes detected
```

Scientific release audit جدید با `python manage.py audit_v06_release` روی تمام entity/relationهای v0.6 اجرا می‌شود. نتیجه runtime فعلی:

```text
0 active provenance gaps
59 weak-only v0.6 entities
52 weak-only v0.6 relations
0 weak-only rows incorrectly marked reviewed
0 Timeline precision issues
```

`source_checked` همچنان فقط «دارای منبع؛ بازبینی نهایی نشده» است. اگر relation فقط به `citation_from_model_knowledge` تکیه داشته باشد، UI اکنون در relation card و Knowledge Map صریحاً «ارجاع آرشیوی؛ نیازمند بازبینی مستقل» نمایش می‌دهد؛ هیچ source ضعیفی به verified ارتقا داده نشده است.

Global Search بدون تغییر semantics exact-first سبک‌تر شد:

```text
Aaron T. Beck          14 -> 9 queries
Beck Cognitive Model   14 -> 9 queries
1897                    13 -> 8 queries
CBT multi-domain        28 -> 23 queries
```

Graph freeze همچنان `660 nodes / 1299 edges / 54 kinds / 45 cold queries` است و cache hit به 0 DB query می‌رسد.

سند عمیق v0.6.6:

```text
docs/Psychology_Atlas_v0.6.6_Final_Hardening_Freeze_2026-09-12.md
```

مرحله feature بعدی پروژه: **v0.7 Advanced Branching Clinical Cases + Analytics**.

## v0.6.5 Knowledge Graph + Global Search Integration

Global Search اکنون علاوه بر Disorder/Concept/Symptom/Therapy/Technique، سه خانواده نتیجه جدید دارد:

```text
psychologists
theories
timeline_events
```

جست‌وجوی Psychologist و Theory alias-aware و exact-first است؛ Timeline نیز title/slug/date exact-first دارد و در صورت نبود match دقیق به جست‌وجوی محتوایی fallback می‌کند. inactive runtime rowها وارد نتیجه نمی‌شوند.

Knowledge Graph اکنون هشت node type دارد:

```text
Concept       148
Disorder      241
Symptom        34
Therapy        20
Technique      35
Psychologist   76
Theory         45
Timeline       61
```

Graph runtime فعلی:

```text
660 nodes
1299 edges
54 edge kinds
45 build queries
365 explicit v0.6 edges
0 provenance gaps on v0.6 graph edges
```

تمام 13 خانواده relation جدید با semantic code واقعی خود وارد Graph می‌شوند؛ نمونه‌ها:

```text
psychologist_theory_developed_or_majorly_associated_with
theory_concept_includes_construct
theory_theory_extends
timeline_theory_marks_theory_milestone
timeline_technique_marks_technique_evidence_milestone
```

Path Finder بدون الگوریتم حدسی از همین edgeها عبور می‌کند. روی دیتابیس واقعی مسیر زیر 2 hop است:

```text
Aaron T. Beck
  -> Automatic Thoughts
  -> Cognitive Restructuring
```

Graph cache برای Psychologist/Theory/Timeline، همه relationهای v0.6 و relation-sourceهایشان invalidate می‌شود. Concept neighborhood نیز اکنون می‌تواند Theory و Timeline را از relationهای صریح نشان دهد.

Final freeze validation در 2026-09-12:

```text
126/126 backend tests PASS on backend/.venv
frontend typecheck PASS
Next.js 16.3.3 production build PASS · 23/23 static-generation units
npm audit: 0 vulnerabilities
production HTTP crawl: 635/635 PASS
Chromium headless Map runtime smoke: PASS
SQLite integrity_check: ok · foreign_key_check: 0
research archive verifier: 2 datasets / 1918 records / exact hashes PASS
makemigrations --check --dry-run: No changes detected
```

سند عمیق v0.6.5:

```text
docs/Psychology_Atlas_v0.6.5_Graph_Search_Integration_2026-09-05.md
```

## v0.6.4 Frontend Psychologists + Theories + Timeline

Routeهای عمومی جدید:

```text
/psychologists
/psychologists/[slug]
/theories
/theories/[slug]
/timeline
/timeline/[slug]
```

Psychologists Atlas جست‌وجوی فارسی/انگلیسی/alias، فیلتر review state و قرن تولد، مرتب‌سازی بر اساس اتصال‌های صریح و پروفایل detail با Theory/Concept/Therapy/Timeline/Source را ارائه می‌کند. اگر summary یا biography مستقیمی در runtime موجود نباشد، UI آن را با متن تولیدشده پر نمی‌کند.

Theory Atlas domain و `modern_status` واقعی corpus را برای discovery نمایش می‌دهد، اما status را امتیاز «درستی» یا «برتری» نظریه تفسیر نمی‌کند. پروفایل Theory شامل proposition، context، applications، criticisms، limitations، افراد، مفاهیم، Therapy/Technique، Theory↔Theory، Timeline و provenance است.

Psychology Timeline یک stream زمانی واقعی است، نه card grid ساده. رویدادها بر اساس دهه گروه‌بندی می‌شوند و relation scopeهای server-side زیر را پشتیبانی می‌کنند:

```text
/timeline?psychologist=<slug>
/timeline?theory=<slug>
/timeline?therapy=<slug>
/timeline?technique=<slug>
/timeline?concept=<slug>
```

Date precision عین API حفظ می‌شود: سال تنها هیچ‌وقت به `YYYY-01-01` تبدیل نمی‌شود. Detail هر رویداد نیز مدل تاریخ، entityهای متصل، role رابطه و sourceهای همان relation را نشان می‌دهد.

وضعیت فعلی catalog:

```text
Psychologist     76
Theory           45
TimelineEvent    61
Timeline span    1879–2026
```

مرزهای علمی UI:

```text
unreviewed      = بازبینی‌نشده
source_checked  = دارای منبع؛ بازبینی نهایی نشده
reviewed        = بازبینی علمی ثبت‌شده
```

`citation_from_model_knowledge` نیز به‌صورت «ارجاع آرشیوی؛ نیازمند بازبینی مستقل» از sourceهای verified تفکیک می‌شود.

Validation این slice شامل TypeScript/production build، SSR route smoke، relation-scoped Timeline smoke، backend regression، archive verification و Graph freeze است. Visual Playwright audit مستقیماً اجرا نشد چون optional Playwright support در محیط MCP نصب نیست؛ پروژه برای دور زدن این محدودیت دستکاری نشد.

Knowledge Graph در v0.6.4 هنوز عمداً همان baseline قبلی است و domainهای جدید را وانمود به graph-visible بودن نمی‌کند.

سند عمیق v0.6.4:

```text
docs/Psychology_Atlas_v0.6.4_Frontend_Atlas_Timeline_2026-09-05.md
```

Deep audit پس از release:

```text
docs/Psychology_Atlas_v0.6.4_Deep_Audit_2026-09-05.md
```

## v0.6.3 Psychologist + Theory + Timeline APIs

Endpointهای عمومی جدید:

```text
GET /api/psychologists/
GET /api/psychologists/<slug>/
GET /api/theories/
GET /api/theories/<slug>/
GET /api/timeline/
GET /api/timeline/<slug>/
```

List APIها از pagination فعلی پروژه استفاده می‌کنند و search/filterهای دامنه‌ای دارند. نمونه فیلترها:

```text
psychologists: q, review_status, nationality, theory, concept, therapy, birth_from, birth_to
theories:      q, review_status, domain, modern_status, psychologist, concept, therapy, technique
timeline:      q, event_type, date_precision, review_status, category,
               psychologist, theory, therapy, technique, concept, year_from, year_to
```

Detail APIها relationهای علمی را همراه sourceهای همان relation برمی‌گردانند؛ provenance شامل title/organization/citation/URL و در صورت موجود بودن `authors`, `doi`, `pmid`, `verification_status` است. API هیچ citation یا تاریخ جدیدی جعل نمی‌کند.

Timeline granularity نیز عین DB حفظ می‌شود؛ رویداد year-only مثل `1980` همچنان `exact_date=null` دارد و به `1980-01-01` تبدیل نمی‌شود.

Query budget واقعی روی دیتابیس فعلی:

```text
Psychologist list (76 rows)   3 queries
Theory list (45 rows)         3 queries
Timeline list (61 rows)       2 queries
Psychologist detail          13 queries
Theory detail                13 queries
Timeline detail               9 queries
```

Validation این slice:

```text
6/6 targeted v0.6.3 API tests PASS
120/120 full backend tests PASS
Knowledge Graph unchanged: 478 nodes / 934 edges / 18 queries
No migration required
```

سند عمیق v0.6.3:

```text
docs/Psychology_Atlas_v0.6.3_Knowledge_APIs_2026-09-05.md
```

## v0.6.2 Conservative Research Promotion

وضعیت runtime بعد از promotion واقعی:

```text
Psychologist       76
Theory              45
TimelineEvent       61
PsychologistAlias    7
TheoryAlias           2
```

Stagingهایی که عمداً promote نشدند:

```text
Psychologist        37 identity group بدون source قابل‌حل
Theory               2 identity بدون source قابل‌حل
TimelineEvent         2 event بدون source قابل‌حل
```

Promotion روی نام خام یا `external_id` کورکورانه انجام نمی‌شود. duplicateهای بین دو corpus با identity resolution محافظه‌کارانه merge شدند؛ fuzzy person matching عمومی وجود ندارد. نمونه‌های واقعی merge‌شده شامل `Ivan Pavlov` / `Ivan P. Pavlov` و `Beck Cognitive Model` / `Beck's cognitive model` هستند و spellingهای جایگزین به alias منتقل می‌شوند.

Relationهای source-backed v0.6 که اکنون canonical شده‌اند شامل:

```text
PsychologistTheory       48
PsychologistConcept      74
PsychologistTherapy      19
TheoryConcept            75
TheoryTherapy             3
TheoryTheory              3
TimelinePsychologist     55
TimelineTheory           27
TimelineTherapy          25
TimelineTechnique         1
TimelineConcept          35
```

تمام entityها و relationهای promoted بالا provenance صریح `SourceReference` دارند. پس از تکمیل semanticsهای Timeline، تعداد relationهای آینده‌ای که endpointهایشان resolve و sourceشان معتبر است ولی هنوز بدون مدل canonical مانده‌اند:

```text
0
```

Timeline semantics واقعی staging بدون collapse شدن به `related` عمومی حفظ می‌شوند، از جمله:

```text
involves_person
marks_theory_milestone
marks_therapy_milestone
marks_technique_evidence_milestone
```

`TimelineTechnique` در همین slice اضافه شد چون corpus واقعی یک milestone شواهد برای Technique دارد. در مقابل `TheoryTechnique` فعلاً صفر است، چون relation staging موجود به Techniqueای اشاره می‌کند که خودش هنوز source-backed/runtime-mapped نیست؛ بنابراین force-promotion انجام نشده است.

فرمان مستقل promotion:

```text
python manage.py promote_research_staging
python manage.py promote_research_staging --dry-run
```

`import_research_datasets` نیز در حالت promotion، بعد از ingestion و promotionهای قبلی همین pipeline را اجرا می‌کند. `--no-promote` همچنان staging-only باقی می‌ماند.

Migrationهای v0.6.2:

```text
0019_v062_research_promotion_semantics.py
0020_v062_timeline_relation_semantics.py
0021_v062_timeline_therapy_technique_semantics.py
```

سند عمیق v0.6.2:

```text
docs/Psychology_Atlas_v0.6.2_Research_Promotion_2026-09-05.md
```

## v0.6.1 Architecture Foundation

مدل‌های canonical جدید:

```text
Psychologist
PsychologistAlias
Theory
TheoryAlias
TimelineEvent
```

Provenance مستقیم entityها از همان registry مشترک `SourceReference` استفاده می‌کند:

```text
PsychologistSource
TheorySource
TimelineEventSource
```

Relationهای صریح foundation:

```text
PsychologistTheory
PsychologistConcept
PsychologistTherapy
PsychologistPsychologist

TheoryConcept
TheoryTherapy
TheoryTechnique
TheoryTheory

TimelinePsychologist
TimelineTheory
TimelineTherapy
TimelineConcept
```

برای تمام relationهای بالا مدل `...Source` اختصاصی وجود دارد. `TheoryTechnique` عمداً اضافه شد چون در staging واقعی relation از نوع `theory -> technique / grounds` وجود دارد. Attributionهای شخصی دیگر به یک `creator` مبهم collapse نمی‌شوند و vocabularyهایی مثل `proposed`, `co_proposed`, `developed`, `co_developed`, `expanded`, `researched`, `contributed_to` و `associated_with` صریح‌اند.

`TimelineEvent` precision تاریخی را صریح نگه می‌دارد:

```text
exact_date
year
year_range
approximate_year
unknown
```

در نتیجه اگر source فقط سالی مثل `1879` داشته باشد، schema اجازه نمی‌دهد آن سال به تاریخ ساختگی `1879-01-01` تبدیل شود.

Migration این slice:

```text
0018_v061_psychologists_theories_timeline_foundation.py
```

در خود v0.6.1 Research promotion عمداً غیرفعال بود تا schema قبل از ورود داده تثبیت شود. این مرز تاریخی اکنون در v0.6.2 با pipeline محافظه‌کارانه و source-backed بالا تکمیل شده است.

سند عمیق طراحی:

```text
docs/Psychology_Atlas_v0.6.1_Architecture_Foundation_2026-09-05.md
```

## Therapy Atlas

هسته seeded Therapy Atlas همچنان عمداً کوچک و قابل‌ردیابی است؛ علاوه بر آن، v0.5.5 می‌تواند research corpusهای source-backed را با ownership مستقل import کند. محتوای imported هیچ ادعای effectiveness percentage، رتبه‌بندی «بهترین درمان» یا recommendation شخصی ایجاد نمی‌کند. مدل‌های اصلی runtime:

```text
TherapyFamily
TherapyClassification
Therapy
TherapyAlias
TherapyBookmark
TherapyNote
Technique
TechniqueAlias
TherapyClassificationLink
TherapyTechnique
TherapyDisorder
TherapyConcept
TechniqueConcept
+ explicit SourceReference link models
```

تصمیم‌های اصلی schema:

- `Therapy` و `Technique` دو entity مستقل‌اند.
- هر Therapy یک `TherapyFamily` اصلی دارد، اما classificationهای هم‌پوشان می‌توانند چندتایی باشند.
- `TherapyDisorder.clinical_role` از `evidence_basis` جدا است تا «نقش بالینی» با «نوع پشتوانه شواهد» یکی نشود.
- provenance جدید registry جدا نمی‌سازد و از `SourceReference` موجود استفاده می‌کند.
- `review_status` فقط metadata ساده `unreviewed / source_checked / reviewed` است؛ workflow کامل review همچنان برای v1.0 باقی مانده است.
- content entityهای اصلی `is_active` و `seed_managed` دارند تا lifecycle آینده history-safe بماند.
- فایل‌های runtime نسخه‌ای قدیمی ادغام شده‌اند؛ backend اکنون `views.py`, `serializers.py` و `seed_mvp.py` canonical دارد و فایل‌های `v3_*` / `v4_*` موازی ندارد.
- migration history حذف نشده است، چون برای ارتقای امن دیتابیس‌های قبلی لازم است.

Therapy migrations:

```text
0013_therapy_technique_techniqueconcept_and_more.py
0014_studyactivity_therapy_therapybookmark_therapynote.py
0015_researchdataset_researchrecord_and_more.py
0016_techniqueconcept_seed_managed_and_more.py
0017_researchdataset_ingestion_audit_and_more.py
```

### Research Dataset Ingestion (v0.5.5 data enrichment)

دو corpus پژوهشی JSON به‌صورت کامل داخل DB import شده‌اند و فایل‌های اصلی پس از ممیزی SHA/round-trip از root پروژه حذف شده‌اند. برای import فایل پژوهشی جدید یا re-import فایل بازسازی‌شده:

```bash
python manage.py import_research_datasets <path-a.json> <path-b.json>
```

برای verify کردن آرشیو DB بدون نیاز به فایل اصلی:

```bash
python manage.py verify_research_datasets
```

برای بازسازی دقیق فایل‌های اصلی از DB:

```bash
python manage.py export_research_datasets <output-dir>
```

اگر فایل ورودی موقت در اختیار باشد، حالت‌های ایمن import نیز حفظ شده‌اند:

```bash
python manage.py import_research_datasets <paths...> --dry-run
python manage.py import_research_datasets <paths...> --no-promote
```

معماری import دو لایه است:

- `ResearchDataset` علاوه بر JSON parsed، metadata، statistics، quality-control و SHA-256، حالا `raw_text` دقیق فایل اصلی و `ingestion_audit` را هم نگه می‌دارد؛ بنابراین source file بعد از import قابل بازسازی byte-for-byte است.
- `ResearchRecord` هر entity/relation/claim را با external ID، canonical key، source IDs، `name_en/name_fa` و وضعیت promotion ایندکس می‌کند.
- Sourceها با اولویت DOI → URL → title/year dedupe می‌شوند و author/DOI/PMID/verification metadata حفظ می‌شود.
- داده‌های schema-compatible و source-backed به runtime canonical promote می‌شوند؛ v0.5.5 این مسیر را برای Concept/Symptom/Therapy/Technique آغاز کرد و v0.6.2 آن را به Psychologist/Theory/Timeline و relationهای صریح آن‌ها گسترش داد. داده‌های ضعیف‌تر، بدون source یا ناسازگار staging-only می‌مانند.
- ResearchRecordهای Psychologist/Theory/Timeline همچنان losslessly در staging archive حفظ می‌شوند، اما اکنون 93/51/61 staging row به‌ترتیب روی 76 Psychologist، 45 Theory و 61 TimelineEvent canonical map شده‌اند. Claim و ResearchGap همچنان staging/review material هستند.
- existing curated content overwrite نمی‌شود؛ importer فقط رکورد جدید می‌سازد یا فیلدهای خالی را محافظه‌کارانه تکمیل می‌کند.
- relationهای imported دارای `seed_managed=False` هستند؛ `seed_mvp` فقط relationهای متعلق به خودش را مدیریت می‌کند و research relationها را deactivate نمی‌کند.
- bilingual audit روی بخش‌های آموزشی اصلی رکوردبه‌رکورد انجام می‌شود. عنوان رسمی مقالات، DOI/PMID و bibliographic metadata عمداً به ترجمه ساختگی تبدیل نمی‌شوند و به زبان اصلی منبع حفظ می‌شوند.

وضعیت corpus فعلی پس از import و حذف فایل‌های source:

```text
2 ResearchDataset
1,918 ResearchRecord
189 canonical SourceReference
148 Concept (20 cognitive distortions)
107 Symptom
241 Disorder (existing canonical disorder catalog preserved)
10 TherapyFamily
16 TherapyClassification
20 Therapy
35 Technique
479 ResearchRecord relationship rows promoted (176 pre-v0.6 + 303 v0.6 future-domain)
660 Knowledge Graph nodes / 1,299 edges / 45 build queries / 54 edge kinds
```

آرشیو دقیق فایل‌های حذف‌شده داخل DB:

```text
psychology_atlas_research_dataset.json
618,107 bytes
SHA-256 753a7d3edf2239becdf2bb27073e8e56fcd24399a5a901bea98da89fbb660bc0

psychology_atlas_research_dataset_complete___1.json
1,281,373 bytes
SHA-256 3bfa4fe8b465ff0b6b5b1aaf511372efb136c42ccb0db58a5468645aaf6b27e9
```

آرشیو staging همچنان losslessly شامل 130 Psychologist record، 53 Theory record، 63 Timeline event، 82 Claim، 25 Research Gap و audit/correction metadata است. از سه دامنه اول، رکوردهای source-backed مطابق pipeline محافظه‌کارانه v0.6.2 به runtime canonical map شده‌اند؛ Claim/ResearchGap هنوز promote نشده‌اند.

### Scientific Therapy Seed

موجودی seeded Therapy Atlas عمداً کوچک و source-backed نگه داشته شده است:

```text
3 Therapy families
5 overlapping classifications
6 Therapies
9 Techniques
9 Therapy ↔ Disorder links
7 Therapy ↔ Concept links
10 Therapy ↔ Technique links
8 Technique ↔ Concept links
10 dedicated Therapy sources
```

Therapyهای seeded:

```text
Cognitive Behavioral Therapy (CBT)
Behavioral Activation (BA)
Interpersonal Psychotherapy (IPT)
Dialectical Behavior Therapy (DBT)
Cognitive Processing Therapy (CPT)
Prolonged Exposure Therapy (PE)
```

منابع seed از NICE، NIMH، Beck Institute و VA National Center for PTSD هستند. تمام Therapy/Techniqueهای seeded با `review_status=source_checked` ثبت می‌شوند، نه `reviewed`.

### Therapy API

```text
GET /api/therapies/
GET /api/therapies/taxonomy/
GET /api/therapies/compare/?slugs=<2-to-4-slugs>
GET /api/therapies/<slug>/
GET/POST /api/therapy-bookmarks/
DELETE   /api/therapy-bookmarks/<slug>/
GET      /api/therapy-notes/
GET/PUT/DELETE /api/therapy-notes/<slug>/
GET /api/techniques/
GET /api/techniques/<slug>/
```

فیلترهای Therapy شامل `q`, `family`, `classification`, `disorder`, `concept`, `evidence_basis`, `clinical_role` هستند. Techniqueها با `q`, `therapy`, `concept` فیلتر می‌شوند. Detail responseها provenance هر relation را نیز برمی‌گردانند.

### Therapy Atlas Frontend

```text
/therapies
/therapies/[slug]
/techniques/[slug]
```

- Therapy Explorer دارای جست‌وجوی فارسی/انگلیسی، Family rail، classification chips، مرتب‌سازی اتصال/نام و حالت card/compact است.
- Therapy و Technique در UI همچنان دو Entity مستقل‌اند.
- صفحه Therapy بخش‌های معرفی، تکنیک‌ها، زمینه‌های بالینی، مفاهیم، شواهد/محدودیت‌ها و منابع دارد.
- رابطه‌های Therapy ↔ Disorder، Therapy ↔ Concept و Therapy ↔ Technique همراه provenance همان رابطه نمایش داده می‌شوند.
- Technique Detail درمان‌های متصل، Conceptهای متصل، محدودیت‌ها، safety note و منابع مستقیم را نمایش می‌دهد.
- Evidence Basis در UI به‌صراحت به‌عنوان نوع پشتوانه شواهد نمایش داده می‌شود، نه رتبه‌بندی شخصی درمان.

### Compare + Personal Features + Final Hardening

- `/compare?type=therapy` بین ۲ تا ۴ Therapy را با ترتیب انتخاب کاربر و فقط روی ابعاد ساختاریافته مقایسه می‌کند: Family، classifications، اصول، ساختار، Techniques، Disorder relations، Concepts، limitations، safety و provenance.
- Compare هیچ efficacy ranking، similarity percentage یا «بهترین درمان» تولید نمی‌کند و API نیز disclaimer صریح برمی‌گرداند.
- Therapy Detail اکنون Bookmark خصوصی، لینک مستقیم به Therapy Compare و تب «یادداشت من» دارد.
- `TherapyBookmark` و `TherapyNote` کاملاً user-scoped هستند؛ duplicate bookmark idempotent است، note تا ۱۲٬۰۰۰ کاراکتر محدود می‌شود و محتوای inactive در لیست‌های شخصی نمایش داده نمی‌شود.
- Saved، Notes و Dashboard اکنون Therapy را کنار Disorder و Concept پوشش می‌دهند.
- Bookmark/Note درمان در `StudyActivity` ثبت می‌شود، اما هیچ `UserTherapyProgress` یا mastery percentage ساخته نشده است.
- Compare requestها در هر دو حوزه Disorder/Therapy abort-safe شده‌اند تا response قدیمی نتواند انتخاب جدید را overwrite کند.
- query plan Therapy Compare از ۲۵ query ثابت به حداکثر ۱۴ query در regression fixture کاهش یافت و budget تستی دارد.

### Cross-domain Integration + Knowledge Graph

- تب درمان در Disorder Detail اکنون relationهای ساختاریافته `TherapyDisorder` را همراه Clinical Role، Evidence Basis و منبع همان رابطه نمایش می‌دهد.
- Concept Detail درمان‌ها و Techniqueهای مرتبط را مستقیماً از `TherapyConcept` و `TechniqueConcept` نشان می‌دهد.
- Global Search اکنون Disorder، Concept، Symptom، Therapy، Technique و DSM MASTER را پوشش می‌دهد و aliasهای دقیق مانند CBT/ERP را اولویت می‌دهد.
- Atlas Graph اکنون پنج node type دارد: Concept، Disorder، Symptom، Therapy و Technique.
- چهار خانواده edge جدید به Graph اضافه شده‌اند: Therapy ↔ Disorder، Therapy ↔ Concept، Therapy ↔ Technique و Technique ↔ Concept.
- edgeهای Therapy/Technique در Graph provenance منبع دارند و تغییر source/relation cache را invalidate می‌کند.
- Path Finder همچنان shortest path واقعی را روی edgeهای ذخیره‌شده محاسبه می‌کند؛ `dsm_nearby` به‌طور پیش‌فرض shortcut مسیر مفهومی نیست.
- Graph هیچ treatment ranking یا personalized recommendation تولید نمی‌کند.

## Stack

- **Frontend:** Next.js 16.3.8 + React 19.3 + TypeScript
- **Backend:** Django 5.2 + Django REST Framework
- **Auth:** JWT + automatic access-token refresh
- **Database now:** SQLite
- **Database later:** PostgreSQL-ready through Django ORM + migrations
- **Content:** deterministic/idempotent seed command, no content-admin UI yet

## Preserved hardening baseline

- Practice submit قبل از هر تغییر state، integrity پاسخ صحیح و active بودن choice/concept را validate می‌کند.
- Seed محتوای تاریخی user-owned را حذف نمی‌کند؛ stale child content به‌صورت soft-inactive نگه داشته می‌شود.
- Quiz/Case progress بر اساس عملکرد واقعی افزایش می‌یابد و score ضعیف دیگر mastery مصنوعی ایجاد نمی‌کند.
- GET جزئیات Disorder read-only است؛ ثبت view فقط از endpoint رسمی progress انجام می‌شود.
- Neighborhood filter قبل از BFS اعمال می‌شود و خروجی disconnected تولید نمی‌کند.
- `min_degree` روی graph نهایی فیلترشده اعمال می‌شود.
- Path Finder جهت traversal را حفظ می‌کند و `dsm_nearby` به‌صورت پیش‌فرض shortest-path مفهومی را shortcut نمی‌کند.
- Atlas/DSM graph queryها سبک‌تر شده‌اند و Atlas graph cache با model signals invalidation می‌شود.
- ورودی‌های عددی oversized به 400 تبدیل می‌شوند، نه 500.
- timezone اپ از env قابل تنظیم است و پیش‌فرض `Asia/Tehran` است.
- با `DEBUG=0` backend بدون `SECRET_KEY` بالا نمی‌آید و HTTPS redirect، secure cookies و `SECURE_HSTS_SECONDS` به‌صورت امن پیش‌فرض فعال می‌شوند؛ `SECURE_HSTS_INCLUDE_SUBDOMAINS` و `SECURE_HSTS_PRELOAD` عمداً opt-in هستند چون فعال‌سازی کورکورانه آن‌ها می‌تواند deployment را قفل کند. GZip، DRF throttling، CSP/security headers و JWT refresh blacklist/logout نیز فعال‌اند.
- Frontend raceهای Practice/Neighborhood/Path، stale Compare و DSM Graph URL/count state اصلاح شده‌اند.

## Historical content inventory (baseline through v0.8.4)

The counts and graph budget below preserve the older baseline. Current v0.9 has four research archives / 2,294 records and a 751-node / 1,369-edge full graph, including the Brain/Assessment additions. Use the dated final-release audit above for current counts and measurements.

موجودی زیر **runtime live فعلی در v0.6.6** است، نه فقط seed baseline اولیه:

- **241 canonical Disorder pages** across 20 DSM chapters + 1 supplemental medication/adverse-effects section
- **107 active Symptoms**
- **148 active Concepts**, including **20 Cognitive Distortions**
- **31 Concept aliases**
- **65 Disorder ↔ Concept links**
- **40 Concept ↔ Concept relationships**
- **19 Concept ↔ Symptom links**
- **50 flashcards**
- **10 Therapy families + 16 Therapy classifications**
- **20 active Therapies + 35 active Techniques**
- **28 Therapy ↔ Disorder links**
- **43 Therapy ↔ Concept links**
- **50 Therapy ↔ Technique links**
- **54 Technique ↔ Concept links**
- **76 canonical Psychologists + 7 Psychologist aliases**
- **45 canonical Theories + 2 Theory aliases**
- **61 canonical Timeline events** spanning **1879–2026** in the currently promoted corpus
- v0.6 explicit relations: **48 PsychologistTheory**, **74 PsychologistConcept**, **19 PsychologistTherapy**, **75 TheoryConcept**, **3 TheoryTherapy**, **3 TheoryTheory**, **55 TimelinePsychologist**, **27 TimelineTheory**, **25 TimelineTherapy**, **1 TimelineTechnique**, **35 TimelineConcept**
- **18 Cognitive Distortion recognition practice items × 4 choices = 72 choices**
- **12 daily challenges × 4 choices**
- **5 quizzes × 8 questions = 40 questions**
- **6 staged clinical cases × 3 stages = 18 case stages**
- **189 canonical SourceReference** rows shared across research/runtime provenance
- **2 ResearchDataset + 1,918 ResearchRecord** rows retained losslessly
- **479 promoted ResearchRecord relationship rows** = 176 pre-v0.6 + 303 v0.6 future-domain; 326 relationship rows remain staging-only
- Current Knowledge Graph: **660 nodes / 1,299 edges / 45 build queries / 54 edge kinds**; Psychologist/Theory/Timeline are integrated through **365 explicit v0.6 relations** with relation-level provenance
- Institutional/source metadata remains attached to seeded content, while imported scientific entities/relations preserve their own explicit `SourceReference` provenance
- **DSM-5-TR Persian MASTER reference layer:** 438 addressable educational/structural records imported from the audited 2026-08-29 bundle without flattening non-diagnosis records into disorders
- **243 formal-diagnosis MASTER records → 241 canonical Atlas disorder pages**; 2 duplicate structural occurrences remain independently addressable in DSM MASTER but collapse to one Disorder page each
- **30 curated disorder pages preserved + 211 DSM-generated disorder pages**
- **22 Neurodevelopmental Disorder pages**, including Autism Spectrum Disorder and Attention-Deficit/Hyperactivity Disorder
- **Disorders Explorer:** sticky chapter rail, responsive chapter selector, deep Persian/English search, grid/compact view modes, keyboard `/` focus shortcut, and browser-local recently viewed disorders

## DSM-5-TR Persian MASTER reference layer

Source bundle:

```text
DSM5TR_MASTER_2026-08-29_bundle/
```

The importer verifies the source JSON, preserves the complete parsed document in `DSMCorpus.raw_document`, and builds a normalized searchable `DSMRecord` index. The source manifest SHA256 is preserved and verified during the audited import:

```text
9680d7b1e85ae4ef58efa58f7c76bfcc04c7b317f1fbd40cbb2e27be02542694
```

Imported record types are deliberately kept separate:

```text
243 formal diagnoses
 92 structural/title records
 65 clinical-attention conditions/codes
 20 structural references
  8 research conditions
  7 Section III alternative-model records
  2 specifiers
  1 additional code
438 total addressable MASTER records
```

Routes:

```text
/dsm
/dsm/<MASTER-ID>
```

The DSM explorer supports Persian/English full-text search, chapter and classification filters, hierarchy navigation, source registry links, audited quality metadata, official-update notes, targeted assessment, differential review, course, educational management, safety flags, self-test questions, and a lazy-loaded view of remaining file-level metadata/indexes. Every canonical formal diagnosis is synchronized into the main Disorder Atlas with Persian and English names, and each Disorder page links back to its matching MASTER profile.

For legacy bootstrap without a configured CMS publication target or a prior publication receipt, import or refresh the bundle idempotently from the backend directory:

```powershell
python manage.py import_dsm_master
python manage.py import_dsm_master --dry-run
```

For a CMS-reviewed replacement, run `python manage.py import_dsm_master --stage` against the intended environment. Staging preserves the current public version and creates an inactive corpus and editorial proposal. Compare the corpora in the DSM workspace. Review the staged proposal with a source locator `dsm-source:KEY` for each source key used by its records, then approve the exact revision's public-display rights for metadata, text and translation. Final approval and Apply in the publication workspace require `CMS_PUBLICATION_TARGET` to identify the environment and a fresh MFA confirmation for each action. The Apply receipt links the activated version and the previous corpus IDs.

The bundle itself states that it is an educational/structural reference, not verbatim DSM diagnostic criteria, not an automated diagnostic tool, and not a substitute for current professional coding or individualized treatment guidance. Proposed/non-final changes remain distinct from approved updates.

## Core features

### Concepts Atlas

Routes:

```text
/concepts
/concepts/<slug>
```

Each concept can include:

- Persian and English names
- simple definition
- academic definition
- educational example
- concept kind + domain + subtype taxonomy
- searchable Persian/English aliases
- recognition cues, counterexamples and common-confusion notes for Cognitive Distortions
- Concept ↔ Concept relationships with richer semantics
- relationship-level provenance support
- Disorder ↔ Concept relationships and roles
- Concept ↔ Symptom relationships
- institutional/source metadata
- linked flashcards
- personal progress
- personal bookmark
- personal note

Every curated seeded disorder has at least one Concept link. Every Cognitive Distortion subtype now has an active flashcard, and the dedicated practice bank covers definition recognition plus harder confusion/contrast cases. DSM-generated Disorder pages may rely primarily on their linked MASTER profile until dedicated cross-domain enrichment is added.

### Knowledge Graph (historical v0.5.4 snapshot)

The layers, counts and examples in this subsection describe the earlier graph baseline. Current v0.9 has ten node types and a 751-node / 1,369-edge full graph, with sourced Brain containment and isolated Assessment families. See the final-release audit above for current types, path semantics and measured query costs.

Route:

```text
/map
```

The graph is built from database relationships, not fabricated similarity percentages.

Current graph layers:

```text
Concept ↔ Concept
Disorder ↔ Concept
Concept ↔ Symptom
Disorder → Symptom
Therapy ↔ Disorder
Therapy ↔ Concept
Therapy ↔ Technique
Technique ↔ Concept
Disorder ↔ Disorder via DSM nearby-title links
```

Original curated graph baseline:

```text
95 nodes
  35 concepts
  30 curated disorders
  30 symptoms
144 base Atlas edges
```

Current graph:

```text
330 nodes
  44 concepts
 241 canonical disorders
  30 symptoms
   6 therapies
   9 techniques

23 Concept ↔ Concept edges
65 Disorder ↔ Concept edges
15 Concept ↔ Symptom edges
65 Disorder → Symptom edges
 9 Therapy ↔ Disorder edges
 7 Therapy ↔ Concept edges
10 Therapy ↔ Technique edges
 8 Technique ↔ Concept edges
570 DSM MASTER nearby-title edges
= 772 edges
```

The map supports two source-grounded scopes: the original Atlas graph and a DSM MASTER graph. The DSM scope contains 438 MASTER nodes and 2,400 relations (415 hierarchy, 1,826 nearby-title links, 159 differential links that resolve to another MASTER record). Generic differential phrases are not forced into graph nodes.

The map supports node browsing, node-type filters, direct-neighbor exploration and deep links such as:

- live graph/node/edge counts
- per-node degree from real edges
- edge-type filtering
- structured edge explanations when available
- exploration history/path
- high-connectivity node shortcuts
- richer node metadata (English/Persian name, group and summary)
- Concept domain/subtype/minimum-degree filters
- Concept Neighborhood Explorer with depth 1 or 2
- server-side shortest-path finder between any two Atlas nodes

```text
/map?node=concept:avoidance
```

### Flashcards + Spaced Repetition

Route:

```text
/flashcards
```

Flashcard progress is private per user and stores:

```text
state
due_at
interval_days
ease_factor
repetitions
lapses
last_rating
last_reviewed_at
```

Ratings:

```text
again
hard
good
easy
```

The review queue supports contextual filtering:

```text
/flashcards?concept=avoidance
/flashcards?disorder=panic-disorder
```

The server calculates the next due date. Client-side code does not control SRS state.

### Study Activity Engine

The backend records meaningful study events:

```text
Disorder View
Concept View
Quiz Completed
Case Completed
Flashcard Review
Daily Challenge
Note Saved
Bookmark Saved
```

Repeated Disorder/Concept view events within a short window are deduplicated to avoid inflating analytics from React development remounts or rapid refreshes.

### Study Center

Route:

```text
/study
```

Includes:

- current study streak
- 42-day study heatmap
- due flashcards
- unseen flashcards
- reviewed flashcards
- concepts studied
- concepts mastered
- Daily Challenge
- Recommendation Engine

The streak and heatmap remain backward-compatible with historical quiz, case and disorder-progress data while avoiding double-counting StudyActivity events.

### Daily Challenge

Route/API:

```text
GET  /api/daily-challenge/
POST /api/daily-challenge/
```

Properties:

- deterministic daily selection from active challenge content
- answers do not expose `is_correct` before submission
- one attempt per user per calendar day
- duplicate/concurrent submission is handled safely
- existing attempts continue to show the original challenge even if active challenge content changes later that day
- concept progress and study activity are updated after submission

### Search

Route:

```text
/search
```

Searches simultaneously across:

- Disorders
- Concepts
- Symptoms linked to active disorders

The client uses cancellation/debounce to prevent stale request races.

### Dashboard

Route:

```text
/dashboard
```

Includes:

- study streak
- topics studied
- concepts studied/mastered
- quiz average
- case average
- saved items
- notes
- review due/new counts
- 42-day heatmap
- study recommendations
- continue learning for disorders
- continue learning for concepts
- weak topics
- recent quizzes/cases
- recent disorder/concept notes
- recent disorder/concept bookmarks

Inactive/stale educational content is filtered from user-facing lists so old user records do not create links to deactivated pages.

### Universal Notes / Saved Base

Routes:

```text
/saved
/notes
```

Both pages now combine Disorder and Concept user data while keeping ownership private per authenticated user.

## Core account and learning features

The current system preserves the established learning core:

- registration / login / logout
- automatic JWT access-token refresh
- Disorders Atlas with Persian RTL detail pages
- symptom-aware disorder search
- Compare Disorders for 2–4 disorders
- staged Clinical Cases
- server-side case scoring and feedback
- quizzes with server-side scoring
- Disorder bookmarks
- Disorder notes
- activity-based Disorder progress
- not-found/error/loading states
- CORS support for both `localhost:3000` and `127.0.0.1:3000`

## Data ownership

User-owned records remain scoped to the authenticated user:

- Disorder bookmarks
- Concept bookmarks
- Disorder notes
- Concept notes
- Disorder progress
- Concept progress
- Flashcard SRS progress
- Quiz attempts
- Case attempts
- Daily Challenge attempts
- Study activity

The seed command updates educational content without intentionally deleting user-owned records.

## Database architecture

The frontend has no SQLite dependency. Persistence stays behind Django ORM:

```text
Next.js / React
       ↓
Django REST API
       ↓
Django ORM
       ↓
SQLite now / PostgreSQL later
```

The current Atlas migration tip is `0037_v094_assessments_atlas`. Additive `0033`–`0036` implement Brain storage/review protections; `0037` adds Assessment storage. Upgrade/preservation evidence is recorded in the final-release audit above.

Historical migration inventory through v0.8.4:

```text
0003_concept_dailychallenge_dailychallengechoice_and_more.py
0004_alter_concept_kind.py
```

## Quick start

### Backend

```powershell
cd backend
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_mvp
python manage.py runserver 8000
```

Backend API:

```text
http://127.0.0.1:8000/api/
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Frontend:

```text
http://localhost:3000
```

`http://127.0.0.1:3000` is also supported locally.

## Important API routes

```text
POST /api/auth/register/
POST /api/auth/login/
POST /api/auth/refresh/
GET  /api/auth/me/

GET  /api/categories/
GET  /api/disorders/
GET  /api/disorders/<slug>/
GET  /api/disorders/compare/?slugs=a,b

GET  /api/concepts/
GET  /api/concepts/<slug>/
POST /api/concepts/<slug>/view/
GET  /api/concepts/<slug>/neighborhood/?depth=1|2

GET  /api/concept-map/
GET  /api/concept-map/path/?from=<node-id>&to=<node-id>
GET  /api/concept-map/?node_type=&domain=&kind=&subtype=&category=&relation=&min_degree=
GET  /api/cognitive-distortions/overview/
GET  /api/cognitive-distortions/practice/
POST /api/cognitive-distortions/practice/<slug>/submit/
GET  /api/atlas-overview/
GET  /api/search/?q=<query>

GET  /api/dsm/overview/
GET  /api/dsm/metadata/
GET  /api/dsm/study-kit/
GET  /api/dsm/graph/
GET  /api/dsm/records/?q=<query>&type=<type>&chapter=<number>
GET  /api/dsm/records/<MASTER-ID>/
GET  /api/dsm/records/by-disorder/<slug>/

GET  /api/flashcards/
GET  /api/flashcards/review-queue/
POST /api/flashcards/<slug>/review/

GET/POST /api/daily-challenge/
GET      /api/study/overview/

GET/POST /api/bookmarks/
DELETE   /api/bookmarks/<slug>/
GET/POST /api/concept-bookmarks/
DELETE   /api/concept-bookmarks/<slug>/

GET /api/notes/
GET/PUT/DELETE /api/notes/<slug>/
GET /api/concept-notes/
GET/PUT/DELETE /api/concept-notes/<slug>/

POST /api/progress/<slug>/view/
GET  /api/dashboard/

GET  /api/quizzes/
GET  /api/quizzes/<slug>/
POST /api/quizzes/<slug>/submit/

GET  /api/cases/
GET  /api/cases/<slug>/
POST /api/cases/<slug>/submit/
```

## Historical release validation baseline (through v0.8.4)

These results retain their original phase scope. Fresh v0.9 checks and outstanding release gates are recorded in the final-release audit above.

Current validation baseline:

```text
Django system check                  PASS
Backend tests                        98 / 98 PASS
DSM import idempotency               PASS · 1 corpus / 438 records / 241 canonical Disorder pages / 6 sources
DSM diagnosis sync                    PASS · 243 formal records → 241 canonical pages · 211 created + 30 curated preserved
Neurodevelopmental chapter            PASS · 22 Disorder pages including Autism Spectrum Disorder and ADHD
DSM resolved relations               PASS · 1,826 nearby / 159 differential
DSM graph                            PASS · 438 nodes / 2,400 edges
Atlas graph with DSM layer           PASS · 330 nodes / 772 edges
DSM study inventory                  PASS · 2,190 self-tests / 438 exam tips / 14 glossary terms
DSM source SHA256                    PASS · matches bundle manifest
Migration drift                      none
Python compileall                    PASS
pip check                            PASS
TypeScript typecheck                 PASS
Next.js production build             PASS
npm audit --audit-level=low           0 vulnerabilities
Frontend main-route smoke test        PASS
Therapy Atlas production build         PASS · /therapies + /therapies/[slug] + /techniques/[slug]
Therapy Atlas HTTP runtime smoke       PASS · list + CBT detail + ERP detail render seeded content
Therapy Compare + Personal tests        PASS · 8 targeted compare/ownership/validation/query-budget/seed-preservation tests
Therapy Compare query budget            PASS · <=14 queries for bounded 2-item comparison fixture
Research dataset import test             PASS · lossless + source dedupe + conservative promotion + idempotency + seed-preservation
Research raw-file round-trip              PASS · exact byte size + SHA-256 reproduction from DB after source deletion
Research bilingual ingestion audit        PASS · all primary educational sections have complete EN/FA names + key content; normalized Claim/Psychologist/Theory/Timeline indexes complete
Research archive verifier                 PASS · 2 datasets / 1,918 records verified without original JSON files
Research corpus live inventory            PASS · 2 datasets / 1,918 records / 189 sources / 148 concepts / 107 symptoms / 20 therapies / 35 techniques
v0.6.5 integrated Knowledge Graph        PASS · 660 nodes / 1,299 edges / 45 build queries / 54 kinds · 365 explicit v0.6 edges
Disorders Explorer hydrated E2E       PASS · 241 catalog / chapter rail / recent Autism persistence
DSM API + route smoke test            PASS
Concept inventory                PASS · 44 concepts / 12 distortions / 8 aliases
Relation provenance              PASS · 12 Beck-backed distortion membership relations
Concept ↔ Symptom layer          PASS · 15 structured links
Flashcard inventory              PASS · 50 active cards
Distortion practice              PASS · 18 items / 72 choices / exactly 1 correct per item
Knowledge Graph                         PASS · 5 node types / 772 edges / provenance / filters / depth-2 neighborhood / shortest-path
Seed/DSM category compatibility       PASS · two seed runs keep 21 DSM-backed categories
Live route smoke                 PASS · API + /cognitive-distortions + /concepts + /map + /study
Authenticated Practice E2E            PASS · submit → StudyActivity → ConceptProgress → StudyOverview
DSM overview HTML payload             ~115 KB after lazy metadata loading
```

The Disorders Explorer browser validation remains part of the regression baseline together with production-build, live HTTP smoke tests for Concept/Graph/Distortion routes, and an authenticated Practice-to-Study-Engine runtime flow.

Real user-flow validation covered:

```text
Register
Auth / Me
JWT Refresh
Concept View
Concept Bookmark
Concept Note
Disorder View
Disorder Bookmark
Flashcard Review
Daily Challenge
Cognitive Distortion Practice
Study Overview
Dashboard
Therapy Compare
Therapy Bookmark
Therapy Note
Unified Saved
Unified Notes
```

## Scientific/content rules

- Do not copy DSM text verbatim.
- Do not invent similarity percentages.
- Do not present educational summaries as a personal diagnosis.
- Keep educational examples clearly non-diagnostic.
- Keep source metadata attached to educational content.
- Before production/publication, content should receive dedicated scientific review and more granular claim-level citations.

## Roadmap from v0.5.5

Therapy Atlas is being implemented as five bounded v0.5.x parts:

```text
v0.5.1  Therapy Architecture + Backend Foundation ✅
v0.5.2  Scientific Therapy Seed + API ✅
v0.5.3  Therapy Atlas Frontend ✅
v0.5.4  Cross-domain Integration + Knowledge Graph ✅
v0.5.5  Compare + Personal Features + Final Hardening ✅
        Research Dataset Ingestion + provenance-safe enrichment ✅ (same v0.5.5 baseline)
v0.6    Psychologists + Theories + Timeline
v0.7    Advanced Branching Clinical Cases + Analytics
v0.8.1  Study Planning Foundation ✅
v0.8.2  Study Blocks + Deterministic Scheduler ✅
v0.8.3  Advanced Recommendations V2 ✅
v0.8.4  Today Study Mode + Study Sessions + UI ✅
v0.8    Study Mode + Exam Planning + Advanced Recommendations ✅ COMPLETE
v0.9    Brain Atlas + Assessments Atlas implemented; final release gates pending
v1.0    Admin CMS + Scientific Review Workflow + Research / Source Management + Full Cross-Domain Integration + Final production hardening (deferred)
```

## Deliberately not part of v0.5.5

These remain later-version work rather than partially implemented placeholders:

- Therapy progress/mastery until real learning evidence exists
- Personalized treatment recommendation
- Psychologists Atlas
- Theories Atlas
- Psychology Timeline
- Brain Atlas
- dedicated Assessments Atlas
- fully branching Clinical Cases
- adaptive question bank
- exam planning / study plans
- XP / achievements
- advanced recommendation engine
- content-admin CMS and scientific review workflow
- claim-level citation graph

See `PROJECT_SPEC.md` for the broader product direction.
