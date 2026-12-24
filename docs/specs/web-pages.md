# Spec: W8a the data site's pages

Status: plan approved by Savya and built, 2026-12-20. Measurements: `docs/decision-log.md`, "W8a". Changed by the redesign and its rebuild, 2026-12-23
and 24: a page for all filings, charts, a sidebar with the sectors, and the search on every page. Changed again on 2026-12-24: `/` is a dashboard, a company
page has two sentences and quarters, and one search finds a company by the names that people use. How it looks and behaves is in `docs/specs/web-design.md`; this file says what each page has and who asks for it.
Source: PRD F4 and "Screens", TRD sections 7 ("UI"), 8 and 12, `docs/specs/read-api.md` sections 4 and 5, `docs/specs/web-setup.md`.

## 1. Scope

Six public pages over `/v1`, and the four backend changes they need.

| Piece | Where |
|---|---|
| `sic`, `industry` and `exchange` of every company | `ingestion/company_master.py` |
| A rate-limit bucket of its own for the `web` container | `api/rate_limit.py`, `core/config.py`, `docker-compose.yml` |
| Where paragraphs start in a section: stored, then served | migration `0007`, `ingestion/sections.py`, `api/routers/filings.py` |
| `/v1` in the browser during development | `web/next.config.ts` |
| The pages | `web/app/`, `web/components/`, `web/lib/` |

Not in scope: Ask, accounts, risk changes, margins, growth and free cash flow (FR-4.2: a later step in the API, where the arithmetic is exact), the text
of 8-K filings (they are listed, and link to sec.gov), SEO and the legal page (W19), HTTPS, security headers and deployment (W8b-1). No new package:
the charts are SVG written by hand.

## 2. Who fetches what

The server fetches from a fixed set of URLs. What is built from a visitor's input is fetched by the browser, from the visitor's own bucket.

| Fetched by | What | Distinct URLs |
|---|---|---|
| Server | the company list, the latest filings, and the first page of `/filings` for each of its four filters | 6 |
| Server | the newest revenue of every company, to choose the four large companies of the same sector for the tab "Compare": comparisons of five companies, always the same | 10 |
| Server | a company's profile, its filings, its annual and quarterly financials. The annual ones of all 50 are also what `/` shows | 4 x 50 |
| Server | a company's financials of up to ten years, by year and by quarter: an empty row says whether the company has the metric elsewhere | 2 x 50 |
| Server | a filing, and the first window of each of its sections | 1,593 + 3,915 |
| Browser | the later windows of a section; the financials of a company that is added to a chart; further pages of `/filings` | unbounded |
| Browser | the company list, once, for the sidebar and the search; how old the data is | 2 |
| Nobody | every search for a company, the sorting and the filter by sector: they work on the 50 companies already on the page | 0 |
| Nobody | `/healthcheck`: Docker asks it every ten seconds, and it must not depend on the API | 0 |

- **The bucket of `web`.** A request whose **socket** address is in `WEB_SERVER_IPS` is counted under `WEB_RATE_LIMIT_PER_MINUTE` (1,200)
  and not `PUBLIC_RATE_LIMIT_PER_MINUTE` (120). Compose gives `web` the fixed address 172.30.50.11. No header takes part: a visitor behind
  Caddy who claims that address is still a visitor. 1,200 a minute is 40% of TRD 10's 50 requests a second; reading every URL above once
  takes about five minutes. The load test of W8b-1 ran with a raised limit, so it says nothing about it; one person who opens all 152 pages of
  a freshly started app causes 252 of these requests (2026-12-23, before `/` had its ten comparisons).
