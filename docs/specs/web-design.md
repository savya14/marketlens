# Spec: the design of both frontends

Status: approved by Savya, 2026-12-23, in two prompts: the redesign, and then its rebuild with the structure and motion of <https://tessera.atharv.site/>.
Changed by a third one on 2026-12-24, "from a good-looking demo to a real product".
Decisions and measurements: `docs/decision-log.md`, "The redesign", "The rebuild" and "The product".
Source: PRD section 1, `docs/specs/web-pages.md` (what the pages show), `docs/specs/launch.md` 7.2 (the showcase).
The tokens are in `web/app/globals.css`; this file says what they are for. A value that is not here is not in the design.

## 1. The idea: microfilm and a lens

Before EDGAR went online, people read filings on microfiche: deep blue film with hundreds of tiny pages, read through a lens.

- **Film** is the mass of filings. It is shown in two places only: the showcase's hero and the share image.
- **The lens** is what we do: it lands on one line, and that line becomes bright and readable. In the pages it is the receipt (section 8).
- **Paper** is the source. A passage of a filing is set larger and with more air than the rest, in the same face as everything else.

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
| `well-deep` | `#E8EAEF` | `#2A3049` | a box inside a card that must not be overlooked; only `ink`, `ink-2` and `note` on it |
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
| `film-fill`, `draw` | `#2A3FB8`, `#343A50` | `#4567E1`, `#A0A7C0` | the one filled part of a drawing, and its thin lines |
| `film-deep`, `film-lit` | `#1A2578`, `#2A3FB8` | `#080A14`, `#141B45` | the microfilm; text on it is white and `#C3CBFF` |
| `mark` | `#2A3FB8` | `#FFFFFF` | the mark on a page; on a dark one it stands on a tile, `mark-tile`, `#2A3FB8` |

- A test calculates the contrast of every pair of text and ground in both themes (`web/tests/unit/design.test.ts`): 4.5:1 for text, 3:1 for
  the edge of a control and for bars.
- **No green for "up" and no red for "down".** A higher number is not always good, and colouring it is an opinion.
- No hex values in components. The names of shadcn/ui (`background`, `primary`, `border`, ...) are mapped to these tokens.

## 3. Type

| Face | For | File |
|---|---|---|
| Cal Sans, one weight | headlines and titles of pages | `web/lib/fonts/sans.ts` (`font-display`) |
| Figtree, 300 to 900 | everything else, and **every number everywhere**: tables, receipts, cards; also the name beside the mark, dates, tickers, XBRL concepts, accession numbers, names of forms, and the text of a filing | the same (`font-sans`) |
| the system's monospace | the install command, the JSON example, the numbers and names at the axis of a chart (10 px, `text-axis`), and the tile and the second line of a list on the dashboard | none |

These are the faces of Tessera, at Savya's request. Both are Latin subsets under the OFL, taken from the packages `@fontsource/cal-sans` 5.3.1 and `@fontsource-variable/figtree` 5.3.1, with their licences beside them.
Source Serif 4 is not on the site any more; its file stays, because `scripts/film.mjs` draws the pages of the film with it. The digits of both sans faces have different widths: every number
is `tabular-nums`. So a value in the lens has the shapes that it has in the table, only larger.

**No font changes in front of the reader:** `font-display: optional`, with fallbacks that have the same width. A font that is not there at the first paint is used
from the next page on.

| Class | Size | For |
|---|---|---|
| `text-hero` | `clamp(2rem, min(7.5cqw, 11svh), 6.25rem)`, 0.93 | the headline of the showcase |
| `text-section` | `clamp(2rem, 4.4vw, 3.5rem)`, 1.02 | the headlines of its sections, usually in two short lines |
| `text-sentence` | `clamp(1.75rem, 4.2vw, 3.75rem)`, 1.08 | the two sentences of the showcase |
| `text-number` | `clamp(2.5rem, 3.6vw, 3.25rem)`, 1 | what was counted, on its cards (Figtree: the digits of Cal Sans that are equally wide have too much space) |
| `text-title` | 28 px | the title of a page |
| `text-figure` | 30 px | the newest value of a chart, a number in a strip |
| `text-heading` | 20 px | a heading inside a page |
| `text-lead` | 17 px at 1.4 | the sentence under a headline, at most 60 characters wide |
| `text-filing` | 18 px at 1.65, at most 68 characters wide | the text of a filing |
| `text-base` | 16 px at 1.5 | body |
| `text-sm` | 14 px | interface and tables |
| `text-caption` | 13 px | captions |
| `text-micro` | 12 px | the smallest that is read: marks and units |
| `text-tag` | 11 px | the tags of the pipeline only |

