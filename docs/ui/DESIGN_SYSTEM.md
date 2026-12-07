# Psychology Atlas — Design System Specification (v1.2.0)

## 1. Product Aesthetic Exploration & Decision (Phase 3)

Before defining tokens, three distinct directions were evaluated against Psychology Atlas's core domain requirements (serious Persian + bilingual scientific reference, active spaced-repetition study workspace, and fail-closed editorial CMS):

| Dimension | Direction A: Warm Scientific Editorial + Knowledge Atlas *(Selected)* | Direction B: Clinical Monograph Daylight Swiss | Direction C: Focus Dark Academic Slate |
| :--- | :--- | :--- | :--- |
| **Visual Personality** | Calm, scholarly paper reading canvas (`#F7F5F0`) with deep mineral teal (`#0F5E56`) & archival indigo (`#4338CA`) accents; optional **Deep Mineral Ink** dark mode (`#0D151B`). | Stark clinical white (`#FFFFFF`), high-key Swiss hairlines, monochrome ink + medical blue. | Single dark canvas (`#0D151B`) inspired by code/research IDEs (Linear/Obsidian). |
| **Strengths** | Dual-mode ergonomics (long-form paper reading by day, eye-comfortable deep ink at night), warm human psychology cadence, clear scientific gravity without hospital coldness. | Maximum sterile clarity for quick diagnostic lookups. | Familiar to existing power users of v1.1.0; strong graph contrast. |
| **Weaknesses / Trade-offs** | Slightly higher design-token discipline required so graphs, callouts, and CMS tables maintain equal polish in both themes. | Fatiguing for long evening study sessions; overly sterile for historical psychology/theories. | Fatiguing in daylight reading; lacks paper editorial warmth; already shown weak in v1.1.0 daylight legibility. |
| **Fit Verdict** | **Best overall fit** across Reference Atlas, Guided Study, Interactive Brain/Knowledge Graph, and Admin CMS. | Too cold for holistic learning platform. | Too harsh for primary long-form reading. |

---

## 2. Architecture: Three-Layer Token System

Tokens follow a strict three-layer cascade inside `frontend/styles/tokens.css`, switched via `[data-theme="light"]` (default) and `[data-theme="dark"]`, hydrated pre-paint in `frontend/app/layout.tsx` to eliminate theme flicker:

1. **Layer 1 — Primitive Tokens (`--raw-*`):** Pure calibrated color scales (Parchment neutrals, Mineral Slate neutrals, Mineral Teal accent scale, Archival Indigo secondary scale, Semantic Ochre/Crimson/Emerald scales) and typography/space geometry primitives.
2. **Layer 2 — Semantic Tokens (`--bg`, `--surface`, `--text`, `--accent`, etc.):** Purpose-bound meanings that remap automatically per theme (`[data-theme="light"]` / `[data-theme="dark"]`). Components MUST consume semantic or component tokens, never raw hex literals.
3. **Layer 3 — Component Tokens (`--nav-height`, `--card-padding`, `--control-min-h`, `--measure-prose`, etc.):** Scoped sizing, radii, borders, shadows, and interactive states.

---

## 3. Verified Color Palette & WCAG 2.2 AA/AAA Contrast Matrix

Every foreground/surface pairing is computationally verified (`>= 4.5:1` for body text, `>= 3.0:1` for UI controls/borders):

