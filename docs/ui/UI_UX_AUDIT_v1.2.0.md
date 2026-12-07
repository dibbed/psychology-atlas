# Psychology Atlas — Evidence-Based UI/UX & Performance Baseline Audit (v1.1.0 -> v1.2.0)

**Audited Baseline:** `v1.1.0` (`main` at `ddae70825560bc35459a2b7822db91dda82a64e9`, PostgreSQL 17 runtime)  
**Methodology:** Live Chromium browser automation across `34` representative routes at Desktop (`1440×900`), Tablet (`768×1024`), and Mobile (`390×844`) viewports, Chrome DevTools MCP (`lighthouse_audit` Desktop & Mobile, `performance_start_trace` + `CLSCulprits`), and full visual PNG inspection.

---

## Executive Summary

Psychology Atlas v1.1.0 has strong technical foundations (PostgreSQL 17 integrity, clean HTML landmark semantics, zero horizontal viewport overflow across audited routes, `100/100` Lighthouse Accessibility, Best Practices, and SEO on `/`). However, visual inspection and runtime telemetry expose **critical experiential, typographic, layout-stability, and information-architecture weaknesses** that keep the product from feeling like an authoritative, comfortable Persian/bilingual scientific learning platform:

1. **Severe Cumulative Layout Shift on `/` (`0.884` Desktop Lighthouse, `0.62` Chrome Trace, `0.156` Mobile Lighthouse):** Client-hydrated `<HomeStudyEntry />` mounts above primary page content after hydration, pushing homepage pathways downward almost an entire viewport height (`CLSCulprits` at `381ms`).
2. **Typography & Persian Legibility Gaps:** Zero webfont self-hosting (`"Segoe UI", Tahoma, Arial, sans-serif` OS fallback only) combined with pervasive sub-`12px` Persian text across directories (`/psychologists`: `794` small-text nodes, `/theories`: `553`, `/timeline`: `433`, `/concepts`: `345`, `/dsm`: `302`, `/therapies`: `247`), plus inconsistent `H1` sizing (`70px` on DSM detail vs `42px` on Disorders/Concepts vs `54px` on DSM list vs `34px` on CMS).
3. **Unbounded Monolithic Scroll Pages & Uncomfortable Prose Measure:** Index directories load all records into tall vertical pages (`/disorders`: `29,991px` Desktop / `63,969px` Mobile; `/psychologists`: `14,879px`; `/timeline`: `14,155px`; `/concepts`: `11,636px`), while article paragraphs stretch `1,198–1,280px` wide (roughly `2×` optimal reading width).
4. **Dark-Only Experience & Excessive Top Chrome Stacking:** Only a dark theme exists (`#0c131a`), with heavy multi-bar top stacking (`Header` + 12-item `11px` subnav + action strip + 11-tab strip) and abrupt horizontal mobile tab clipping.
5. **Visual & Functional Gaps in Key Workspaces:** `/compare` concatenates English term + Persian category inline without spacing and slices row 5 mid-line inside an internal scroll box; `/admin-console` stacks 9 full-width banners (`3,328px` height), expands ~480px of mobile sidebar links above page content on `390px` screens, and leaves untranslated English `"جدیدترین anchor"` in CMS sort filters; `/login` sits mostly blank inside a `1440×900` dark split void; `/dashboard` and `/study` duplicate overlapping widgets.

---

## Quantitative Baseline Metrics (Selected Live Routes)

| Area | Route | Desktop Height | Desktop `h1` | Nodes `< 12px` | Controls `< 44px` | Max Paragraph Width | Key Finding |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| Home | `/` | `1,656px` | `57.6px` | `9` | `12` | `889px` | Lighthouse CLS `0.884` (`score 0.03`), static map box |
| Disorders List | `/disorders` | `29,991px` | `42px` | `69` | `12` | `621px` | Unbounded ~30k px scroll (64k px on mobile) |
| Disorder Detail | `/disorders/acute-stress-disorder` | `1,170px` | `42px` | `18` | `12` | `587px` | 4 stacked header/tab bars; mobile tabs clip left |
| Concepts List | `/concepts` | `11,636px` | `42px` | `345` | `12` | `621px` | Unbounded scroll; 345 sub-12px labels |
| Therapies List | `/therapies` | `5,064px` | `42px` | `247` | `12` | `1,280px` | Full-width prose, 247 micro-labels |
| DSM List | `/dsm` | `9,222px` | `54px` | `302` | `12` | `1,278px` | Oversized 54px list H1, 302 micro-labels |
| DSM Detail | `/dsm/DSM5TR-FA-M0001` | `4,122px` | `70px` | `42` | `12` | `1,280px` | Inconsistent `70px` H1; 1,280px prose width |
| Brain Atlas | `/brain` | `2,841px` | `42px` | `77` | `12` | `1,280px` | Needs hierarchy overview & visual diagramming |
| Psychologists | `/psychologists` | `14,879px` | `42px` | `794` | `12` | `1,280px` | Highest micro-text count (`794` nodes < 12px) |
| Theories | `/theories` | `9,432px` | `42px` | `553` | `12` | `1,280px` | Unbounded scroll; 553 sub-12px nodes |
| Timeline | `/timeline` | `14,155px` | `42px` | `433` | `12` | `1,280px` | Needs scannable era grouping & pagination |
| Knowledge Map | `/map` | `2,632px` | `42px` | `108` | `12` | `621px` | Asymmetric stat cells; card subtitle clipping |
| Compare | `/compare` | `1,139px` | `42px` | `17` | `12` | `1,234px` | Adjacent spans run together; row 5 clipped |
| Login | `/login` | `900px` | `32px` | `4` | `12` | `434px` | Bare form left on large empty dark viewport |
| Dashboard | `/dashboard` | `1,834px` | `42px` | `14` | `12` | `1,198px` | Heavy widget duplication with `/study` |
| Study Hub | `/study` | `3,335px` | `42px` | `26` | `12` | `1,234px` | Overlong stacked cards; wide body prose |
| Flashcards | `/flashcards` | `1,018px` | `42px` | `11` | `12` | `621px` | Solid card focus, small nav/chip targets |
| Admin CMS | `/admin-console` | `3,328px` | `34px` | `8` | `3` | `1,102px` | 9 full-width stacked banners; tall mobile nav |
| CMS Content | `/admin-console/content/category` | `3,314px` | `34px` | `36` | `3` | `297px` | Raw English `"جدیدترین anchor"`; 480px mobile nav |
| Two-Factor | `/account/two_factor/` | `900px` | `32px` | `0` | `0` | `608px` | Clean baseline; needs shared design tokens |