No small capitals above headlines and no numbered sections; only the phases of the pipeline have a tag with a number. Headlines have balanced lines.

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

**Every click has a first beat:** something answers within 100 ms, the old content leaves, the new content arrives, and nothing jumps.

| Token | Value | For |
|---|---|---|
| `--leave` | 120 ms, `ease-leave`: `cubic-bezier(0.4, 0, 1, 1)` | what goes away; only its opacity |
| `--arrive` | 220 ms, `ease-lens`: `cubic-bezier(0.22, 1, 0.36, 1)` | what comes; opacity and 8 px upwards |
| `--slide` | 280 ms, `ease-lens` | what moves or changes its size. The sidebar takes `ease-side`, `cubic-bezier(0.4, 0, 0.2, 1)`: the whole page beside it moves too, so it starts gently |
| `--touch` | 120 ms | hover, press, a change of colour |
| `--turn-out`, `--turn-in` | 140 ms, then 360 ms | from page to page: the old one goes, then the new one comes |
| `--grow` | 520 ms, `ease-grow`: `cubic-bezier(0.5, 0, 0.1, 1)` | between the start page and another page: its window grows into the page, or the page shrinks into the window |

There are no others, except in the drawings, the pipeline and the opening of the start page. **Two pages are never readable at once:** the new one begins when the old one is gone, and between them lies the ground of the site.

