# Engineering decisions

This document describes observable design trade-offs, not a claim about who wrote individual lines of code. For local setup and test commands, see the [developer guide](DEVELOPMENT.md).

| Decision | Rationale and trade-off |
| --- | --- |
| Server-side educational scoring | Keeps grading consistent and avoids trusting client-provided scores; backend tests must cover scoring and attempt state. |
| Django ORM with PostgreSQL 17 primary and opt-in SQLite fixtures | PostgreSQL 17 is the primary runtime database (`DB_ENGINE=postgresql`, fail-closed without silent SQLite fallback) for row-level locking, advisory locks, and production concurrency parity; explicit `DB_ENGINE=sqlite` remains available for isolated CI and local demo/browser QA fixtures. |
| Persian-first search | Arabic/Persian character variants support practical lookup without changing stored scientific names. Ranking and alias visibility require regression coverage. |
| Stable slugs and scientific references | Content can be linked and updated without depending on database IDs. Public projections must respect scientific and rights boundaries. |
| Separate editorial and public state | Drafts and review actions should not accidentally become public content. The publication path must explicitly validate and preserve history. |
| Semantic themes and local typography | Shared color tokens and locally hosted Persian/Latin fonts help maintain readability across the atlas and CMS; legacy surfaces still need verification in both themes. |
| Shareable search and pagination | URL-backed DSM filters and page state make navigation recoverable; debounced history updates and cancellation reduce stale requests. |

Evidence: [architecture](ARCHITECTURE.md), [search implementation](../backend/atlas/search_utils.py), [migration guide](POSTGRESQL_MIGRATION.md), [CI](../.github/workflows/ci.yml). For release-specific outcomes, see [frontend QA](ui/FRONTEND_QA_v1.2.0.md), [release readiness](RELEASE_READINESS.md) and [historical records](HISTORY.md).

## Review criteria

When proposing a change, explain the user problem, alternatives considered, affected data contracts, and tests run. Do not invent personal authorship, rejected alternatives, measurements or scientific approvals. Document observed results with the exact source revision and environment.
