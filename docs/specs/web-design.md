# Spec: the design of both frontends

Status: approved by Savya, 2026-12-23, in two prompts: the redesign, and then its rebuild with the structure and motion of <https://tessera.atharv.site/>.
Decisions and measurements: `docs/decision-log.md`, "The redesign" and "The rebuild".
Source: PRD section 1, `docs/specs/web-pages.md` (what the pages show), `docs/specs/launch.md` 7.2 (the showcase).
The tokens are in `web/app/globals.css`; this file says what they are for. A value that is not here is not in the design.

## 1. The idea: microfilm and a lens

Before EDGAR went online, people read filings on microfiche: deep blue film with hundreds of tiny pages, read through a lens.

- **Film** is the mass of filings. It is shown in two places only: the showcase's hero and the share image.
- **The lens** is what we do: it lands on one line, and that line becomes bright and readable. In the pages it is the receipt (section 8).
- **Paper** is the source. What comes word for word from a filing is set in the serif. What we say ourselves is set in the sans.

**What is ours and what is not.** The order of the sections, their proportions, the pace and the way things follow the scroll are learned from the running
site of Tessera, and written again in our own code. Its code, pictures, drawings, mascot, name and sentences are not used and not redrawn.

The visitor holds a few US stocks and does not trust AI stock tools. In ten seconds they must see: here I can check every number myself.

## 2. Colour

| Token | Light | Dark | Use |
|---|---|---|---|
| `bg` | `#FFFFFF` | `#0C0E17` | the page |
| `band` | `#FAFAFA` | `#121523` | alternate sections, the sidebar, table headers |
| `card` | `#FFFFFF` | `#151929` | what lies on the page or a band: a card, a window |
| `well` | `#F4F5F7` | `#1E2338` | a box inside a card |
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
| Cal Sans, one weight | headlines, titles of pages, a number that stands alone in large type | `web/lib/fonts/sans.ts` (`font-display`) |
| Figtree, 300 to 900 | everything else that we say | the same (`font-sans`) |
| Source Serif 4 | only text taken from a filing | `web/lib/fonts/serif.ts`, imported and preloaded only where it is used |
| the system's monospace | accession numbers, XBRL concepts, commands | none |

All are Latin subsets under the OFL, taken from the packages `@fontsource/cal-sans` 5.3.1, `@fontsource-variable/figtree` 5.3.1 and
`@fontsource-variable/source-serif-4` 5.3.2, with their licences beside them. The digits of both sans faces have different widths: every number
in a table, a receipt or on an axis is `tabular-nums` (both files have them).

| Class | Size | For |
|---|---|---|
| `text-hero` | `clamp(2rem, min(7.5cqw, 11svh), 6.25rem)`, 0.93 | the headline of the showcase |
| `text-section` | `clamp(2rem, 4.4vw, 3.5rem)`, 1.02 | the headlines of its sections, usually in two short lines |
| `text-title` | 28 px | the title of a page |
| `text-figure` | 30 px | the newest value of a chart, a number in a strip |
| `text-heading` | 20 px | a heading inside a page |
| `text-lead` | 17 px at 1.4 | the sentence under a headline, at most 60 characters wide |
| `text-filing` | 18 px at 1.65, at most 68 characters wide | the text of a filing |
| `text-base` | 16 px at 1.5 | body |
| `text-sm` | 14 px | interface and tables |
| `text-caption` | 13 px | captions |
| `text-micro` | 12 px | the smallest there is: marks and units |

No small capitals above headlines and no numbered sections. Headlines have balanced lines.

## 4. Shape, space, depth

- Radius: `window` 14 px (windows and cards), `panel` 10 px (boxes inside them, panels of the app, buttons and fields), `control` 6 px (small things). Bars
  have square corners.
- Depth is hairlines, and soft layers only under what floats: `shadow-card` (a card on a ground of its own), `shadow-window` (a window, with a ring as its
  edge), `shadow-float` (the receipt and the palette, which have an edge).
- Widths: the app's content at most 1320 px (`max-w-app`), long text 680 px (`max-w-text`). A section of the showcase takes the whole width up to
  1920 px (`max-w-show`), with 20, 40 and 64 px at its sides.
- The sizes of text, the radii and the unit of all distances are variables of the page. A part that is drawn to scale gives them other values, and all
  classes in it follow.
- Targets are at least 24 px, and the main ones 44 px on a touch screen (`pointer-coarse:`). What is drawn stays small: around a link that stands alone
  (`ALONE`) or in a table (`ROOMY`, both in `web/components/text-link.tsx`) the space counts too. The one exception are points of a comparison that
  lie close together: their place is the information, and the table has the same links.