### Light Mode — Warm Parchment Reading (`[data-theme="light"]`, default)
| Token | Value | Purpose | Verified Contrast vs Surface / Canvas |
| :--- | :--- | :--- | :--- |
| `--bg` | `#F7F5F0` | Primary warm parchment canvas | Base canvas |
| `--surface` | `#FFFFFF` | Elevated reading & card surface | Base card surface |
| `--surface-alt` | `#EFECE4` | Subtle tinted section / metadata band | Secondary container |
| `--text` | `#172126` | Primary charcoal ink body & headings | **`16.38:1`** (surface) / **`15.03:1`** (bg) |
| `--text-secondary` | `#3D4C54` | Lead paragraphs, table descriptions | **`8.90:1`** (surface) / **`8.17:1`** (bg) |
| `--text-muted` | `#51616A` | Metadata, breadcrumbs, citations | **`6.43:1`** (surface) / **`5.90:1`** (bg) |
| `--accent` | `#0F5E56` | Primary mineral teal CTA & active states | **`7.62:1`** (surface) / **`6.99:1`** (bg) |
| `--accent-contrast` | `#FFFFFF` | Text/icon on `--accent` fill | **`7.62:1`** on `#0F5E56` |
| `--accent-secondary` | `#4338CA` | Cross-domain taxonomy / graph highlight | **`7.90:1`** (surface) / **`7.25:1`** (bg) |
| `--warning-ink` | `#854D0E` | Clinical scope / draft notice text | **`6.85:1`** (surface) / **`6.29:1`** (bg) |
| `--danger-ink` | `#B91C1C` | Destructive actions & validation errors | **`6.47:1`** (surface) / **`5.94:1`** (bg) |
| `--border` | `#CBD5D9` | Structural hairlines & card outlines | `1.49:1` subtle container framing |
| `--border-control` | `#72828A` | Form inputs, checkboxes, switch tracks | **`3.98:1`** (surface) / **`3.65:1`** (bg) (>= 3:1 AA) |

### Dark Mode — Calm Mineral Ink (`[data-theme="dark"]`)
| Token | Value | Purpose | Verified Contrast vs Surface / Canvas |
| :--- | :--- | :--- | :--- |
| `--bg` | `#0D151B` | Deep mineral night canvas (no pure `#000` halation) | Base canvas |
| `--surface` | `#131F28` | Card & reading panel surface | Base card surface |
| `--surface-alt` | `#1A2934` | Interactive pill / sidebar / table header band | Secondary container |
| `--text` | `#EDF3F1` | Soft off-white foreground (prevents glare) | **`14.90:1`** (surface) / **`16.39:1`** (bg) |
| `--text-secondary` | `#C4D1D6` | Supporting prose & bilingual labels | **`10.71:1`** (surface) / **`11.79:1`** (bg) |
| `--text-muted` | `#9AAAB0` | Metadata, dates, secondary labels | **`6.98:1`** (surface) / **`7.67:1`** (bg) |
| `--accent` | `#5ED1B7` | Calm seafoam teal active highlight | **`8.99:1`** (surface) / **`9.89:1`** (bg) |
| `--accent-contrast` | `#091714` | Dark ink inside `--accent` buttons | **`9.86:1`** on `#5ED1B7` |
| `--accent-secondary` | `#A5B4FC` | Soft archival indigo graph/tag ink | **`8.40:1`** (surface) / **`9.24:1`** (bg) |
| `--warning-ink` | `#FBBF24` | Amber review & educational disclaimers | **`10.03:1`** (surface) / **`11.03:1`** (bg) |
| `--danger-ink` | `#FDA4AF` | High-clarity dark-mode alerts | **`8.85:1`** (surface) / **`9.74:1`** (bg) |
| `--border` | `#2C3E4A` | Structural panel borders | `1.51:1` tonal separation |
| `--border-control` | `#5B7180` | Input boundaries, switches, buttons | **`3.28:1`** (surface) / **`3.61:1`** (bg) (>= 3:1 AA) |

---

## 4. Bilingual RTL Typography & Fluid Scale

- **Self-Hosted Open Fonts (`frontend/app/fonts/`):**
  - **Persian Primary:** `Vazirmatn Variable` (SIL OFL 1.1, WOFF2 variable weights `100–900`, loaded via `next/font/local` with zero external CDN requests — preserves `font-src 'self' data:` CSP).
  - **English / Scientific Code / Diagnostic Keys:** `Inter Variable` (SIL OFL 1.1, WOFF2 variable weights `100–900`, `unicode-range` scoped cleanly via `@font-face` / `next/font/local` variables `--font-persian` and `--font-latin`).
  - **Monospace Tokens / Clinical Codes:** `"JetBrains Mono", ui-monospace, SFMono-Regular, Consolas, monospace` inside `<bdi dir="ltr">` with `font-variant-numeric: tabular-nums`.
