# Engineering decisions

This document describes observable design trade-offs, not a claim about who wrote individual lines of code.

| Decision | Rationale and trade-off |
| --- | --- |
| Server-side educational scoring | Keeps grading consistent and avoids trusting client-provided scores; backend tests must cover scoring and attempt state. |
| Django ORM with SQLite and PostgreSQL | SQLite makes local learning accessible; PostgreSQL supports stronger deployment/concurrency scenarios. Backend-specific locking behavior still needs separate tests. |
| Persian-first search | Arabic/Persian character variants support practical lookup without changing stored scientific names. Ranking and alias visibility require regression coverage. |
| Stable slugs and scientific references | Content can be linked and updated without depending on database IDs. Public projections must respect scientific and rights boundaries. |
| Separate editorial and public state | Drafts and review actions should not accidentally become public content. The publication path must explicitly validate and preserve history. |

Evidence: [architecture](ARCHITECTURE.md), [search implementation](../backend/atlas/search_utils.py), [migration guide](POSTGRESQL_MIGRATION.md), [CI](../.github/workflows/ci.yml). For actual phase outcomes, see [historical records](README-history.md).

## Review criteria

When proposing a change, explain the user problem, alternatives considered, affected data contracts, and tests run. Do not invent personal authorship, rejected alternatives, measurements or scientific approvals. Document observed results with the exact source revision and environment.
