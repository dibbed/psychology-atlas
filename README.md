<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg" />
  <img src="docs/images/banner-light.svg" alt="Psychology Atlas · اطلس روان‌شناسی" width="900" />
</picture>

# Psychology Atlas · اطلس روان‌شناسی

**Explore psychology as connected knowledge, not isolated definitions.**

A Persian-first educational platform for exploring psychological science, practicing what you learn, and tracing the relationships between concepts.

[![Release](https://img.shields.io/github/v/release/dibbed/psychology-atlas)](https://github.com/dibbed/psychology-atlas/releases/latest)
[![CI](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/ci.yml)
[![CodeQL](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml/badge.svg)](https://github.com/dibbed/psychology-atlas/actions/workflows/codeql.yml)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-336791)](docs/POSTGRESQL_MIGRATION.md)

[Explore the screenshots](#visual-tour) · [Getting started](docs/GETTING_STARTED.md) · [راهنمای فارسی](docs/USER_GUIDE_FA.md) · [Documentation](docs/README.md)

</div>

<div dir="rtl" align="right">

**از یک مفهوم شروع کن؛ ارتباطش را با اختلال‌ها، نظریه‌ها، درمان‌ها و مغز ببین و با تمرین یادگیری‌ات را ادامه بده.**

اطلس روان‌شناسی برای دانشجویان، علاقه‌مندان به روان‌شناسی و کسانی طراحی شده که می‌خواهند دانش را به‌صورت مفهومی و پیوسته یاد بگیرند. رابط فارسی، راست‌به‌چپ و دو تم روشن و تاریک دارد.

[راهنمای آشنایی با اطلس و مسیر یادگیری](docs/USER_GUIDE_FA.md)

</div>

## Visual tour

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/home-dark.png" />
    <img src="docs/images/home.png" alt="Persian homepage with search and pathways into the psychology atlas" width="900" />
  </picture>
</p>

| Explore the atlas | Read and connect ideas |
| --- | --- |
| [![Disorder explorer](docs/images/disorders.png)](docs/images/disorders.png) | [![Scientific disorder reader](docs/images/disorder-reader.png)](docs/images/disorder-reader.png) |
| Browse and compare disorders in a paginated catalog. | Read scientific explanations, references and related topics. |
| [![Concept explorer](docs/images/concepts.png)](docs/images/concepts.png) | [![Interactive knowledge graph](docs/images/map.png)](docs/images/map.png) |
| Discover definitions, examples and relationships. | Follow links between published knowledge domains. |

[Mobile screenshot](docs/images/concepts-mobile.png) · [Light theme](docs/images/home.png) · [Dark theme](docs/images/home-dark.png)

These are local v1.2.0 application screenshots using test/public datasets; they are not mockups or evidence of a live public deployment.

## What you can do

| Explore | Learn actively |
| --- | --- |
| Browse psychological disorders, concepts, therapies and theories. | Review flashcards with spaced repetition and practice quizzes. |
| Explore DSM reference structures, neuroscience and psychology history. | Build study plans, schedule sessions and track progress. |
| Search Persian and English terms and follow the knowledge graph. | Practice cognitive distortions and branching educational cases. |
| Compare disorders and examine source-linked content. | Save topics and keep personal notes in your own workspace. |

**For educators and reviewers:** a separate editorial workspace supports revision history, source attribution, scientific review, material rights, publication controls and audit trails. Public content is intentionally restricted when approval or rights are missing.

## Why this project exists

Psychology Atlas combines three experiences that are often separate:

- **A reference atlas:** find a topic and read its surrounding context.
- **A connected knowledge map:** explore meaningful relationships, rather than memorizing isolated entries.
- **An active learning workspace:** revisit material through practice, study planning and personal notes.

The interface is Persian-first, with bilingual terminology, self-hosted fonts, responsive layouts and light/dark reading themes.

## Getting started

There is no verified public application URL at this time. You can explore the screenshots, read the documentation and inspect the released source.

For authorized local evaluation, the [getting started guide](docs/GETTING_STARTED.md) provides Windows and macOS/Linux instructions for an isolated demo. PostgreSQL 17 is the primary runtime; the explicitly configured SQLite demo uses a temporary database and does not touch existing data.

| I want to… | Start here |
| --- | --- |
| Understand the app and how to study with it | [راهنمای فارسی](docs/USER_GUIDE_FA.md) · [English user guide](docs/USER_GUIDE.md) |
| Run a local evaluation | [Getting started](docs/GETTING_STARTED.md) |
| Understand the code | [Architecture](docs/ARCHITECTURE.md) · [Developer guide](docs/DEVELOPMENT.md) |
| Explore the visual design | [Design system](docs/ui/DESIGN_SYSTEM.md) |
| Review test evidence | [Frontend QA](docs/ui/FRONTEND_QA_v1.2.0.md) · [Reader and graph QA](docs/ui/READER_GRAPH_QA.md) · [Acceptance evidence](docs/PRODUCTION_ACCEPTANCE.md) |
| Follow development | [Releases](https://github.com/dibbed/psychology-atlas/releases) · [Changelog](CHANGELOG.md) |

## Built with

| Frontend | Backend | Data |
| --- | --- | --- |
| Next.js 16 · React 19 · TypeScript | Python · Django 5.2 · Django REST Framework | PostgreSQL 17 · Django ORM |

The [architecture guide](docs/ARCHITECTURE.md) explains the separation between public reading, personal learning, editorial administration and database access.

## Current status

**v1.4.0 | Experience Architecture** reorganizes the learner and editorial experience while retaining the existing scientific and privacy boundaries. See [release notes](docs/RELEASE_NOTES_v1.4.0.md), [local QA evidence](docs/ui/EXPERIENCE_ARCHITECTURE_QA_v1.4.0.json) and [GitHub Releases](https://github.com/dibbed/psychology-atlas/releases/latest) for the actual published version.

This is not a production deployment claim. Governed publication, scientific/legal approvals, production infrastructure, real-device and assistive-technology validation, and human usability research have separate acceptance requirements. The Assessments Atlas supports educational instrument metadata; its canonical dataset is intentionally empty until authorized publication. A seeded demo is not the complete scientific corpus.

> **Educational & Clinical Safety Notice:** Psychology Atlas is for learning and scientific organization. It is not a medical device, diagnostic service, clinical scoring system, treatment recommendation tool or substitute for professional care.

## Feedback & project updates

If the project is useful or interesting to you, you can [star the repository](https://github.com/dibbed/psychology-atlas) or follow its [releases](https://github.com/dibbed/psychology-atlas/releases).

Feedback on Persian readability, navigation, educational workflows and scientific references is welcome through the [issue tracker](https://github.com/dibbed/psychology-atlas/issues). Please read the [feedback and contribution guide](CONTRIBUTING.md) first. Report security issues [privately](SECURITY.md), not in public issues.

## Usage notice & attribution

This public repository is a technical showcase and portfolio reference. **No open-source license is granted.** Public visibility does not grant permission to copy, modify, redistribute, sublicense or create derivative works beyond rights inherent in GitHub's Terms of Service. Contact the repository owner for explicit written permission for reuse.

Third-party fonts and datasets retain their own licenses: [font licenses](frontend/app/fonts), [Brain Atlas attribution](docs/research/brain/v0.9.2c/THIRD_PARTY_NOTICES.md) and [Assessments dataset](docs/research/assessments/v0.9.4/README.md).


## Maintainer

Maintained by **Ali Khalili (Dibbed / ItsDibbed)**. Psychology Atlas is an educational software project; it is not a clinical or diagnostic service.

- [Official website and profile](https://dibbed.github.io/about/)
- [GitHub profile](https://github.com/dibbed)
- [LinkedIn](https://www.linkedin.com/in/itsdibbed/)
- [Telegram](https://t.me/dibbed)

[All documentation](docs/README.md) · [Security policy](SECURITY.md) · [Project history](docs/HISTORY.md)