- **Minimum Font Floor:** Global hard minimum of **`0.75rem` (`12px`)** across all tags, captions, badges, tables, and hints — eliminating all `10px–11px` illegible Persian micro-text found in v1.1.0.
- **Line Height & Measure:**
  - Persian prose: `line-height: 1.78` (`var(--leading-prose)`), `letter-spacing: 0` (mandatory for connected Arabic/Persian glyphs), `max-inline-size: 66ch` (`var(--measure-prose)`).
  - Display headings: `H1` standardized cleanly to `clamp(1.75rem, 1.35rem + 1.45vw, 2.5rem)` (`28px–40px`, `line-height: 1.32`); `H2` `clamp(1.375rem, 1.18rem + 0.7vw, 1.75rem)`; `H3` `1.2rem`; Body `1rem` (`16px`) / Long-form Reader `1.0625rem` (`17px`).

---

## 5. Layout, Spacing, Logical RTL & Target Sizing

- **Spatial Rhythm:** `4px` base grid (`4, 8, 12, 16, 24, 32, 48, 64px`), container width `--shell-max: 1240px` (`--shell-gutter: clamp(1rem, 3vw, 2rem)`).
- **Strict Logical CSS Properties:** Use `margin-inline-start`, `padding-inline`, `border-inline-start`, `inset-inline-end` instead of left/right physical overrides; wrap English terms, ICD/DSM codes, URLs, and emails in `<bdi dir="ltr">`.
- **WCAG 2.2 AA Touch Targets (`2.5.8`):** Minimum **`44px` (`2.75rem`)** block height / tap area for primary nav controls, theme toggle, action buttons, mobile drawer triggers, form inputs, pagination buttons, and segmented filter tabs (`40px` desktop dense CMS action bar exception only when `4px` clearance gap holds, targeting `44px` wherever possible).
- **Focus Visibility (`2.4.11`):** High-contrast double focus ring `outline: 2px solid var(--focus-ring); outline-offset: 2px` on `:focus-visible`, with `scroll-padding-top: 84px` so sticky headers never obscure focused anchors.

---

## 6. Interactive & Domain Component Conventions

1. **Contextual Navigation vs Chrome Bloat:** Replace the dense `12`-link static `.site-subnav` bar with a clean single-row Top Bar (`Brand SVG Mark + Grouped Domains Menu + Study/Personal Links + Inline Global Search + Theme Toggle + Account`) plus clean **Contextual Breadcrumbs** and optional sibling pills on detail routes.
2. **Directory Pagination & Scannability:** Directories exceeding 24 records provide responsive pagination (24 items/page desktop default, URL-synced or stateful with accessible `صفحهٔ قبل / صفحهٔ بعد`) + optional compact vs grid density switch, taming `14k–30k px` endless pages.
3. **Reader Mode & Study Margin Separation:** Long-form disorder/concept/DSM/therapy pages isolate educational text inside a comfortable `66ch` primary column flanked on desktop by a sticky TOC / classification summary & clean action controls (`ذخیره موضوع`, `یادداشت شخصی`, source/rights attribution card, and neutral non-clinical disclaimer).
4. **CLS-Free Progressive Hydration:** `<HomeStudyEntry />` and client-fetched badges render fixed-geometry subtle skeletons before hydration so Hero headings and primary cards remain stationary (`CLS < 0.05`).
5. **Playwright E2E Selector Contract:** All structural/test hooks used by `scripts/release_browser_qa.cjs`, `scripts/atlas_browser_checks.js`, `scripts/brain_browser_checks.js`, and `scripts/cms_*_browser_qa.cjs` (e.g., `.site-nav`, `.site-menu`, `.site-atlas-menu`, `.site-drawer`, `.site-drawer-body`, `.cms-sidebar`, `.cms-table`, `.assessment-card`, `.brain-detail-header`, `.brain-hierarchy`, `.relation-filter-row`, `.map-list-node`, exact Persian `<label>` / button texts) are explicitly preserved across redesigned wrappers.