| Click | What happens | Where |
|---|---|---|
| A link to a page | The content leaves and arrives. The name of the company moves from the place of the click to the title, when both can be seen. What does not change, such as the sidebar, does not blink. From section to section of a report only its text changes. A frame such as the sidebar of the dashboard and the end of the page leave and arrive too. After 150 ms of waiting a thin line at the top says that the click was heard | `components/page.tsx` (React's `<ViewTransition>`), `lib/travel.ts` |
| From the start page to another page, and back | The window of the start page grows until it is the next page, which covers everything else as one sheet: the bar, the sidebar and the foot are parts of their pages, and nothing flies over it but the name of a clicked company. On the way back the page becomes the window again. While less than 80 px of the window can be seen, the pages change as everywhere else. The graphs of the dashboard wait until it is there. What is far below the window is left out while the page goes, because the browser would style it all again | `growFrom` in `lib/travel.ts`, `data-grows` in `globals.css` |
| A link to a place on the same page | A near place, up to one and a half windows away: the page glides there. A far one comes like another page, because nobody can follow 13 screens that rush past | `followPlace` in `lib/travel.ts` |
| Back | The same the other way round. The place of the page is restored before anything is painted | `lib/travel.ts` |
| A click while a page still changes | It ends the change and goes to what lies under the pointer. A browser would give it to nobody | `clickThrough` in `lib/travel.ts` |
| Another metric or company in a chart | Lines, points, names and axis glide to their new values; a new line draws itself, a removed one fades. The address changes, the page does not move | `lib/glide.ts`, `components/comparison-chart.tsx` |
| Tabs, years and quarters, sorting, filters | The line under the tabs slides; the content cross-fades in a box whose height slides; heads and columns stay | `components/swap.tsx` |
| Receipt, search, menu, drawer, enlarged window | Opens out of the place of the click and goes back there | `lib/motion.ts` |
| The theme | All colours in one fade. The choice is kept at the click | `components/theme.tsx` |
| Unfolding | The height slides, what lies below glides | the utility `unfolds` |

- Only `transform`, `opacity`, `clip-path` and `stroke-dashoffset` move, and the height of what unfolds.
- **No value waits for an animation.** Every value, label, row and chart is in the first paint, on every visit, also without JavaScript. An animation is never a reason to delay a click.
- **A placeholder** stands only where something is really fetched, and only after 200 ms.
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

Three pages make room for one round lens. Four pieces in one colour, with soft corners and the same gap between all of them. On a light page
no tile is around them, so the mark stands beside the name like another letter, and on the film it is white. Its blue is always the same, `#2a3fb8`. On a dark page and in the tab this blue
would hardly be seen, so there it is a tile with the mark in white: a lighter blue looks like purple. Drawn on a grid of 94:
`web/components/mark.tsx`, and the same drawing as `icon.svg` in both apps. The share images show it too;
`node scripts/film.mjs share` makes the one of the site again.

### The icons

Drawn for these pages on a grid of 20 (`web/components/icons.tsx`, the sectors in `sector-icon.tsx`, the steps of the pipeline in
`showcase/components/pipeline-icons.tsx`):

- **One line** of 1.4 with round ends and corners, in the colour of the words beside it.
- **Nothing inside.** An icon is only its line; three have a small dot in the same colour. In the sidebar the icon of the place that is open takes the colour of
  the film, and its row is tinted in the same blue (`--chosen`).
- They are shown at 12 to 22 px, and 16 is the usual size.

## 8. The receipt

The one thing people should remember. Every financial value in both frontends is a link to its filing, and shows where it comes from:

| Line | From the `MetricValue` |
|---|---|
| "Revenue, FY2025", and the company where a page has several | `label`, `fiscal_year`, `fiscal_period` |
| "130,497,000,000 USD" | `value`, `unit`: every digit |
| Period "Jan 29, 2024 to Jan 26, 2025", or As of "Jan 26, 2025" for a balance | `period_start`, `period_end` |
| Concept us-gaap:Revenues | `source_concept` |
| Accession number 0001045810-25-000023 | `source_accession` |
| how it was obtained, below | `derivation`, `restated`, `split_factor`, `count_date` |
| "What is this?" | unfolds one sentence each for the metric, "Concept", "XBRL" and "Accession number" |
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
- **Its place** is right of the value, else left, else below, else above, and never outside the window (`placeReceipt`, tested). It never covers the value, its
  label, the name of the company or its sentences (`data-keep`). In a small window it covers something wherever it goes: then the labels of other values (`data-keep="label"`).
- **In a chart** pointing shows only a small label with the period and the value. A click, a tap or Enter opens the receipt. It is `fixed` and never moves the page. In a low window, such as one at 200% zoom, neither has room: there it stands
  beside the value and is only as wide as that side is free, so that the value with the focus can always be seen (WCAG 2.4.11).
- **The opening:** the value gets a ring and the soft film colour, and the panel grows out of it. On the way to the next value it glides.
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
- **The newest period is solid and `film`; the older bars are stacks of sheets in `mute`.** So the newest one is not known by its colour alone, and the
  charts look like ours. A bar fills 46% of its place, at most 40 px, with square corners. A point is 11 px, a line 2 px.
- Places along the chart are in percent and strokes in pixels. So a chart fits any width without a script, and its text is never stretched.
- A mark is a link to the filing with a receipt, and the whole height of its period can be hit. One mark per chart, the newest, is on the way of the Tab
  key; the arrow keys, Home and End reach the others.
- The same values are in a table on the page.
- **No growth and no margins.** That is arithmetic for the API, where it is exact.

**Several companies** are lines by fiscal year, each with its name at the end (the ticker on a phone), spread so that no two touch. Pointing at a line, its name or its chip
makes the others pale. Five at most: a sixth cannot be added, and a sentence says why. A thin way in the colour of the line
leads from its last point to its name, also when that point is of an earlier year: always one unbroken line, bent softly where names make room for each other. A crowd of names opens to both sides
of its middle. The grid ends at the last period, so nothing runs behind a name. The points lie on the line without an edge, and the last one is larger. `series-1` to `series-5` are chosen by a script for readers with a colour deficiency (all pairs, both themes), have a contrast of 3 to 1 or more against the page and a card, and are never the only
sign. A company keeps its colour when another one is removed. The chart says that fiscal years end on different days; the table and the receipts have the
day. When the smallest company is under a tenth of the largest, "Own scale for each" draws one small chart per company, and says that the scales differ.

## 10. The app

A tool, not a show: dense, calm, without anything that moves by itself. The frame, the panels and the density are learned from Tessera's dashboard.

**The frame.** A sidebar of 256 px on `band` with a hairline: the mark, the theme, the button that makes it narrow (its icon is a small window with a sidebar and an arrow that shows where a click moves it); the search with its keys; "Research"
with Dashboard, Filings and Compare; "Sectors" with every sector and its number of companies. Rows are 32 px high with 2 px between them, the open one has a soft ground, and the names of the groups are small capitals.
**The public site has the same sidebar on every page but its start page** (`showcase/components/frame.tsx`): Search and Home, "Start here" (Dashboard, Compare, Companies, Metrics), "Behind it" (How it is built, About, Install) and "Sectors". It stays while the pages beside it change.

- **Narrow** it is 48 px wide and keeps the icons, also those of the sectors. All of them fit into a window of 734 px. The name of the one that is pointed at, or has the focus, stands
  beside it (`side-names.tsx`). The choice stays in this browser and is set before the first paint, like the theme.
- **Between whole and narrow** only the edge moves: every icon stays in its column, the words fade, the rows close up, and the theme and the switch go below the mark. All in 280 ms, and a click on the way
  turns it round. Where the list goes on above or below, it fades out over 24 px, so no icon is ever cut; a scroll timeline does that without a script.
- **Below 1024 px** it is a bar at the top with a drawer: 256 px would take a third of a tablet. Without JavaScript the links stand below the bar.
- **The companies are asked for once, by the browser** (`web/lib/companies.ts`), for the sidebar and the palette together. The layout is rendered without
  an API, so until then the sectors are grey lines.

**Every page** begins with its title (28 px), one sentence, and at the right what can be done with all of it (`page-head.tsx`). Then panels: a 1 px edge, a
radius of 10 px, a head with a name and a count (`ui/panel.tsx`). Shared parts look at the width of the content (`@container/main`) and not of the window,
because beside the sidebar the two differ.

| Page | What it is about |
|---|---|
| Dashboard | Four figures in one frame; the chart of up to five companies, 420 px high, with metric and companies in the address; all companies as a table in billions of dollars, with six metrics and a line of five years of revenue, sorted by revenue at first and missing values always last; the 10 newest reports. A click anywhere on a row opens the company, and the values stay links. On a phone a row has the name and one metric, chosen above. The public site has it at `/dashboard/`, with an overview above (below) |
| A company | The readable name, ticker, sector and exchange. Two sentences from stored values and without a judgement (`yearSentence`, `quarterSentence`). Six metrics in one frame, by year or by quarter, each with its newest value in large type, and the same numbers as a table. The newest 10-K and 10-Q with their sections. "Company details" at the end has the SEC's name, the industry, the SIC code and the end of the fiscal year |
| Financials | The table. The chart above it belongs to one of its rows and is low (17% of the window, 112 to 176 px), so that a laptop shows nine rows at 1440 × 900 without scrolling, and seven at 1440 × 790. The name of a row is a link that draws the metric (`?metric=`), so the choice has an address and works without JavaScript. The first column and the header stay. The pointer lights its row and its column (`cross-hair`). "Copy the table" gives every digit, and the addresses of the filings after them; "Download as CSV" makes a file with one line for each value. A metric that a company never has is one quiet row, "Not in our data for this company", and not a row of dashes |
| Comparison | Companies as chips with the colour of their line, a search, a metric, a period; the lines; the table |
| Filings | One row per filing, grouped by day. 8-Ks are listed with the words that we do not store their text, and have one link, to sec.gov |
| The reader | One sheet of paper with its table of contents at the left; the details and the button to the original stay in view at the right. On a phone the sections are a sheet from the bottom |

**Tables.** A heading that several rows share (a day, a sector, a fiscal year) stands once at the left and spans them; on a phone it is a row of its own. There
is one row per filing and per company, because people and tests count them. The company is the head of its row, with its symbol on a small tile (below). Column heads have an icon where it helps to tell them apart.

**Logos** (`components/company-logo.tsx`, `lib/logos/`) say which company is meant, and nothing else: there is no wall of logos, which would look like a list of
customers. In lists, the search, the chips of the comparison and the window of the start page a symbol stands before the name, on a white tile that is the same in both themes, because
many logos are black. All symbols are one picture of 96 px each, so a list of fifty loads one file. A logo that is a short word stands there whole. Six companies whose logo is a
long word have their first letter. The whole logo stands at the top of the company's page, at the right of the name and on a phone above it, all with about the same area. Next to a line
in a chart there is only the name. The files are our own copies, cleaned (`lib/logos/SOURCES.md`); they are trademarks of their owners and not under our licence, and the about page says so.

**The overview of the public dashboard** (`showcase/components/overview.tsx`) has the arrangement and the measures of Tessera's: five figures in one frame, 34 px in Cal Sans; two cards with a chart, 16 px apart;
two lists of five rows of 65 px. At the top are two files: a report, and JSON for programs, which is made in the browser from the figures of the page (`rowsToJson`).

**The report** (`/report/marketlens-report.pdf`, and one for each sector) is a PDF on A4, made with the pages by `showcase/lib/report.ts` and our own small writer, `showcase/lib/pdf.ts`. The first
page says what it shows, how to check a number, what a dash means, who is the largest by revenue, and what each figure is. Then come the figures, one table for each sector, in billions of
dollars with digits of equal width; a value of an older year has that year below it. Every value is a link to its filing, and every company one to its page. It is always light, in our two fonts,
and has the sentence about advice at the foot of every page.

**The two charts are made of squares of 2 px** (`lib/dither.ts`, `lib/dots.ts`), drawn on a canvas: the look and the timing are measured on Tessera's dashboard, the code and the colours are ours. Every square is there; the
order of Bayer for 4 × 4 squares says which are strong. The strength goes from 30% at the top of a bar, and at the hole of the ring, to 100% at the other end, and a square that is not set has 40% of that.
- **They come once, when they are in view:** a bar rises in 400 ms (cubic, slow at the end), the next one starts 100 ms later; the ring fills clockwise in 900 ms, slow at both ends. The axis, names and numbers are there from the start.
- **Under the pointer** a bar gets stronger and fuller while the others go to 61%; a part of the ring comes out by 6 px. A small label says the name and the number, over its bar or beside the ring, never on the number in the middle.
- **Each bar is a link** to the filing of its value and has a receipt. The highest bar goes to the top of the plot, and the lines are the round numbers below it.
- **The same shapes are in the page as SVG:** they are seen without JavaScript, and after 3 s if the script has not come. The canvas takes the colours of another theme at once.

The ring shows how the figures of this site were obtained: reported by the company, or derived from two longer periods.

**One search** (`lib/search.ts`) for the first screen, the palette, the dashboard, `/companies` and the window of the start page. It finds a ticker, the readable name, the SEC's name and other
names that people use, without regard to case, spaces, dots, hyphens and apostrophes, and forgives one typing error in words of five letters or more. When another name matched, it says so:
"Alphabet · Google". Before anything is typed it shows all companies by sector. On a phone it is a sheet with the field on top.

**The palette** (⌘K or Ctrl K, `/`, or the button) finds a company and offers its views: a combobox with a grid. A row has the drawing of its sector, the name, and the ticker below it. The title of a sector
scrolls with its companies: when it stayed at the top, the next one pushed it half out of the list. The page behind is blurred. Up and Down go through the companies, Left
and Right through the views, Enter opens, Escape closes, and the focus returns to where it was. The key `/` can be switched off in it (WCAG 2.1.4). A list
that a search opens is never a stop for the Tab key.

**The text of a filing** is set in Figtree, 18 px at 1.65, about 70 characters to a line. Its words are never changed. A line that looks like a heading is set
semibold, a bullet hangs, a page number is quiet. We do not know the structure of the original, so none of this is announced as a heading or a list. The
rail beside the sections shows how much of the section is loaded (lighter) and how much has been on the screen (darker), with the same as a number. "Find in
this section" searches the loaded part, says which part that was, and offers to load the rest. It marks with the browser's own highlights (CSS Custom
Highlight API), so the text itself does not change.

