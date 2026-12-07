# Explore Psychology Atlas

[Project overview](../README.md) · [راهنمای فارسی](USER_GUIDE_FA.md) · [Local evaluation](GETTING_STARTED.md)

Psychology Atlas brings reference reading, connected knowledge and personal study into one Persian-first interface. It is designed for students and self-directed learners, with a separate governed editorial workspace.

![Psychology Atlas homepage](images/home.png)

## Your first study session

1. Search for a concept or disorder you are studying, in Persian or English.
2. Open the topic, read the explanation and explore its published related concepts and sources.
3. Sign in if you want to save content or keep private notes.
4. Use the study hub to create a plan, practice flashcards or quizzes, or work through an educational case.
5. Return to your dashboard to review your saved content and learning progress.

## Find your way around

These are application routes after a local instance is running, not live public website links.

| Area | Route | What to expect |
| --- | --- | --- |
| Search | `/search` | Find published topics in Persian or English. |
| Disorders and comparison | `/disorders`, `/compare` | Browse, read and compare published records. |
| Concepts and therapies | `/concepts`, `/therapies` | Definitions, relationships and educational approaches. |
| DSM and Brain Atlas | `/dsm`, `/brain` | Published reference structures and sourced anatomical records. |
| Psychology history | `/psychologists`, `/theories`, `/timeline` | People, ideas and events. |
| Knowledge map | `/map` | Explore connected published knowledge. |
| Assessments | `/assessments` | Educational instrument metadata when publication is authorized. |
| Study | `/study`, `/flashcards`, `/quizzes`, `/cases` | Planning and active learning. |
| Personal workspace | `/dashboard`, `/saved`, `/notes` | Your own saved material and progress. |

## Reading and accessibility

Choose a light or dark reading theme in the header. The app uses Persian-first layouts with bilingual scientific terms and self-hosted fonts. The release includes responsive layouts, keyboard navigation, and focused browser accessibility checks; full assistive-technology and physical-device validation are not yet established.

[Mobile concepts preview](images/concepts-mobile.png) · [Verification scope](ui/FRONTEND_QA_v1.2.0.md)

## Editorial workspace

Authorized editors use a separate CMS to prepare revisions, review sources and rights, and publish approved content. An ordinary learner account does not grant administrative privileges.

## What the atlas does not do

- It does not diagnose mental disorders, prescribe treatment, or measure clinical competence.
- Assessments are educational metadata, not interactive psychological testing or clinical scoring.
- Unpublished or restricted records may be absent. The canonical Assessments dataset is currently empty pending authorization; demo fixtures may contain different data.
- There is no verified public deployment URL at the time of this release.

## Feedback

For a confusing screen, broken interaction or scientific reference question, see the [feedback guide](../CONTRIBUTING.md). Please do not include personal health information or private account data. Follow the [release history](https://github.com/dibbed/psychology-atlas/releases) to see what changes.
