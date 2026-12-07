# Psychology Atlas v1.2.0

This source-code release improves the Persian-first reading, search, study, and editorial experience. It builds on the PostgreSQL 17 runtime from v1.1.0 and the scientific governance controls from v1.0.0.

## What changed

- The atlas and CMS share warm light and dark themes. Vazirmatn is preloaded for Persian text, and Inter loads when Latin text needs it. Theme initialization follows the saved preference or the system setting.
- The homepage, scientific directories, article navigation, and forms were refined for narrow screens. Brain metadata uses the small-text token, and the Concepts statistics reflow with Persian labels.
- Global search and DSM handle repeated query parameters. DSM restores search, filters, and its 24-record page from the URL, keeps pagination focus, and shows an explicit empty state when a public corpus is unavailable.
- Chronology tabs support RTL arrow keys, Home, and End. Sticky tabs account for the full header, and the focused tab scrolls into view. Public and CMS skip-link targets retain visible focus.
- Sign-in preserves the requested study-plan page. The login and registration password controls keep their reserved space, including when root text size is increased to 200%.
- The CMS operations receipt fits at 320 CSS px in RTL. The regression checks the receipt text and the visible inset outline on the focused landmark.
- The DSM study-kit endpoint uses a three-query budget in its PostgreSQL regression. The earlier profiling baseline recorded 441 queries.

## Verification and limitations

- Local production-build checks covered all 100 Next.js route entries, 288 representative viewport and theme combinations, and 11 focused tests per browser engine in Chromium, Firefox, and WebKit. Authenticated checks covered representative learner and CMS journeys using disposable databases.
- The 320px receipt passed the affected CMS suite. The historical hosted failure reported 323px. Local reproduction found the underlying intrinsic sizing issue with different measured widths.
- In paired local Lighthouse runs, homepage CLS was 0 on both profiles. Simulated mobile LCP improved from 3,087 ms to 2,765 ms and remained above the 2.5-second target. Desktop LCP was 655 ms after the changes. Field INP, physical-device behavior, and assistive-technology output remain unverified.
- See the [frontend QA report](ui/FRONTEND_QA_v1.2.0.md) for the audit, browser scopes, results, and remaining limitations.

## Compatibility and release scope

- PostgreSQL 17 remains the primary database. The schema remains at `0087_w14_privacy_erase_retention`. The update requires no database migration.
- Authentication, MFA, content rights, privacy controls, and publication permissions retain their existing boundaries. The previous release tags remain available.
- This is a source-code milestone for an educational platform. Production deployment, scientific and legal approval, and publication of governed data remain subject to the existing external gates.