## 11. The film

`web/scripts/film.mjs` makes it, and it runs again only when the film should look different.

1. The real text of the five companies' annual reports is laid out flat as sheets of microfiche: tiny pages in rows, each strip with its name.
2. A small camera in the script takes the picture: from the side, sharp in one band only, with a lamp behind the film that lights its middle.
3. Grain, a few brighter pages, and lower light where the words of the first screen stand. No bright page lies there.

| File in `web/showcase/film/` | Size |
|---|---|
| `desktop-light.avif`, `desktop-dark.avif` | 143 KB, 127 KB (limit 300) |
| `phone-light.avif`, `phone-dark.avif` | 46 KB, 39 KB (limit 120) |

- **The dark film is the negative of the light one,** as most microfilm is: the same pages in the same places, dark, and only their letters glow. The pages that are bright by day are a little brighter
  at night too. So a change of the theme changes the light and nothing else. The picture of the other theme is loaded when the page is finished (`showcase/components/film.tsx`).
- The share image (1200 × 630, 100 KB) comes from the same camera, with the headline and the lens. **Every company has one of its own** (`showcase/app/share/`): the film, its
  readable name, its newest yearly revenue and the period, as a JPEG under 150 KB, made during the build.
- **The words on it are measured,** on the real pixels, at five widths from 320 to 1440 px and in both themes: at least 4.5:1 for every text, counted at the
  worst hundredth of the pixels around its letters. Small words have a soft shade behind them (`hero-note`), because the lines of the light film are
  as bright as they are.

