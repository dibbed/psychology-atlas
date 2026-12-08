# v1.4.0 workspace follow-up

**Unverified development branch, not release clearance.** This branch is deliberately based on the exact existing PR #77 head, with separate files from the last observed local working tree. The local computer connector disconnected before the preceding verified fixes could be committed and pushed. Do not overwrite or reset that working tree. Integrate both workstreams only after saving local changes and reviewing the combined diff.

## Implemented source changes

- Four-area mobile navigation using existing routes, hidden for authentication and focused study sessions.
- Guest-specific home entry paths and member-specific continuation using actual dashboard counts/progress.
- Shared private library controls and local-only Persian-normalized query and category filtering; no note text or queries in URLs.
- Shared reading contents navigation for DSM record sections, Brain structure and Assessment family/version/source sections; conditional sections omitted when unavailable.
- Today workspace section links and progress from actual scheduled/completed block minutes.
- Comparison table headers, keyboard-scrollable regions and literal recorded-value difference indicators (not inferred clinical similarity).
- Knowledge graph direct node-browser/detail links and wider desktop workspace; existing graph semantics and selected-node data intact.
- Focused flashcard review control, native progress semantics, repeat-key protection and submission lock; quiz question navigation and review filter; case history shortcuts preserving immutable decisions.
- CMS dashboard task-first grouping based on existing permissions, real record counts and existing governed queues.
- Search example terms, not fabricated ranked results. New library helper regression tests included in frontend CI.

## Acceptance

No full build, hosted CI, accessibility audit, browser or device acceptance is claimed for this follow-up. Previous 72/72 focused checks per browser engine apply only to the earlier local workstream, not this combined candidate. The historical WebKit notice cancellation remains a concern despite a later zero-page-error run. Re-run all affected routes and roles, both themes, 320 through 1920 CSS px, zoom and keyboard workflows, existing and new tests, including no focus obscuration from the mobile navigation and correct scroll anchors. Preserve privacy and publication gates. The version remains 1.3.0 until the combined release candidate is verified. Physical Safari and assistive-technology testing and real learner research remain open.

Before any release, integrate the local changes to auth, study creation, account menu, global search, practice layout and CMS navigation regression fixes; run full CI and CodeQL against the final head. Record exact evidence and only then prepare version metadata and the release.