- **When the figures of one company cannot be loaded, the table on `/` has no figures at all,** and says so with a button to try again. A dash would say that a company has none.
- **`/` shows itself while the figures load:** the names of all companies are there at once. With an empty cache it takes 118 to 420 ms, with a full one 24 to 34 ms (production build, 2026-12-24).
- **The filter of `/filings`** is one of three words or nothing. Whatever else is in the address is ignored and never reaches the API. A sector or a company in the address that does not exist is ignored too.
- **What people type** into a search is never sent. In the address it stands behind the `#`, which browsers do not send.
- **The app prepares a page when its link is pressed,** not when the pointer comes near, because a browser has 120 requests a minute. The public site has files and no limit, so there the pointer or the focus is enough.
- **The sidebar never asks for the companies while a page is rendered:** the image is built without an API, and the "not found" page is built with the
  sidebar.
- **Made-up accession numbers** cost nothing from that bucket: a 404 answered to `web` is not counted (since W8b-1, `launch.md` section 8,
  which also says why the limit stays although the table above leaves out the 5,267 8-Ks). Addresses that cannot be an accession number or a
  ticker are refused without a call. Pages already in the cache keep working.
- **Caching.** Server fetches are reused for 300 seconds, section windows for a day, the API's own `max-age`.

## 3. `/v1` from the browser

The browser always asks its own origin for `/v1/...`. In production that is Caddy. Under `next dev` only, Next forwards `/v1/*` to
`API_BASE_URL`; the rule is not in a production build. So there is no CORS code, and `ALLOWED_ORIGINS` is not built. Port 3000 of Compose
has no `/v1`: look at the built site on 8080.

## 4. Company profile fields

The company sync reads each company's SEC submissions file for `fiscal_year_end`; the same file has the rest.

| Column | From | Rule |
|---|---|---|
| `sic` | `sic` | four digits, else left alone |
| `industry` | `sicDescription` | text, runs of spaces made one |
| `exchange` | `exchanges` | the entry at the position of our ticker in `tickers`; the lists must have the same length |

Like the fiscal year end: written when the SEC gives a value, never cleared when it does not. The SEC's names can be dated (Netflix is
"Services-Video Tape Rental"), so the page calls the field "SEC industry" and shows our sector first.

## 5. Paragraphs

The text of a section is one line: `visible_text` turns all white space into single spaces. The parser's offsets depend on that, and the
parser is frozen, so the text stays and the positions are stored beside it.

- `filing_sections.paragraph_starts` (`integer[]`, null until computed): offsets in `text`, ascending, the first always 0.
- They come from `visible_text_and_blocks`, whose blocks are paragraphs, headings, list items and table cells. Two kinds of block continue
  the line before them: a cell with a value (at most 20 characters, with a digit or without letters) after a block of at most 100
  characters, and whatever follows a lone bullet. So a table row reads as one line, "Revenue $ 130,497 $ 60,922 Up 114%". Columns are not
  aligned and a heading of several cells can break; the page links to the original on sec.gov.
- `GET /v1/filings/{accession}/sections/{item}` returns `paragraph_starts` relative to the window: those inside it. A window that starts in
  the middle of a paragraph has no 0. Null when they are not stored. `SECTION_SHAPE` goes to 2, so old copies are refreshed.
- `PARSER_VERSION` does not change, because no section does. Existing rows are filled by `make parse-sections ARGS="--all"`.

## 6. Pages

Every page has the same sidebar (the search with ⌘K or Ctrl K; Dashboard, Filings, Compare; every sector with its number of companies; the theme), which
is a bar with a drawer below 1024 px, and the same footer: "Research only, not investment advice.", and since W8b-1 a line that says how old the data
is (`launch.md` 5.1).

| Path | Shows |
|---|---|
| `/?metric=&tickers=&sector=#q=` | The dashboard: four figures; a chart of one metric for up to five companies; all companies as a table with six metrics and a line of five years of revenue, with a search, a filter by sector and sorting; the 10 newest reports |
| `/filings?form=` | Every filing, newest first and by day: 10-K and 10-Q, or one of `10-K`, `10-Q` and `8-K`. 50 at a time |
| `/companies/[ticker]` | The readable name, the ticker, sector and exchange; one sentence with the newest yearly revenue and one with the newest quarter; six metrics as charts and as a table, by year or by quarter; the newest 10-K and 10-Q with their sections; all its 10-Ks and 10-Qs; "Company details": the SEC's name, industry, SIC code, fiscal year end |
| `/companies/[ticker]/financials?period=&metric=` | The 18 metrics in four groups for five years, or `quarterly` for two; a chart of one of them, revenue without `metric`; the table to copy, and as a CSV file with the exact values and their sources. On a phone the table has its full height, and each group repeats the periods. A metric that the company never has is one quiet row that says so |
| `/compare?tickers=&metric=&period=` | One metric for up to five companies, as lines and as a table. The choice is in the URL. When it names more than five companies, or some that we do not have, a line says which are left out |
| `/filings/[accession]?item=` | The filing, its sections, the text of one, and a search in it. Without `item`: the first section |