## 12. The start page of the showcase

One page that has to win someone who has never heard of us. Its order, its proportions and its pace follow Tessera's; what is in it is ours. Its parts are
in `web/showcase/`. What both frontends share gets its links and its data as props, because the showcase has no API and fewer pages.

| Section | Its one job | What moves |
|---|---|---|
| First screen | what this is, the command that installs it, and a real table whose numbers open their receipts | the headline types itself once in a session; the reader comes up behind the window |
| Two sentences | why it exists | each lights up in its half of the scroll |
| Four results | how much is in it, each with a link to the place | four strips open from the mark to the cards, one from each of its pieces |
| Computed from filings, not typed by hand | how much and how well, in five measured numbers of `/how-it-is-built` | the drawings (section 14) |
| NVIDIA's report, taken apart (the name comes from the data) | one report as text, as a figure, as a check, as a page | a paper comes to the front |
| How a number gets here | the ten steps from the SEC to the page | the track (section 13) |
| What we refuse to show | the four rules that leave out a value, each with its count and one real case as a sum | the mark on the ruler goes to the next entry every 5 seconds |
| The full app | why to install it, the command, the video, and the way to `/install`, which has the rest | |
| Footer | links with their counts, the advice line, the age of the data, the name | the name rises once |

A part whose data is missing is left out, and the page still builds: the test data of the CI has fewer companies and older reports.

