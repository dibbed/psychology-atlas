# DSM reader and graph accessibility follow-up

This is follow-up work after the v1.2.0 source-code release. It does not change the database schema, scientific approval state, or release tag.

## Changes

- Six native, keyboard-accessible DSM overview section links provide direct access to classification, records, chapters, study guidance, provenance and sources. Targets retain visible focus and account for the measured sticky header.
- Graph paths use an ordered, wrapping list rather than a horizontally scrolling chain. Each returned edge shows its recorded direction, explanation and available public source metadata; absent or truncated sources are not represented as complete evidence.
- The path form has distinct accessible names for the start and end controls and announces loading and result status. DSM graph selection and relation filters expose pressed state.
- A missing published DSM corpus produces an explicit empty state in the DSM map, while other API failures keep their existing error handling. The release browser harness includes the empty route.

## Local verification

Production Next.js build and TypeScript checking passed. The focused browser harness passed the following scenarios on Chromium, Firefox and WebKit, at 320 CSS px in light mode and 1440 CSS px in dark mode:

| Scenario | Checks passed |
| --- | ---: |
| Six DSM fragment targets, keyboard focus and header clearance | 6 |
| Graph path, direction, public provenance and responsive reflow | 6 |
| DSM graph keyboard selection and filter state | 6 |
| Empty DSM map with repeated scope parameters | 6 |
| Total | 24 |

Each row counts one scenario per browser/viewport combination; individual assertions are more granular. The populated fixture used an isolated copy with 438 published DSM records, and the empty fixture was separately migrated. Both were disposable SQLite fixtures, not the canonical PostgreSQL runtime. No real learner writes or scientific publication actions were performed. Physical devices, real screen-reader output, password managers, field Web Vitals and the full PostgreSQL regression suite are outside this focused local verification.

## Reproduce

Use the production build against a disposable loopback runtime with reviewed DSM records and public graph relation sources. Install the same Playwright browser tooling as the [frontend QA report](FRONTEND_QA_v1.2.0.md). Set the API URL at build time to the same loopback origin used for the test.

From the repository root, for example:

```powershell
$env:UI_QA_DISPOSABLE = "1"
$env:UI_QA_ORIGIN = "http://127.0.0.1:3431"
$env:UI_QA_API_ORIGIN = "http://127.0.0.1:8431/api"
$env:UI_QA_BROWSER = "chromium"
node scripts/reader_graph_accessibility_qa.cjs
```

Repeat with `firefox` and `webkit`. For the empty-corpus scenario, use a separately migrated disposable database without published DSM records and set `UI_QA_EMPTY_DSM=1`. Never use the production or canonical database for QA.
