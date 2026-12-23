# Spec: W8a the data site's pages

Status: plan approved by Savya and built, 2026-12-20. Measurements: `docs/decision-log.md`, "W8a".
Source: PRD F4 and "Screens", TRD sections 7 ("UI"), 8 and 12, `docs/specs/read-api.md` sections 4 and 5, `docs/specs/web-setup.md`.

## 1. Scope

Five public pages over `/v1`, and the four backend changes they need.

| Piece | Where |
|---|---|
| `sic`, `industry` and `exchange` of every company | `ingestion/company_master.py` |
| A rate-limit bucket of its own for the `web` container | `api/rate_limit.py`, `core/config.py`, `docker-compose.yml` |
| Where paragraphs start in a section: stored, then served | migration `0007`, `ingestion/sections.py`, `api/routers/filings.py` |
| `/v1` in the browser during development | `web/next.config.ts` |
| The pages | `web/app/`, `web/components/`, `web/lib/` |

Not in scope: Ask, accounts, risk changes, charts (PRD lists one on Financials; the library needs Savya's approval), margins, growth and free
cash flow (FR-4.2: a later step in the API, where the arithmetic is exact), 8-K filings, SEO and the legal page (W19), HTTPS, security
headers and deployment (W8b-1). No new package.

## 2. Who fetches what

The server fetches from a fixed set of URLs. What is built from a visitor's input is fetched by the browser, from the visitor's own bucket.

| Fetched by | What | Distinct URLs |
|---|---|---|
| Server | the company list and the latest filings | 2 |
| Server | a company's profile, its filings, its annual and quarterly financials | 4 x 50 |
| Server | a filing, and the first window of each of its sections | 1,593 + 3,915 |
| Browser | the later windows of a section; a comparison | unbounded |
| Nobody | company search: it filters the 50 companies already on the page | 0 |

- **The bucket of `web`.** A request whose **socket** address is in `WEB_SERVER_IPS` is counted under `WEB_RATE_LIMIT_PER_MINUTE` (1,200)
  and not `PUBLIC_RATE_LIMIT_PER_MINUTE` (120). Compose gives `web` the fixed address 172.30.50.11. No header takes part: a visitor behind
  Caddy who claims that address is still a visitor. 1,200 a minute is 40% of TRD 10's 50 requests a second; reading every URL above once
  takes about five minutes. The load test of W8b-1 ran with a raised limit, so it says nothing about it; one person who opens all 152 pages of
  a freshly started app causes 252 of these requests (2026-12-23).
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

Every page has the same header (name, Companies, Compare) and footer: "Research only, not investment advice.", and
since W8b-1 a line that says how old the data is (`launch.md` 5.1).

| Path | Shows |
|---|---|
| `/` | Search by the start of a ticker or any part of a name; the companies; the 20 latest 10-K and 10-Q filings |
| `/companies/[ticker]` | Name, sector, SEC industry, exchange, fiscal year end; six metrics that every company has, for five years; all its 10-Ks and 10-Qs |
| `/companies/[ticker]/financials?period=` | The 18 metrics for five years, or `quarterly` for two |
| `/compare?tickers=&metric=&period=` | One metric for up to five companies. The choice is in the URL |
| `/filings/[accession]?item=` | The filing, its sections, the text of one. Without `item`: the first section |

- **Columns are matched by fiscal year and period, never by position**: a metric can lack a year that another has. In a comparison the
  companies' years end on different days, so each value shows its period end.
- **Every value links to its source filing** and carries a mark when it is derived (a quarter computed from longer periods), restated,
  or a share count taken on another date (PRD F4, acceptance).
- **Numbers** are handed to `Intl.NumberFormat` as strings, which formats decimals exactly; they are never parsed to a float. Dollars and
  shares are shown in millions, per-share values with 2 to 4 decimals.
- **The viewer** gets the first 20,000 characters with the page; "Load more" asks for 50,000 at a time with the API's `next_offset`. An Item
  without text says why, from `item_statuses`.
- **Errors.** An unknown ticker or accession number is the not-found page with a 404. In the browser a 429 says how long to wait, and the
  request can be repeated.

## 7. Acceptance

- Playwright through Caddy: search, a company, its financials, a comparison and a long section read to its second window.
- `web` can make more than 120 calls a minute; a visitor cannot, whatever headers they send.
- All 50 companies have `sic`, `industry` and `exchange`; every stored section has `paragraph_starts`.
- `make lint`, `make test` and the `web` job's checks pass.