- In a window lower than 480 px (`low:`) the bar and the tabs scroll away. That is a phone held sideways, and a laptop at 200% zoom or more: at 400%
  (320 × 256) at least 57% of the window is for the content, and a receipt that is higher than the window scrolls.

## 5. Motion

| Curve | For |
|---|---|
| `ease-lens`, `cubic-bezier(0.22, 1, 0.36, 1)` | what moves: 300 ms, small things 200 to 250 ms |
| `ease-pop`, `cubic-bezier(0.34, 1.56, 0.64, 1)`, 500 ms | what arrives in a drawing |
| `ease-rise`, `cubic-bezier(0.34, 1.4, 0.64, 1)`, 900 ms | what rises from behind a window |
| the default, `cubic-bezier(0.4, 0, 0.2, 1)`, 150 ms | a change of colour |

- Only `transform`, `opacity`, `clip-path` and `stroke-dashoffset` move.
- **What follows the scroll follows it directly,** one pixel for one pixel, without smoothing. The page itself scrolls as always; nothing takes it over.
- **One listener for the page** writes a few CSS variables, and CSS does the rest. Places are measured on load and when a size changes, never while scrolling,
  and nothing renders again.
- What enters does so once. What repeats for ever stops outside the window.
- With `prefers-reduced-motion` everything is there in its final state, what is sticky is an ordinary section, and the pipeline is a list from top to bottom.
  Without JavaScript the same. Content is visible before any animation has run.

## 6. Themes

The page follows the system until the visitor chooses. A choice is `data-theme` on `<html>` and stays in this browser's storage; a small script in
`<head>` sets it before the first paint. Switching back to the system's own theme deletes the choice, so the page follows the system again and no
third button is needed. Each colour is written once, as `light-dark(light, dark)`.
Next.js builds some pages in the browser, such as the one for an unknown company. No script in `<head>` runs there, so the switch sets the theme too.

## 7. The mark

An aperture over a few lines of text, one of them bright; the two dim ones run out of the frame. Drawn on a grid of 16, so its lines are sharp in
a browser tab. The tile keeps its blue in both themes, because the one bright line must be the white one. `web/components/mark.tsx`, and the same
drawing as `icon.svg` in both apps.

## 8. The receipt

The one thing people should remember. Every financial value in both frontends is a link to its filing, and shows where it comes from:

| Line | From the `MetricValue` |
|---|---|
| "Revenue, FY2025", and the company where a page has several | `label`, `fiscal_year`, `fiscal_period` |
| "130,497,000,000 USD" | `value`, `unit`: every digit |
| Period "Jan 29, 2024 to Jan 26, 2025", or As of "Jan 26, 2025" for a balance | `period_start`, `period_end` |
| Concept `us-gaap:Revenues` | `source_concept` |
| Filing `0001045810-25-000023` | `source_accession` |
| how it was obtained, below | `derivation`, `restated`, `split_factor`, `count_date` |
| "Open the filing on sec.gov" | `source_url` |
| "Read it here" | only if the page knows that we have a page for this report |

How it was obtained, in words (`web/lib/receipt.ts`). The letters are those beside the number in a table.

| Case | Mark | Words |
|---|---|---|
| reported | | **Reported** by the company in this filing. |
| derived | d | **Derived**: the fiscal year minus its first three quarters. The filing has the longer period, not this figure. |
| restated | r | **Restated**: a later filing changed the value first reported. This is the later value, from that filing. |
| derived and restated | d r | **Restated**: a later filing changed one of the two figures it is computed from. |
| split | | **Split-adjusted**: the filing's own figure is divided by 10, for stock splits since then. (A number of shares is multiplied.) |
| counted | c | **Counted on another day**: these are the shares of Feb 21, 2025, not of the last day of the period. |

**The claim is exact.** The link opens the filing, not the line in it. Nothing says or shows that we jump to a line, and a derived or adjusted
value says that the filing has another figure.

| | Behaviour |
|---|---|
| Without JavaScript | a link to sec.gov with every digit in its title |
| Mouse | opens after 120 ms and stays while the pointer is on the value or in the panel; the next value has it at once; 250 ms after leaving, or on Escape, it closes. A click on the value opens sec.gov. It follows moves of the pointer, so a table that scrolls under a resting pointer opens nothing |
| Keyboard | opens with the focus. Tab goes into it and then to the next value, Shift+Tab back to the value, Escape closes it and the value keeps the focus. A value that gets the focus is scrolled into view in full, never half behind the fixed first column |
| Finger or pen | the first tap opens it as a sheet at the bottom, with buttons of 44 px. The focus stays in the sheet and returns to the value |