**The first screen**

- **The headline types itself once in a session** (`lib/intro.ts`, about a second); any click, key, touch or scroll ends it. **It is CSS only, over the last state,** so the page is complete without a script.
- **One command** (`components/hero-start.tsx`): the line that installs the app, 540 × 52 px, with its end faded out and a button that copies all of it; above it for whom it is, below it what it needs. No large search and no links to the companies.
- **The window has the size and the place of Tessera's:** 92% of the width, at most 1180 px, a radius of 18 px, 537 px from the top at 1440 × 781. The tree is a pane of its own in the glass, the tabs are chips, and the ground of the figures is as pale as the glass.
- **The bar on the film** (`.film-bar`) is measured by the size of the brand, 25 px on a phone to 44 px: Dashboard, search and theme are keys of 1.07 of it.
- **The table is plain.** Nothing in it is marked or opened before the visitor points at a value.
- **Nothing lies over the window.** It is sharp down to the end of the first screen. Only the film goes over into the page, behind the window and beside it (`.hero-fade`).
- **The reader** (`components/reader.tsx`) is a small figure of dots: 11 wide and 8 high, the upper edge lighter, two slits for eyes. It sits at the left, in the middle above
  the search of the window. It comes up behind the upper edge when the page opens, without a bounce, and its eyes follow the pointer (`lib/gaze.ts`). It does nothing else, takes no clicks and is hidden from screen readers. With less motion it is there and stays still.
  The idea of a figure that looks at the pointer is Tessera's; the drawing and the code are ours.
- An entry of the tree opens in the window; an arrow marks the ones that lead to a page of their own. The figures of the other 49 companies come from their data files when a
  pointer or the focus comes near, so the page stays small.
- **On a phone** the page is at most 14 screens high: the four results, the steps of the pipeline and the four papers lie side by side.
- **The buttons and the search in the header are frosted glass** (`.on-glass`). It has no colour of its own: a blur of 18 px and 13% white, 9% in the dark theme. So it is blue on the light film and dark on the dark
  one. The words on it have 4.6:1 at least. An element with a
  `view-transition-name` cuts `backdrop-filter` inside it off from the page, so the header has its name only while a page changes (`:active-view-transition`).

