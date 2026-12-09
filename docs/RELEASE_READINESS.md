# Release readiness

[Documentation home](README.md) · [v1.3.0 release notes](RELEASE_NOTES_v1.3.0.md) · [GitHub releases](https://github.com/dibbed/psychology-atlas/releases)

## v1.4.0 candidate

The [experience architecture release notes](RELEASE_NOTES_v1.4.0.md) and [local QA evidence](ui/EXPERIENCE_ARCHITECTURE_QA_v1.4.0.json) document the current candidate. Hosted CI and post-merge checks must pass on the final commit before the source release. Physical device, assistive-technology and real learner validation remain open. No target production approval is granted.

## What is verified for v1.3.0

v1.3.0 is a **source-code milestone**, not a production deployment. It retains PostgreSQL 17 and the v1.2.0 frontend design system. No database schema migration is introduced relative to v1.2.0.

| Evidence | Status and scope |
| --- | --- |
| PRs #73, #74 and #75 | Merged; final implementation PR checks passed. |
| Implementation main commit e18ac74 | [CI](https://github.com/dibbed/psychology-atlas/actions/runs/47972111538) and [CodeQL](https://github.com/dibbed/psychology-atlas/actions/runs/47972111540) passed. Final release metadata requires its own CI. |
| CMS and recovery | [Production acceptance workstream](PRODUCTION_ACCEPTANCE.md): local 1,212 API checks per database and measured synthetic snapshot recovery. Positive operation coverage and target acceptance remain incomplete. |
| Frontend | Earlier [v1.2.0 QA](ui/FRONTEND_QA_v1.2.0.md), plus [24 focused reader and graph scenarios](ui/READER_GRAPH_QA.md). |

See [v1.3.0 release notes](RELEASE_NOTES_v1.3.0.md) and [GitHub Releases](https://github.com/dibbed/psychology-atlas/releases/latest) for publication status. The historical [v1.1.0 migration evidence](RELEASE_NOTES_v1.1.0.md) remains unchanged.

## What remains before public deployment

The existing release gate must be satisfied with actual external evidence. Local tests and a successful source release do not establish these approvals:

- Target infrastructure, HTTPS, secrets and deployment-specific configuration.
- Live worker supervision, monitoring, recovery channels and backup/restore rehearsal on the target environment.
- Independent scientific and rights approvals, including authorized publication of governed data.
- Privacy retention, legal hold and erasure policy approval before enabling destructive controls.
- Target environment database and operational acceptance, plus explicit release authorization.

The detailed historical gate contracts are recorded in the [P22 release handoff](v1.0-p22-release-handoff.md) and [acceptance evidence ledger](v1.0-p20-acceptance-evidence-ledger.md). Do not alter or override these gates to achieve a green status.

## Product validation still needed

Physical-device input, screen-reader output, password-manager behavior, field INP and human usability research remain unverified. Simulated mobile LCP in the v1.2.0 QA report was 2.765 seconds, above the 2.5-second target. These are known limitations, not evidence that every user will encounter a failure.

The canonical Assessments dataset is empty pending authorized publication. A seeded or reviewed test fixture is not evidence that the full dataset is publicly approved.

## Release evidence policy

Use the source revision, exact CI run and test environment when describing results. Preserve dated reports as historical evidence. Avoid claims of universal accessibility compliance, clinical effectiveness, security guarantees or production readiness based solely on laboratory tests.