---

## Prioritized Issue & Remediation Matrix

| Severity | Issue | Affected Scope | Root Cause | Planned Fix in v1.2.0 |
| :--- | :--- | :--- | :--- | :--- |
| **P0** | Homepage CLS (`0.884` LH / `0.62` Trace) | `/` | Client-fetched `<HomeStudyEntry />` inserts block above fold post-hydration | Reserve explicit minimum layout geometry + subtle skeleton placeholder; stabilize top hero grid |
| **P0** | Mobile CMS Nav pushes content ~480px down | `/admin-console/*` | `.cms-sidebar` renders full expanded pill grid inline on `< 960px` | Collapsible mobile drawer/summary toggle for CMS navigation |
| **P1** | Sub-`12px` Persian text across directories | All domains (`9–794` nodes/page) | `11px`/`10px` CSS rules in `globals.css`, `redesign.css`, `cms.css` + system fonts | Enforce `>= 12px` (`0.75rem`) minimum floor globally + self-hosted `Vazirmatn` + `Inter` variable fonts |
| **P1** | `14k–30k px` unbounded index pages | `/disorders`, `/concepts`, `/psychologists`, `/timeline`, `/theories`, `/dsm` | All cards rendered in one SSR/CSR pass with zero windowing/pagination | Clean client-side & URL-synced pagination + compact index view toggle + sticky filter bar |
| **P1** | Touch targets `< 44px` in headers & pills | All routes (`3–12` controls/page) | Nav links, subnav items, menu summary buttons at `34–40px` | Raise primary/header/filter hit targets to `>= 44px` (`min-height: 44px`) per WCAG 2.2 AA `2.5.8` |
| **P1** | No Daylight / Light Reading theme | Whole platform | Hardcoded `#0c131a` palette & scattered component hex overrides | Three-layer CSS token architecture with **Warm Parchment Light (default)** + **Calm Mineral Dark** switcher |
| **P1** | `/compare` inline string crash & vertical clipping | `/compare` | Inline flex/span adjacency + fixed-height inner scroller slicing row 5 | Block metadata separation (`bdi` + chip), clean card grid pagination/expansion |
| **P2** | Inconsistent `H1` scale (`32px–70px`) & `1,280px` wide prose | DSM, Therapies, Assessments, Psychologists, Dashboard | Uncentralized CSS typography declarations | Unified fluid `clamp()` type scale + `66ch` reading container measure |
| **P2** | Raw English leak (`"جدیدترین anchor"`) & stacked CMS dashboard | `/admin-console/*` | Unlocalized select label & 1-col CMS overview stack | Persianize CMS strings cleanly; multi-column operational grid |
| **P2** | Empty split layout on `/login` & duplicated `/dashboard` vs `/study` | Auth & Learner pages | Unstructured dark form card; redundant widget blocks | Balanced 2-column Auth showcase (editorial intro + form card); clear separation between Overview (`/dashboard`) & Daily Practice (`/study`) |
| **P2** | Top chrome overload (4 bars on detail routes) | Domain detail pages | Permanent 12-item `.site-subnav` + action strip + tabs | Replace 12-item noisy subnav with contextual Breadcrumb + domain switcher, sticky scrollable tabs with gradient edge cue |
| **P3** | Backend `/api/dsm/study-kit/` query explosion (`~441` SQL queries) | DSM detail / study kit | N+1 ORM queries when serializing children/links | `select_related` / `prefetch_related` optimization with query-budget regression test |
