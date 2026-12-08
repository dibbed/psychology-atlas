# Release readiness

[Documentation home](README.md) · [v1.2.0 release notes](RELEASE_NOTES_v1.2.0.md) · [GitHub release](https://github.com/dibbed/psychology-atlas/releases/tag/v1.2.0)

## What is verified

v1.2.0 is a **source-code milestone**, not a production deployment. It includes the v1.1.0 PostgreSQL runtime and the v1.2.0 frontend redesign and accessibility improvements. No database schema migration is required for the v1.1.0 to v1.2.0 update.

| Evidence | Status and scope |
| --- | --- |
| PR #71 | Merged; all required checks passed on the final PR head. |
| Tagged main commit | [CI](https://github.com/dibbed/psychology-atlas/actions/runs/47852020011) and [CodeQL](https://github.com/dibbed/psychology-atlas/actions/runs/47852020082) passed. |
| PostgreSQL | Prior local migration parity and integration tests documented in [v1.1.0 notes](RELEASE_NOTES_v1.1.0.md). |
| Frontend | 100 route entries, 288 representative viewport/theme combinations, and focused checks on Chromium, Firefox and WebKit; see [QA report](ui/FRONTEND_QA_v1.2.0.md) for coverage boundaries. |

For subsequent candidate work, see the [production acceptance workstream](PRODUCTION_ACCEPTANCE.md). Its new boundary and recovery evidence is scoped to the recorded local fixtures, not the tagged v1.2.0 release.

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