- **One element per page.** `ReceiptLayer` is once in each layout and listens on the document. A value is any element with `data-receipt` (its
  subject as short JSON) and `href`: a link in a table or a sentence, or a mark in a chart. The behaviour is in `web/lib/receipt-events.ts`, without React.
- **Its place** is above the value, in its middle, so the rows still to be read stay free; below when there is no room; never outside the
  window (`placeReceipt`, tested). It is `fixed` and never moves the page.
- **The opening:** the value gets a ring and the soft film colour, and the panel grows out of it in 160 ms. On the way to the next value it glides in 120 ms.
- A value in a table is `ink` with a thin line in `film`, not blue: a table of thirty blue numbers is loud. Digits stand below each other; the marks hang beside them.
- **The same value elsewhere on the page is lit too** (`data-twin`): the bar, the cell in the table and the number in the sentence are one value from one
  filing, and the reader sees it.

## 9. Charts

Drawn by hand as SVG and rendered on the server (`web/components/period-chart.tsx`); the places are calculated in `web/lib/chart.ts`.

- **Values become numbers only to place shapes.** Every label is made from the original string.
- **Amounts of a period are bars, balances are points on a line.** The data decides: a balance has no `period_start`.
- **Zero is always on the scale,** for lines too: without it, a small change would look large, and a small chart has no axis that says so. Negative values
  go below the line of zero.
- **The lines of an axis are at round numbers,** with three to five steps between them. If everything on one side of zero is shorter than half a step, the
  plot ends just after it and has no line there.
- **A period is found by its fiscal year and quarter.** All charts of a page have the same places, and every period between the first and the last has one:
  a missing value is an empty place, and a line has a gap there.
- The newest period is `film`, the others `mute`. A bar is at most 24 px wide, a point 10 px, a line 2 px; the corners of bars are square.
- Places along the chart are in percent and strokes in pixels. So a chart fits any width without a script, and its text is never stretched.
- A mark is a link to the filing with a receipt, and the whole height of its period can be hit. One mark per chart, the newest, is on the way of the Tab
  key; the arrow keys, Home and End reach the others.
- The same values are in a table on the page.
- **No growth and no margins.** That is arithmetic for the API, where it is exact.

## 10. The page of a company

One sentence first, from stored values and without a judgement (`openingSentence`), beside the facts of the SEC. Then the six metrics that every company
has, each with its newest value in large type, and the same numbers as a table. Then the reports: the newest one with its sections, and all others in a
table with a row for each fiscal year. The names of companies stay as the SEC writes them. The tabs stay below the bar while the page scrolls.

## 11. Financials and comparison

**Financials.** The table is the page; the chart above it belongs to one of its rows.

- A row's name is a link that draws the metric (`?metric=`), so the choice has an address and works without JavaScript. It starts with revenue.
- The chart is 26% of the window's height, at most 256 px. On a large screen the choice of period and "Copy the table" are in the row of the tabs. So
  a laptop with 790 px shows six rows at once, not three, and both stay in reach while the table scrolls.
- Four groups: income, cash flow, balance sheet, per share. The first column stays, and the header stays below the tabs. Where the table does not fit
  the width, it scrolls in a frame of its own height, because a header can only stick to the frame that scrolls.
- The pointer lights its row and its column lightly (`cross-hair`). "Copy the table" gives tab-separated values with every digit, and the addresses of
  the filings after them.

**Comparison.** Lines by fiscal year, each with its ticker at the end, spread so that no two names touch. A line that ends early has a dotted lead
to its name.

- `series-1` to `series-5` are chosen by a script for readers with a colour deficiency (all pairs, both themes) and are never the only sign: every
  line has its name. A company keeps its colour when another one is removed.
- The chart says that fiscal years end on different days; the table and the receipts have the day.
- When the smallest company is under a tenth of the largest, "A scale for each" draws one small chart per company, and says that the scales differ.

## 12. Lists and search

- **One heading, many rows.** The day (filings), the sector (companies) and the fiscal year (reports) stand once at the left and span their rows. On a
  phone they are a row of their own. There is one row per filing and per company, because people and tests count them.
- **8-Ks** are listed with the words that we do not store their text, and have one link, to sec.gov.
- **The palette** (⌘K or Ctrl K, `/`, or the button) finds a company and offers its views: a combobox with a grid. Up and Down go through the companies,
  Left and Right through the views, Enter opens, Escape closes, and the focus returns to where it was. The key `/` can be switched off in it
  (WCAG 2.1.4). It loads the companies when it is first opened.

