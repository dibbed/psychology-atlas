# Psychology Atlas v1.2.0 frontend review

The redesign at c9e773f already established a warm editorial palette, Persian typography, paginated directories, and a compact mobile CMS. This review kept that direction and focused on failure recovery, reflow, URL state, and keyboard navigation. Historical v1.1.0 results are recorded in the [baseline audit](UI_UX_AUDIT_v1.2.0.md).

## CMS release failure

- **FAIL on the historical CI run.** With the P14 synthetic account at 320 CSS px in RTL, the operations receipt and non-clearance text were both present. The document reported a scroll width of 323px in a 320px viewport. GitHub annotated the job with exit code 1. Its archived screenshot shows content reaching beyond the inline edge while the landmark is focused. [Failed Browser Release QA job](https://github.com/dibbed/psychology-atlas/actions/runs/47752544847/job/146408584452)
- **PASS for the upstream fix.** The next GitHub Browser Release QA job passed at c9e773f. The unmodified local Windows run passed 134 checks, including a receipt width of 320px. The existing fix removes the mobile scrollbar reservation, lets CMS stack children shrink below their automatic minimum, and moves the focus outline inside the landmark. [Passing upstream CI run](https://github.com/dibbed/psychology-atlas/actions/runs/47759541137)
- **NOT TESTED under the exact hosted runner geometry.** The unchanged historical harness at fe011ef passed locally in Windows Chrome and WSL Chromium, reporting 305px and 318px respectively. WSL used the CI-pinned Playwright 1.64.0 browser, production Next.js, and disposable SQLite. The exact 323px document width remains evidence from the hosted job.
- An instrumented WSL replay found a nested CMS stack with `min-width:auto` and a 300px scroll width inside a 278px box. Within its card, headings and paragraphs began at x = −6px. Under that run’s data and fonts, applying only the stack-sizing rule reduced document scroll width from 316px to 305px with the gutter still reserved. Applying the full upstream patch yielded 320px with `scrollbar-gutter:auto` and an inset solid focus outline. The geometry establishes the intrinsic-sizing contribution. The focus experiment alone did not change local scroll width.
- The P14 regression now also activates the CMS skip link from the keyboard, checks the focused landmark and its solid inset outline, and requires the actual document to fit at 320px.

## Prioritized inventory

Effort estimates describe relative engineering time. Risk describes the affected behavior.

| Priority | Observed problem or opportunity | Change and learner value | Effort / risk | Acceptance |
|---|---|---|---|---|
| P0 | CMS operations receipt was 323px wide in hosted P14 QA | Preserve the upstream intrinsic sizing and add keyboard reflow coverage. Owners can read receipt evidence on narrow screens. | Small / medium | P14 sees the receipt, the warning, and a visible focus ring with no document overflow at 320px. |
| P1 | DSM and global search crashed with two query parameters of the same name | Normalize duplicate input with first-value semantics. Shared links open reliably. | Small / low | Both routes render results when opened with repeated parameters. |
| P1 | DSM ignored the page in the URL and lost its page and filters on reload | Keep chapter, type, query, and pagination in the URL. | Small / medium | A 438-record fixture requests 24 per page, displays 19 pages, and restores the correct records after reload or Back. |
| P1 | A fresh seeded database had no public DSM corpus and displayed the generic error boundary | Show a Persian empty-reference state and a link to the disorders atlas when the overview returns 404. | Small / low | The missing corpus yields a usable page. Other API failures retain the error boundary. |
| P1 | Search displayed a stale query after selecting the Search navigation link | Synchronize with the App Router’s history state and debounce updates while typing. | Small / medium | A same-route link clears the search and Back restores it. Rapid edits commit the final string. |
| P1 | Denied browser storage caused a public-shell SecurityError and hid the page | Treat unavailable token reads as signed out and use the system theme. | Small / low | The home landmark survives denied storage and opens in system dark mode. |
| P1 | Study-plan entry requested a return path but sign-in redirected to the dashboard | Allow the existing study-plan list, creation, and numeric detail paths. | Small / medium | A synthetic learner enters through a protected creation URL, signs in, saves a draft, and reloads the detail. |
| P1 | Chronology tabs lacked RTL arrow navigation, roving focus, and panel linkage | Reuse the shared tabs on theories, psychologists, and timeline details. | Small / low | Left Arrow and End select the visible tab. The panel names the active tab. |
| P1 | The tab fade hid part of the end tab and the scroll box clipped focus | Remove the mask, use an inset outline, and derive scroll padding from the real header. | Small / low | At 320px and 1440px the tab bar pins below the header and the end tab stays visible and clickable. |
| P1 | Keyboard pagination removed the focused DSM button during loading | Keep the pager mounted while a new page resolves. | Small / low | Enter on Previous changes pages and the same control retains focus. |
| P1 | The public skip link focused a landmark whose outline was suppressed | Limit the legacy reset to non-keyboard focus. | Small / low | Enter visibly focuses the target with an inset outline. |
| P1 | Login measured 481px wide in a 390px viewport when root text was enlarged to 200% | Let form tracks and inputs shrink to the available space. | Small / low | Both auth forms fit at 200% root text size. Password reveal keeps its reserved padding and autocomplete metadata. |
| P1 | Axe flagged the concept counts rail for keyboard-inaccessible scrolling | Reflow the statistics at narrow widths and reuse the Persian labels from the explorer. | Small / low | All category counts wrap into view and the rail passes the scoped axe check. |
| P1 | Axe flagged an accessible name on the untyped disorders loader | Give the loader status semantics. | Small / low | The loading state exposes a named status without an invalid ARIA attribute. |
| P2 | Mobile Brain Atlas showed 60 text nodes at 11px in the sampled list | Use the small-text token for card and hierarchy metadata. | Small / low | Card and hierarchy labels compute to at least 12px at the default text size. |
| P2 | The Latin font was preloaded even when the homepage used the Arabic font | Load Inter on demand and retain the Persian preload. | Small / low | The homepage waterfall avoids the unused early Latin font request and bilingual detail text remains readable. |
| P2 | Long DSM reference sections still create a tall reading page | Prototype an in-page contents list for explorer, chapters, provenance, and study guidance. | Medium / low | Each section is reachable from a named link and stays clear of the mobile header. |
| P2 | Graph relationships are harder to inspect with nonvisual interaction | Expand the existing list-based path into a documented keyboard workflow. | Medium / medium | A keyboard user can find two nodes, inspect the path, and identify the provenance for every edge. |
| P3 | Release review relies on laboratory metrics and selected synthetic workflow timings | Evaluate privacy-preserving field measurement and a wider usability study as separate work. | Large / medium | Agree on the collection policy and sample before reporting 75th-percentile field INP or human usability results. |

## Research applied

- Use the 320 CSS px reflow test and retain keyboard focus on scrollable controls and targets. APG guidance supports a named panel and a single tab stop in the tab list. The project keeps its 44px component target while WCAG AA has a separate minimum. [Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html) · [Tabs pattern](https://www.w3.org/WAI/ARIA/apg/patterns/tabs/) · [Target Size Minimum](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html)
- Preserve Persian-led layout and isolate embedded scientific identifiers where they meet opposite-direction text. Keep the existing type family and use the actual font waterfall to evaluate loading. [W3C bidirectional text guidance](https://www.w3.org/International/articles/inline-bidi-markup/) · [Vazirmatn](https://rastikerdar.github.io/vazirmatn/)
- OpenStax exposes chapter structure before long prose, AMBOSS offers direct retrieval across clinical articles, and Our World in Data keeps section navigation and source context close to its visualizations. These patterns support the existing domain directory and the proposed DSM contents and graph list improvements. [OpenStax Psychology](https://openstax.org/books/psychology-2e/pages/1-introduction) · [AMBOSS knowledge library](https://www.amboss.com/us/knowledge) · [Our World in Data](https://ourworldindata.org/mental-health)
- Anki keeps review actions focused and immediately communicates the learner’s next state. Psychology Atlas can apply that principle to future review feedback while retaining its current study engine. [Anki study manual](https://docs.ankiweb.net/manual/studying)
- WebKit limits the rate of native history writes. Debouncing the URL update reduces the risk during rapid typing. Lighthouse TBT remains a lab proxy and INP requires interaction data. [WebKit history implementation](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/page/History.cpp) · [Web Vitals](https://web.dev/articles/vitals)

## Verification

| Area | Classification | Evidence |
|---|---|---|
| Production build and static checks | PASS | Next.js build and TypeScript typecheck passed. The two CMS test files passed 22 checks. The assessment navigation self-check and npm audit passed. |
| Route inventory | PASS for route entry | Chromium opened all 100 Next.js page patterns and the separate Django MFA login page. The 58 CMS entries were initially audited through the public authentication gate. Protected placeholder IDs exercised guarded entry states. The published assessment detail was tested with reviewed data in the separate release harness. |
| Authenticated workflows | PASS for sampled journeys | Synthetic learners created and reopened a study-plan draft, activated a plan, generated a schedule, and completed and reopened a study session. They also saved a disorder and private note, compared disorders, rated a flashcard, completed a quiz and clinical case, opened case analytics, and exercised recovery validation. The supplemental owner sweep opened 57 of the 58 CMS patterns. Six snapshots taken during loading had no heading yet, and the queryless attestation entry timed out. Local P13 QA and hosted CI separately exercised the attestation form with a valid manifest and reviewer. |
| Layout and automated accessibility | PASS for the sampled states | 288 Chromium page and theme combinations across 320, 360, 390, 430, 768, 1024, 1280, 1440, and 1920 CSS px. The run reported zero page-width failures and no axe violations in the sampled 320px and 1440px states. At 390px, the four larger-text samples fit after the auth fix. |
| Browser Release QA | PASS | WSL Chromium on the pinned version passed 43 Brain, 91 Atlas, 12 resilience, and 156 supplemental assertions. This included empty migrated database views for Brain, Assessments, Map, and DSM. |
| CMS P14 | PASS | 135 checks, zero page errors, and a visible solid inset outline on the active CMS landmark. The final document fit at 320px with the receipt rendered. The supplemental run passed a 136th check in dark mode and captured both themes. |
| CMS publication | PASS | Local P13 publication QA passed 55 checks. It exercised MFA, independent source, scientific, and rights attestations, a separate approval, and receipt-backed publication under disposable data. |
| Focused cross-browser regressions | PASS | Eleven checks each in Playwright Chromium, Firefox, and WebKit. The suite exercised repeated parameters, history, rapid query edits, DSM contrast and keyboard pagination, study-plan persistence, visible sticky tabs, and password reveal with 200% root text size. |
| DSM database budget | PASS | The existing PostgreSQL test executed the study-kit endpoint and asserted exactly three queries. The earlier 441-query measurement is historical. |
| Physical devices and assistive technologies | NOT TESTED | The browsers used desktop engines and emulated viewport sizes. The 200% text scenario changed root text size. Screen-reader output, password-manager extensions, and physical-device input still require manual coverage. |
| Field Core Web Vitals | NOT TESTED | Lighthouse measured navigation in a local lab. It produced no field INP or 75th-percentile traffic metrics. |

The PostgreSQL run used a disposable PostgreSQL 17 copy transferred from a read-only snapshot. Transfer verification checked 201 tables and 369 foreign keys. Browser write scenarios used synthetic users. The existing CI-compatible suites used separate disposable SQLite fixtures. Scope checks on the current index used Codebase Memory for the header, tab, and pagination consumers, followed by source inspection and browser verification. Playwright MCP, the repository Playwright harnesses, axe-core, Lighthouse traces, Context7, GitHub review threads and CI artifacts, and two independent review passes supplied the remaining evidence.

To reproduce the focused suite, make Playwright 1.64.0 available to Node and point both origins at a disposable runtime with published DSM and chronology fixtures. The API origin includes the API prefix. The suite creates synthetic learner records.

```powershell
$env:UI_QA_DISPOSABLE = "1"
$env:UI_QA_ORIGIN = "http://127.0.0.1:3223"
$env:UI_QA_API_ORIGIN = "http://127.0.0.1:8323/api"
$env:UI_QA_BROWSER = "chromium"
node scripts/frontend_ui_regression.cjs
```

## Laboratory performance

Lighthouse 12.8.2 measured a cold home navigation on the same local dataset and browser before and after the changes. Desktop and mobile both used simulated throttling. Small timing differences can reflect lab variance.

| Metric | Desktop before | Desktop after | Mobile before | Mobile after |
|---|---:|---:|---:|---:|
| Lighthouse performance | 100 | 100 | 92 | 96 |
| CLS | 0.000 | 0.000 | 0.000 | 0.000 |
| LCP | 696 ms | 655 ms | 3,087 ms | 2,765 ms |
| TBT | 22 ms | 0 ms | 155 ms | 85 ms |
| JavaScript transfer | 171,178 B | 171,275 B | 156,198 B | 156,295 B |
| Total transfer | 358,446 B | 308,383 B | 324,738 B | 276,002 B |

Both post-change navigations requested Vazirmatn and skipped the 49,011-byte early Inter request. Desktop LCP and both CLS measurements met the targets. Throttled mobile LCP remained 265 ms above 2.5 seconds. The mobile Brain list sample went from 60 text nodes below 12px to zero. The redesigned disorders directory remained paginated and far shorter than the historical 63,969px list. The local snapshot had a different corpus and viewport, so those directory heights are contextual evidence.

## Review scores

These are engineering review scores for the recorded sample. They are separate from Lighthouse and from human usability research.

| Area | Maximum | Before | After | Evidence used |
|---|---:|---:|---:|---|
| Visual consistency and Persian readability | 20 | 16 | 18 | Existing identity and typography, Persian category labels, brain metadata, reading samples |
| Navigation and task recovery | 20 | 14 | 18 | Sticky headers, shareable DSM filters, safe study return, account recovery form |
| Accessibility | 20 | 12 | 17 | Keyboard focus, tab semantics, contrast, scoped axe results, enlarged text |
| Responsive layout | 20 | 16 | 19 | Nine widths, both themes, CMS receipt, login enlarged-text reflow |
| Performance and interaction reliability | 20 | 15 | 16 | Stable CLS, lower transfer and TBT, mobile LCP above target |
| **Total** | **100** | **73** | **88** | Local production-build evidence |

[Rendered mobile Concepts screenshot](../images/concepts-mobile.png)