**What we refuse to show** is in `showcase/lib/refused.ts`: 62 + 28 + 148 + 2 = 240 values, one case for each rule of `xbrl-facts.md` 6.6 and 6.7. Every figure of a case was read in
the stored facts and links to its filing; a test does the sums again. The list stands beside a ruler with eight lines for each rule. At the open one, a blue mark
of 26 px takes the place of the longest line and fills in 5 seconds; its end opens the next one, so there is no timer, and whatever stops the mark stops the list. The open words move 8 px to the right
and the others are dimmed, with 5.1:1 at least. The ruler and its movement follow Tessera's "What we threw away", at Savya's request; the code is ours. The list waits while the pointer is on the window or the focus is in the section, stays 10 seconds after a click, and has a
pause button. With less motion it never starts. This is the only part of the page that goes on by itself.
The case is a window that belongs to the page: it has only its upper left corner, runs out to the right edge of the page, and fades there and at its lower end. The values stand at its left like the numbers of lines,
and the words end before the fade begins, so nothing that is to be read fades. All four windows lie in the same place, so the page never jumps.

**The start page has no list of weaknesses.** What is wrong or missing in our data is said where somebody would rely on it: in the receipt of the value (`lib/receipt.ts`), above the section
of the report (`lib/items.ts`), or as a quiet row of the company. The full list is in `docs/STATUS.md`.

**One filing.** Four papers on a desk, opaque and not of glass: text through glass is hard to read. Below 1024 px they lie in a row to swipe. The keyboard
can bring each to the front and enlarge it.

**Heavy parts are drawn when they come near** (`drawn-late`, with a height for every width): the sections after the pipeline. Not the others: Safari has no scroll anchoring, so there a wrong height moves the page under the reader.

**The video** lasts 45 seconds and has sound, so it plays only when somebody starts it. It loads then too; its first picture has 19 KB. It asks where the
number 215,938 comes from, goes back from it to one page among 1,593 reports, lets the mark come together, and shows on the site how one gets from the number
to the same number in the report. Then the comparison, the dashboard, a sector and the install command. Its words are large and part of the picture;
there is no bar at the bottom. The text below says what it shows. It begins and ends dark and is light between, so there is one file for both themes.

**A voice speaks over it** (since 2026-12-25), one line for each scene, and the music goes down under it. It says nearly what the picture says; only "open source" and
"large U.S. companies" are heard and not read. There are no subtitles to switch on. The lines: "Where does this number come from?", "One line, on one page, in one of nearly
sixteen hundred SEC reports.", "MarketLens takes you straight to it.", "Look up a company.", "Point at any number, and see exactly where it comes from.", "Here is the same
number, in the company's own report.", "Compare up to five companies.", "Or explore fifty large U.S. companies, across eleven sectors.", "MarketLens is free and open source,
and it runs on your own computer.", "See the filing behind every number."

**The other pages** have no bar at the top: the brand, the search, the theme and all places are in the sidebar (section 10), and below 1024 px in a bar with a drawer. Their footer is two lines. Only the start page has the large one. `/how-it-is-built` has "Measured, not promised": seven numbers with their day and conditions, each with its drawing (section 14), in rows of two, three and two, and the five parts of
the system. `/about` says who made it and what the browser stores. "Report a mistake" there and on every company and filing page opens a GitHub issue with the page already filled in.

## 13. The pipeline

`components/pipeline.tsx`, `lib/pipeline.ts` (the content and the measures), `lib/scroll.ts` (the formulas, tested), `lib/follow.ts` (the one listener).

- **A stage that stands still, and a track that moves sideways,** one pixel for one pixel. The section is as high as the track is wider than the window, plus one
  window. The page scrolls as always, so every wheel, key and finger works as usual.
- **The browser moves the track itself** where it can tie an animation to the scroll (`view-timeline` in `pipeline.css`; not yet in Firefox). The move then runs beside the page's scripts, so a busy
  script cannot make it stutter. Elsewhere the script writes `--shift`, with the same result.
- **Two values are written:** `--shift`, how far the track has moved (only where the browser does not move it itself), and `--front`, how far the lines are drawn. `--front` starts a quarter of the window in and
  is at its right edge at the end. It is written only on the elements that read it, because every element that inherits a changed variable is
  looked at again.
- **Everything in it is a multiple of one unit** (`--u`: the height of the window / 848, between 0.9 and 1.3 px). So it fills a small laptop and a large screen
  alike. Cards are 292 units wide and 348 apart, a frame is 490 high, the lines are 3.3 thick.
- **The same elements are a list from top to bottom** below 768 px, in a window lower than 560 px, with less motion and without JavaScript. The stylesheet
  decides (`--moves`), and the script reads it. There the line fills downwards to 60% of the window.
