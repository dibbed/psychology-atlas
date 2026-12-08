# Psychology Atlas v1.3.0: Reliability & Quality

This source-code milestone builds on the PostgreSQL 17 runtime and Persian-first redesign. It improves discoverability, reading navigation, graph accessibility, CMS security verification, recovery evidence and release quality. It is not approval for public production deployment.

## For learners and repository visitors

- Bilingual learner guides, real application screenshots, clearer setup and documentation paths, and dedicated scientific feedback, product feedback and bug-report templates.
- Six quick-access links in the DSM reference, with keyboard focus and sticky-header clearance.
- Ordered graph paths with direction, explanation and available public source metadata; keyboard-accessible controls and a clear empty state when the published DSM corpus is unavailable.

## Reliability and engineering

- Registry-wide CMS boundary regression across 90 content kinds and 104 governance resources: 1,212 API checks per database, including 1,018 rejected requests with correlated audit records. All four test methods passed on PostgreSQL and SQLite. This does not claim successful CRUD coverage for every model.
- Synthetic PostgreSQL snapshot recovery verifies 202 tables (including migration history), 1,880 rows, 369 foreign keys, two private artifacts, matching digests and sequences, corruption rejection and privacy suppression. Local simulated incident-to-verified-restore time was 4.422 seconds; production RPO/RTO remain unverified.
- Four targeted PostgreSQL tests for worker lease fencing, completion recovery, multi-instance cache consistency and connection recovery passed locally.
- Updated Next.js to 16.5.0, React and React DOM to 19.3.1, and associated npm dependencies. Updated pinned GitHub Actions for Python, Node, CodeQL and dependency review. Retained Django 5.2.
- The existing required Repository hygiene check now fails closed unless all application CI jobs, including PostgreSQL and extended CMS browser QA, succeed.

## Evidence

- [Production acceptance workstream](PRODUCTION_ACCEPTANCE.md): measurements, test commands, limitations and remaining criteria.
- [Reader and graph QA](ui/READER_GRAPH_QA.md): 24 focused scenarios across Chromium, Firefox and WebKit; physical Safari/device and screen-reader testing are still outstanding.
- [PR #73](https://github.com/dibbed/psychology-atlas/pull/73), [PR #74](https://github.com/dibbed/psychology-atlas/pull/74) and [PR #75](https://github.com/dibbed/psychology-atlas/pull/75) were merged. The combined implementation at `e18ac742e7b30bd7f9f51237c96a6e9f40e68e7a` passed [all 10 CI jobs](https://github.com/dibbed/psychology-atlas/actions/runs/47972111538) and [both CodeQL analyses](https://github.com/dibbed/psychology-atlas/actions/runs/47972111540). Final version-metadata verification is tracked by the release PR and the tagged commit's own CI.
- Fresh isolated npm installation, TypeScript, production build and npm audit (zero reported vulnerabilities) passed for the integrated dependency candidate. The new CI result gate passed 21 simulated success/denial combinations.

## Upgrade and boundaries

No database migration is introduced relative to v1.2.0. PostgreSQL 17 and the existing governance, authentication, MFA and privacy boundaries remain intact. Follow the [getting started guide](GETTING_STARTED.md) for a disposable demo; never seed or overwrite canonical data to fill missing content.

The production release gate remains separate. Complete positive operation coverage, real deployment acceptance, monitoring, TLS/secrets, supervised workers, representative recovery and approved RPO/RTO, scientific review, publication rights, privacy approval and real learner research are outstanding. The canonical Assessments corpus is not authorized by this source release.

See the [changelog](../CHANGELOG.md), [release readiness](RELEASE_READINESS.md) and [GitHub releases](https://github.com/dibbed/psychology-atlas/releases) for exact publication status.
