# Spec: the design of both frontends

Status: approved by Savya, 2026-12-23 (the prompt of the redesign). Decisions and measurements: `docs/decision-log.md`, "The redesign".
Source: PRD section 1, `docs/specs/web-pages.md` (what the pages show), `docs/specs/launch.md` 7.2 (the showcase).
The tokens are in `web/app/globals.css`; this file says what they are for. A value that is not here is not in the design.

## 1. The idea: microfilm and a lens

Before EDGAR went online, people read filings on microfiche: deep blue film with hundreds of tiny pages, read through a lens.

- **Film** is the mass of filings. It is shown in three places only: the showcase's hero, the share image, a strip in the showcase's footer.
- **The lens** is what we do: it lands on one line, and that line becomes bright and readable. In the pages it is the receipt (section 8).
- **Paper** is the source. What comes word for word from a filing is set in the serif. What we say ourselves is set in the sans.

The visitor holds a few US stocks and does not trust AI stock tools. In ten seconds they must see: here I can check every number myself.

## 2. Colour

| Token | Light | Dark | Use |
|---|---|---|---|
| `bg` | `#FFFFFF` | `#0C0E17` | the page |
| `band` | `#F5F6F9` | `#121523` | alternate sections, table headers |
| `ink` | `#10131F` | `#ECEEF6` | text and numbers |
| `ink-2` | `#4A5064` | `#A9AFC4` | secondary text |
| `ink-3` | `#676D82` | `#858BA3` | labels and captions; not on the soft fills |
| `line` | `#DFE2EA` | `#262B3D` | hairlines; decoration only |
| `control` | `#7F859C` | `#646B86` | the edge of a control: 3.4:1 or more on `bg` and `band` |
| `film` | `#2A3FB8` | `#93A3FF` | the only accent: links, focus, selection, the newest period, the primary button |
| `film-soft` | `#E9ECFB` | `#1B2350` | the marked value, selected rows |
| `on-film` | `#FFFFFF` | `#0C0E17` | text on `film` |
| `note`, `note-soft` | `#8A5200`, `#FFF1D6` | `#F0B45A`, `#33240B` | derived, restated, known gaps |
| `negative` | `#B3261E` | `#FF8A80` | negative values and errors only |
| `mute` | `#8A90A5` | `#5F6680` | the older periods of a chart: 3:1 or more on `bg` |
| `film-deep`, `film-lit` | `#1A2578`, `#2A3FB8` | `#080A14`, `#141B45` | the microfilm; text on it is white and `#C3CBFF` |
| `mark` | `#2A3FB8` | the same | the tile of the mark |

- A test calculates the contrast of every pair of text and ground in both themes (`web/tests/unit/design.test.ts`): 4.5:1 for text, 3:1 for
  the edge of a control and for bars.
- **No green for "up" and no red for "down".** A higher number is not always good, and colouring it is an opinion.
- No hex values in components. The names of shadcn/ui (`background`, `primary`, `border`, ...) are mapped to these tokens.

## 3. Type

| Face | For | File |
|---|---|---|
| Instrument Sans, 400 to 700 | everything we say: headlines, interface, numbers | `web/lib/fonts/sans.ts` |
| Source Serif 4 | only text taken from a filing | `web/lib/fonts/serif.ts`, imported and preloaded only where it is used |
| the system's monospace | accession numbers, XBRL concepts, commands | none |

Both are Latin subsets under the OFL, taken from the packages `@fontsource-variable/instrument-sans` 5.3.1 and
`@fontsource-variable/source-serif-4` 5.3.2, with their licences beside them. The digits of Instrument Sans have different widths: every number
in a table, a receipt or on an axis is `tabular-nums`.

| Class | Size | For |
|---|---|---|
| `text-hero` | `clamp(2.75rem, 7vw, 6rem)`, 0.95, -0.035em, weight 600 | the headline of the showcase |
| `text-section` | `clamp(2rem, 4vw, 3.25rem)` | the headlines of its sections |
| `text-title` | 32 px | the title of a page |
| `text-figure` | 28 px | the newest value of a chart |
| `text-heading` | 20 px | a heading inside a page |
| `text-lead`, `text-filing` | 18 px; filing text at 1.65 and at most 68 characters wide | an opening sentence; the text of a filing |
| `text-base` | 16 px at 1.55 | body |
| `text-sm` | 14 px | interface and tables |
| `text-caption` | 13 px | captions |
| `text-micro` | 12 px | the smallest there is: marks and units |

No small capitals above headlines and no numbered sections. Headlines have balanced lines.

## 4. Shape, space, depth

- Radius: `control` 6 px, `panel` 10 px, `window` 16 px (the product window). Bars and pages of film have square corners.
- Depth is hairlines. The one shadow, `shadow-float`, is for what really floats: the receipt, the palette, the product window.
- Tables and text sit on the page, not in cards.
- Widths: the app 1200 px (`max-w-app`), the showcase 1240 px (`max-w-show`), long text 680 px (`max-w-text`).
- Targets are at least 24 px, and the main ones 44 px on a touch screen (`pointer-coarse:`).

## 5. Motion

120, 200 and 400 ms with `cubic-bezier(0.2, 0.8, 0.2, 1)` (`ease-lens`), on `transform` and `opacity` only, except where a chart draws its line.
One orchestrated moment: the lens in the hero. Nothing fades in on scroll and nothing takes over scrolling. With `prefers-reduced-motion`
everything is there at once. Content is visible without JavaScript and before any animation has run.

## 6. Themes

The page follows the system until the visitor chooses. A choice is `data-theme` on `<html>` and stays in this browser's storage; a small script in
`<head>` sets it before the first paint. Switching back to the system's own theme deletes the choice, so the page follows the system again and no
third button is needed. Each colour is written once, as `light-dark(light, dark)`.

## 7. The mark

An aperture over a few lines of text, one of them bright; the two dim ones run out of the frame. Drawn on a grid of 16, so its lines are sharp in
a browser tab. The tile keeps its blue in both themes, because the one bright line must be the white one. `web/components/mark.tsx`, and the same
drawing as `icon.svg` in both apps.
