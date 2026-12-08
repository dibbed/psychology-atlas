# v1.4.0 Experience Architecture workstream

**Development candidate, not a released version or production approval.**

The v1.3.0 implementation and version metadata are merged; CI and CodeQL passed for that merge. Publication of the v1.3.0 GitHub release is a separate operation. This branch preserves the existing typography, light/dark palette, backend authorization and scientific governance. No schema or canonical data changes are intended.

## First implementation slice

| Area | Implemented in this branch | Acceptance still required |
| --- | --- | --- |
| Learner sign-in | Shared allowlisted continuation URLs for login, registration and selected entry points; account recovery link; no automatic replay of writes | Full auth, session-expiry, browser Back, storage and password-manager journeys |
| Navigation | Four learner workspaces, dedicated practice hub, grouped practice links, Ctrl/Cmd+K search shortcut | Responsive and keyboard QA, menu discoverability, first-use observation |
| Search | Independent failure handling for Atlas and DSM; explicit incomplete results/unavailable corpus; retry and stale-result guards retained | Hosted fault regression, ranking/filter UX, meaningful response-time measurements |
| Scientific reading | URL-backed sections for six detail views and named keyboard-focusable panels | Real-browser reload/Back, responsive and assistive-technology QA; harmonize other reader layouts |
| Study plan | Native quick access to goal, capacity, scope and schedule without changing write semantics | Validate long-page reflow and all study-plan interactions; guided creation and focused sessions remain open |
| CMS | Role-filtered sidebar categories, direct entry to search, operations, study operations and help; single active route | Browser coverage across permissions, narrow widths and dirty-form behavior |

## Verification plan

- Run the new learner continuation Node tests, TypeScript, production build and existing CMS unit tests.
- Run the existing release browser harness with added practice, shortcut, reader section, synthetic registration and sign-in journeys; verify partial search errors without losing successful results.
- Run full backend suites and all required PostgreSQL, extended CMS, CodeQL and repository gates. Keep source and test fixtures separate.
- Compare actual screenshots in both themes at 320, 390, 768, 1024, 1440 and 1920 CSS px; exercise zoom, keyboard, reduced motion and focus. Verify mobile navigation and screen readers manually on target devices. Do not equate WebKit emulation with physical Safari.
- Document actual results and failures before marking the PR ready. No new release tag until final merge and post-merge CI.

## Remaining v1.4 design scope

Prioritize public directory and detail-page information hierarchy, accessible reader/table-of-contents consistency for DSM/Brain/Assessments, compare and graph layouts, a clearer account menu and guest/member homepage, guided study creation, focused practice sessions, personal library and notes, and CMS queue/detail/form workspaces. Reuse shared tokens and avoid decorative redesign or changing scientific meaning. Validate all 100 prior route patterns plus new routes and representative authenticated workflows.

Positive per-kind CMS operation acceptance, real PostgreSQL host recovery, target TLS/secrets, live supervision, production-scale restore/RPO/RTO, scientific rights and legal/privacy approvals, and human educational validation remain separately tracked in [production acceptance](PRODUCTION_ACCEPTANCE.md). Do not manufacture evidence or enable destructive/publication gates.

At initial development, the local computer connector was unavailable. Remote source edits and local isolated pure-function tests do not establish full product or production acceptance.

## Integration update (2026-12-08)

The two workstreams were integrated at b5bdbae. Subsequent local work completed a shared six-reader desktop frame, guided study links and time meter, CMS field and review shortcuts, recovery continuation, scoped practice CSS and homepage prefetch budget. Earlier connection/branch limitations above are historical; see [release notes](RELEASE_NOTES_v1.4.0.md) and [actual local QA evidence](ui/EXPERIENCE_ARCHITECTURE_QA_v1.4.0.json) for current scope. This is a source candidate; hosted CI on the final commit, physical devices, assistive technology and real learner validation are not represented as complete.
