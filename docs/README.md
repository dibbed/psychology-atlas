# Documentation

[Project home](../README.md) · [Latest release](https://github.com/dibbed/psychology-atlas/releases/latest) · [راهنمای فارسی](USER_GUIDE_FA.md)

Psychology Atlas v1.4.0 combines a Persian-first reference atlas, learning workspace and scientific editorial system. Choose the guide that matches what you want to do.

## Explore the product

| Guide | For whom |
| --- | --- |
| [User guide (فارسی)](USER_GUIDE_FA.md) | Persian-speaking students and learners |
| [User guide (English)](USER_GUIDE.md) | Anyone exploring the product |
| [Visual tour](../README.md#visual-tour) | Visitors who want to see the interface |
| [Social preview artwork](media/social-preview.png) | Shareable project illustration (not a live deployment screenshot) |
| [Release notes](RELEASE_NOTES_v1.4.0.md) | What changed in v1.4.0 |
| [Experience QA evidence](ui/EXPERIENCE_ARCHITECTURE_QA_v1.4.0.json) | Local browser, layout and laboratory performance evidence |
| [Feedback and contribution](../CONTRIBUTING.md) | Reviewers, educators and people reporting issues |

## Evaluate or develop locally

| Guide | Purpose |
| --- | --- |
| [Getting started](GETTING_STARTED.md) | Isolated local demo on Windows, macOS or Linux |
| [Developer guide](DEVELOPMENT.md) | Code layout, commands, testing and frontend verification |
| [Architecture](ARCHITECTURE.md) | Application layers and trust boundaries |
| [Engineering decisions](ENGINEERING.md) | Design choices and maintenance trade-offs |
| [Design system](ui/DESIGN_SYSTEM.md) | Color tokens, typography, spacing and accessibility |
| [Project specification](../PROJECT_SPEC.md) | Detailed versioned behavioral contracts |

## Operate and review

| Guide | Purpose |
| --- | --- |
| [Local operations](LOCAL_OPERATIONS.md) | PostgreSQL startup, backup, CMS sign-in and MFA |
| [PostgreSQL migration](POSTGRESQL_MIGRATION.md) | Safe transfer, parity verification and rollback |
| [Account recovery contract](cms-account-recovery.md) | Security boundaries for a deployment recovery adapter |
| [Release readiness](RELEASE_READINESS.md) | What is verified and what still requires external approval |
| [Production acceptance workstream](PRODUCTION_ACCEPTANCE.md) | Per-requirement engineering evidence, recovery measurements and remaining staging criteria |
| [Security policy](../SECURITY.md) | Supported versions and private vulnerability reporting |
| [Public repository operations](PUBLIC_REPOSITORY_OPERATIONS.md) | Repository workflow and CI policy |

## Evidence and scientific data

- [Frontend QA report](ui/FRONTEND_QA_v1.2.0.md) and [baseline UI/UX audit](ui/UI_UX_AUDIT_v1.2.0.md): verified scope, before/after metrics and limitations.
- [Security audit](security/SECURITY_AUDIT_v1.0.0.md), [threat model](security/THREAT_MODEL_v1.0.0.md) and [endpoint matrix](security/ENDPOINT_SECURITY_MATRIX.md): dated security evidence.
- [Brain dataset](research/brain/v0.9.2c/README.md), [third-party notices](research/brain/v0.9.2c/THIRD_PARTY_NOTICES.md) and [Assessments dataset](research/assessments/v0.9.4/README.md): sources and rights boundaries.
- [Acceptance evidence ledger](v1.0-p20-acceptance-evidence-ledger.md) and [release handoff](v1.0-p22-release-handoff.md): historical v1.0 verification and operations evidence.

## History

Read the [release history and archive index](HISTORY.md), [changelog](../CHANGELOG.md) or [GitHub releases](https://github.com/dibbed/psychology-atlas/releases).

Dated handoffs, archived README content, baseline audits and previous release notes are kept as evidence for their recorded version and test environment. They are not current setup instructions. Use the guides above for current behavior and the source code and CI for exact implementation evidence.