- **The public site also has `/sectors/[sector]`, one page for each of the 11 sectors** (2026-12-24). The sidebar, the list of companies and the company pages lead there; the app has no
  such page, and its sidebar filters the table. From top to bottom: what the sector is; who has the largest revenue and net income; the companies as towers with a list of all values, for each of
  the six key metrics; what each company does, with links into its newest annual report; the chart over the years with the five largest; how to read the figures; the newest reports; the other sectors.
  A sector with one company shows its years instead. A value from an earlier year than the other figures of its company is not in the order, and a line says so.
- **The texts of these pages** are in `web/showcase/lib/sectors.ts`, written by us. Every product that they name is in the newest annual report of its company. A test fails if a sector or a company has no text.
- **Columns are matched by fiscal year and period, never by position**: a metric can lack a year that another has. In a comparison the
  companies' years end on different days, so each value shows its period end.
- **Every value links to its source filing,** opens a receipt with where it comes from (`web-design.md` 8), and carries a mark when it is derived (a quarter computed from longer periods), restated,
  or a share count taken on another date (PRD F4, acceptance).
- **Numbers** are handed to `Intl.NumberFormat` as strings, which formats decimals exactly; they are never parsed to a float. Dollars and
  shares are shown in millions, per-share values with 2 to 4 decimals.
- **The viewer** gets the first 20,000 characters with the page; "Load more" asks for 50,000 at a time with the API's `next_offset`. An Item
  without text says why, from `item_statuses`.
- **Names.** `web/lib/company-names.ts` has the readable name of each company and the other names that people use ("Google", "BofA", "J&J"). A company without an entry
  shows the SEC's name. A new company of `config/universe.yaml` needs an entry there: a test fails without it.
- **A company that we do not have.** `web/lib/companies-not-covered.ts` has 139 well-known ones, so that the answer is "We don't have Uber yet" and names companies of the same sector. A test fails
  when one of them joins the universe. An address is answered like the search: `/companies/APPLE` says "Did you mean: Apple".
- **Printing** a company page or its financials gives the page without bar, sidebar and buttons, and lists the filings with their addresses.
- **Errors.** An unknown ticker or accession number is the not-found page with a 404. Next.js builds that page in the browser, so without JavaScript it stays
  empty; any other unknown address is complete without it. In the browser a 429 says how long to wait, and the
  request can be repeated.

## 7. Acceptance

- Playwright through Caddy: search, a company, its financials, a comparison and a long section read to its second window.
- `web` can make more than 120 calls a minute; a visitor cannot, whatever headers they send.
- All 50 companies have `sic`, `industry` and `exchange`; every stored section has `paragraph_starts`.
- `make lint`, `make test` and the `web` job's checks pass.
- Since the redesign, also in a browser: a receipt by mouse, keyboard and finger; the search of the bar; the filter of `/filings`; the theme after a reload;
  the pages without JavaScript.
- Two of these tests need Caddy and fail against `next dev`: "every kind of answer carries the security headers" (`headers.spec.ts`) and "one origin serves
  the site and the API, and never the admin routes" (`smoke.spec.ts`).
- Against `next dev`, the pages and all browsers of the tests are one visitor to the API. A second run within the same minute can reach the limit of 120
  requests, and then a test finds "Too many requests" where it looks for text. Wait a minute between two runs.