- The stage cuts off what is outside, and a browser cannot scroll it to the element that has the focus. The script moves the page to it.
- **The content is checked against `xbrl-facts.md`, `item-parser.md` and the code.** An example is shown only as long as the stored value belongs to it. Each card asks
  a question in plain words and has its rule to unfold; "Left out here" is counted in the data.

## 14. The drawings

Thin lines, white faces and one blue, in isometric projection (`lib/iso.ts`), on a faint ground of lines at 30 degrees. **Each is made of its number:** the
tower has a sheet for every 10,000 figures, the block has a drawer for every report in a hundred, the field has a door for every page that was opened.

**A drawing is built once, in order, and then it answers to the pointer** (`Place`, `Slide` and `Piece` in `drawings/drawing.tsx`, `drawings.css`). It begins when half of its card is in view (`lib/enter.ts`) and is ready in less than two seconds.

| Drawing | How it is built | The piece under the pointer |
|---|---|---|
| Tower of figures | bundle on bundle from below; then one sheet slides out, and then its callout appears | a bundle slides out of the stack; the blue sheet comes out further, with its callout |
| Runway | the mark runs from 0 to 22 ms and brakes; then the time appears | the mark follows a pointer, a finger or the arrow keys along the track, and the callout says how many of 100 pages had answered by then (p50, p95 and p99 of the load test; between them "at least"). Let go, it returns to 22 ms |
| Cabinets | the drawers are filled column by column; then the empty ones run out on their rails | every drawer runs out |
| Slabs of tests | three stacks grow slab by slab; then each gets its mark | a slab slides out of its stack |
| Doors | they open one row after the other | the door falls to, and opens again |
| Calendar | the mark of the day slides along its week to today | the day gets a frame |
| Companies | block by block, sector by sector | the strip of a sector slides out |
| Reports | stack by stack, year by year | both stacks of a year come forward |
| Sections, metrics | column after column grows out of the plate | a column comes forward |
| Towers of a sector page (`drawings/skyline.tsx`) | each grows out of the plate, the largest first; again for another figure | the tower comes forward, and its row in the list is marked; a row marks its tower |

- **The piece says what it is** in a small line below the drawing, for example "Capex · 45 of 50 companies" (`lib/point.ts`). It goes 300 ms along an edge of the room and back into its place, never only upwards. In the four drawings where no
  piece lies on another one, the others step back to 35%. A finger keeps the piece out until it touches something else.
- **The pointer meets the place and not the piece,** so a piece that slides away does not lose the pointer and flicker.
- **Two things go on for ever,** in the first four drawings of the evidence: the dashes of a callout run, and a ring goes out from what is to be looked at. They stop out of view.
- **A piece that is set down** comes from 18 px above in 420 ms with `--ease-lens` and is there after 180 ms. All need the same time, so a later piece is always above the one before it.
- **A slide** goes along an edge of the room. What it slides out of hides it: only what lies within its block is drawn.
- With less motion, and without a script, the drawings are complete from the beginning. The numbers and words of a card never wait for its drawing.

## 15. States

| State | What it shows | The next step |
|---|---|---|
| Loading | grey lines in the shape of what is coming, after 200 ms; a chart keeps its old lines until the new ones are there | |
| A company that we do not have | "We don't have Uber yet. MarketLens covers 50 US companies." | all companies, and up to three of the same sector |
| No match | the words that were typed: Nothing found for "xyz" | all companies |
| A data file cannot be loaded | a sentence with the name of the company | "Try again" |
| Not refreshed | "Not refreshed today", with the date of the newest data | |
| No data | a sentence with the reason, or a dash; never a zero | the filing itself |
| 404 | an empty lens, "Not found" | the companies, the filings |
| 429 | "Too many requests from your address. Try again in 7 s." with a countdown | "Try again", which works at any time |
| 500 | an empty lens, "This page could not be loaded" | "Try again", the companies, and the command that starts a stopped part |
| Updating, update failed | a small square before the line in the footer: `film` and pulsing, or `note` | it is tried again within the hour |

The first content of a page has no skeleton: a server component that streams would answer 200 before it knows that a company does not exist, and would hide
the content without JavaScript.

**Without JavaScript** the values, the tables, the links, the charts and the first part of every section can be read. A control that would do nothing is
not shown. The comparison of the app needs the browser, so it says that and leads to the companies. One page stays empty: that of an unknown company, such as
`/companies/ZZZZ`, because Next.js builds the answer to `notFound()` in the browser. It still answers 404, and any other unknown address is complete.