## 13. The reader

- Three columns on a wide screen: the sections, the text, the details of the filing. On a phone the sections are a sheet from the bottom.
- The text is set in the serif, 18 px at 1.65, at most 68 characters (measured: 66). Its words are never changed. A line that looks like a heading is set
  semibold, a bullet hangs, a page number is quiet. We do not know the structure of the original, so none of this is announced as a heading or a list.
- The rail beside the sections shows how much of the section is loaded (lighter) and how much has been on the screen (darker), with the same as a number.
- "Find in this section" searches the loaded part, says which part that was, and offers to load the rest. It marks with the browser's own highlights
  (CSS Custom Highlight API), so the text itself does not change.

## 14. States

| State | What it shows | The next step |
|---|---|---|
| Loading | grey lines in the shape of what is coming; only where the browser loads something | |
| No match | the words that were typed | show all companies, or search EDGAR |
| No data | a sentence with the reason, or a dash; never a zero | the filing itself |
| 404 | "Not found" | the companies, the filings |
| 429 | "Too many requests from your address. Try again in 7 s." with a countdown | "Try again", which works at any time |
| 500 | "This page could not be loaded" | "Try again", the companies, and the command that starts a stopped part |
| Updating, update failed | a small square before the line in the footer: `film` and pulsing, or `note` | it is tried again within the hour |

The first content of a page has no skeleton: a server component that streams would answer 200 before it knows that a company does not exist, and would hide
the content without JavaScript.

**Without JavaScript** the values, the tables, the links, the charts and the first part of every section can be read. A control that would do nothing is
not shown. The comparison needs the browser, so it says that and leads to the companies.

## 15. The showcase

One page that has to win someone who has never heard of us, and behind it the pages of five companies. Its own parts are in `web/showcase/`. What both
frontends share gets its links and its data as props, because the showcase has no API and fewer pages.

| Section | Its one job | Made from |
|---|---|---|
| Hero | what this is, the search, and one real line under the lens | the newest annual report of NVIDIA |
| Product window | try it: the page of a company, and the comparison | the parts of the app, with the data of the build |
| Follow one number | where a number comes from, in five steps; the last is an open receipt | the same revenue |
| Measured, not promised | five measurements, each drawn from its own counts | `lib/measured.ts`, with the day and the conditions |
| What it gets wrong | three mistakes in the data, each with what shows it | `lib/gaps.ts`, with the day they were checked |
| Read and compare | a passage of risk factors, and five companies in one chart | the data of the build |
| Get the full app | the video, the command, what it needs | `installCommand` |
| What it does not do yet | the limits, and the next two stages, marked as not built | PRD section 8 |
| Footer | the strip of film, the links, the advice line, the age of the data | |

A part whose data is missing is left out, and the page still builds: the test data of the CI has fewer companies and older reports.

- **The film** is made by `web/scripts/film.mjs`: the real text of the annual reports, laid out as a sheet of tiny pages, photographed, and written as AVIF
  for a desktop (262 KB light, 225 KB dark), a phone (107 and 90 KB) and the strip of the footer (42 and 35 KB). The dark film is a picture of its
  own: almost black, and the pages glow faintly. It runs again only when the film should look different.
- **The film lies under the lens, not under the page.** The script also writes where the three lines are (`film/film.css`), so the lens is always over
  the line that it shows, at any width. On a phone only the film moves; the lens would cover the search.
- **What the lens shows is text of the build,** not part of the picture. A row of figures is shown only if its figure equals the stored value.
- **Radio buttons move the lens and change the view of the window** (`:has(:checked)`), so both work without JavaScript and with the arrow keys.
- **`ground-film` and `ground-paper`** give the tokens other values inside the hero. So the same parts stand on film and on the paper under the lens.
- **`film-shade`** darkens the light film behind small text. Without it the brightest lines of the film leave that text a contrast of 3.0.
  Measured on the real pixels from 320 to 1920 px, in both themes and at all three places of the lens: at least 4.5 for every text, also for the headline,
  which needs 3. Counted is the worst hundredth of the pixels around the letters; the worst single one behind the headline has 3.8.
- **The share image** is 1200 × 630 (113 KB), made by the same script: film, lens and headline. Every page has a title and a description of its own; that of
  a company begins with its sentence.
- **The video** has no sound; its captions are in the picture, and a text below says what it shows. It loads when it is played, and its first picture
  is 57 KB. It has the light theme only, because the check before a commit lets one file be larger than 500 KB.
