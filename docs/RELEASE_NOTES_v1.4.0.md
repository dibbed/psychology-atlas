# Psychology Atlas v1.4.0 | Experience Architecture

A source-code milestone for a Persian-first learning and editorial experience. The release tag is the authoritative publication record. This version does not authorize public production deployment.

## Learner experience

- Four workspaces: explore, study, practice and personal library, with mobile navigation and distinct guest/member entry.
- Safe, allowlisted return destinations for login, registration and account recovery; session-expiry return and accessible account disclosure. No automatic replay of writes.
- URL-backed search categories, partial results when a source fails, explicit unavailable DSM, retry and stale-response guards, keyboard shortcut and sample queries.
- Consistent six-reader desktop frame, vertical keyboard navigation and deep links; DSM, brain and instrument-family contents navigation; graph node details and accessible comparison tables. Recorded differences are not clinical rankings.
- Guided draft-first study configuration, next-step links and session elapsed-time display without claiming learning completion; focused flashcard controls, quiz answer review and immutable case history.
- Private library filters normalize Persian/Arabic text locally. No note text or library search query is written into URLs.

## Editorial experience

Role-filtered CMS navigation and dashboard priorities, schema field shortcuts, review detail anchors and clearly scoped queue counts. Existing authorization, MFA, dirty-form, ETag, revision, review and publication boundaries remain intact. No migration or dependency upgrade is introduced relative to v1.3.0.

## Local verification evidence

[Structured QA evidence](ui/EXPERIENCE_ARCHITECTURE_QA_v1.4.0.json) records the observed results:

| Check | Result and scope |
| --- | --- |
| Route patterns | 101/101, including 58 CMS login gates, at 390px. Not full authenticated CMS route coverage. |
| Responsive layout | 150 light and 150 dark checks across 25 representative routes and six widths (320, 390, 768, 1024, 1440, 1920). No recorded overflow, runtime or console errors in the final layout runs. |
| Automated accessibility | 28 sampled axe scans across both themes, zero reported violations in those samples; eight 200% text-size checks passed. Not a WCAG conformance certification. |
| Focused learner workflows | 84 assertions each in Chromium, Firefox and WebKit (252 total), zero page errors; canceled speculative requests separately observed. |
| CMS form/role boundary | 18 assertions with actual synthetic MFA and drafts; no canonical changes. |
| CMS review | 25 assertions with source/scientific review, dependency invalidation and policy checks. |
| Account recovery | 10 assertions with an isolated synthetic account, actual CSRF/MFA-bound recovery and new credential authentication. |
| Build and logic | Next.js 16.5.0 production build, TypeScript, five learner/library test methods. |

The initial integrated hosted browser run failed a practice-card surface assertion. Local regression now independently verifies resting and hovered theme tokens. Route sweep also exposed a CSS selector collision in cognitive-distortion practice, fixed by scoping the hub styles. The first large layout run hit the default anonymous throttle; layout stress runs used a higher rate exclusively in disposable processes. Real application throttle settings were not changed. The 300 layout checks predate the final homepage prefetch-only edit; focused workflows and lab measurements were rerun after it.

## Laboratory performance

Single-run local Chromium measurements, identical local fixture, cache disabled; mobile emulation uses 4x CPU slowdown, 80ms latency and 200KB/s download. These are not field Core Web Vitals or a production SLA.

| Homepage measurement | Before limiting homepage prefetch | After |
| --- | ---: | ---: |
| Desktop resource requests | 45 | 20 |
| Mobile resource requests | 28 | 14 |
| Desktop LCP | 212 ms | 188 ms |
| Mobile LCP | 908 ms | 812 ms |
| Mobile CLS | 0 | 0 |
| Desktop CLS | 0.0033 | 0.0033 |

After the edit, mobile LCP for the practice hub and sampled concept was 836ms and 848ms respectively. These timings are observational and variable; the request count difference demonstrates the intended prefetch budget on this fixture.

## Reproduction and limits

The [workspace QA harness](../scripts/experience_workspace_qa.cjs) requires an explicitly disposable SQLite backend on 127.0.0.1:8431 and a Next production build on 127.0.0.1:3431. Use isolated Playwright and axe-core tooling via NODE_PATH, set UI_QA_DISPOSABLE=1, UI_QA_ORIGIN, UI_QA_API_ORIGIN and UI_QA_OUTPUT. Run modes routes, responsive-light, responsive-dark, zoom and perf separately. Prepare reviewed fixture records using the existing CI procedure; never publish fixture content into the canonical database. Elevated DRF rates apply only to high-volume disposable layout stress runs. Normal auth and CMS regressions remain separate.

Final hosted CI and CodeQL must run on the combined candidate, then on final main before publishing the release. Physical Safari/mobile devices, actual assistive technology and password managers, wider authenticated CMS visual/operation coverage, field performance and real learner research are not completed by these checks. Target deployment, legal/privacy, scientific rights and production recovery approval remain separate in [production acceptance](PRODUCTION_ACCEPTANCE.md). No new corpus, permissions or production publication clearance is implied.
