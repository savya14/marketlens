# ADR-014: Next.js web frontend replaces Streamlit

- **Status:** Accepted
- **Date:** 2026-10-08
- **Deciders:** Savya
- **Supersedes:** ADR-006 (Streamlit UI). ADR-006 never had a file; it was a row in TRD section 12.

## Context

The product is now a public site: a landing page, per-company pages, a watchlist and sign-up. Its edge is answers grounded in filings, with
citations, and risk-factor changes. Streamlit has no real routing, no crawlable pages, little control over design, and keeps the JWT in
server-side session state. Nothing is sunk: `src/marketlens/ui/` holds only `__init__.py`, so the switch costs edits to documents, not code.

The change reverses two stated scopes, "No JavaScript frontend" in the PRD and the Streamlit open question. It does not touch "No
monetization": the site is free, sign-up exists only for the watchlist, and there is no paid tier.

## Options considered

| Option | Strengths | Why not chosen |
| --- | --- | --- |
| **Next.js (App Router) + TypeScript + Tailwind** (chosen) | SSR and ISR give crawlable company pages. Full design control. A typed client from our OpenAPI schema | A second language and toolchain; a larger review load against the "explain every line" rule |
| **Keep Streamlit** | Cheapest | An internal-tool look, no SEO, weak sign-up and session handling. This is the reason for superseding it |
| **Vite React SPA** | Simpler than Next.js | No server rendering, so company pages are not indexable; routing and caching would be ours to build |
| **Streamlit plus a static landing page** | Cheap polish | Two products that look different, and sign-up still lives in Streamlit |

## Decision

- **Stack.** Next.js App Router, TypeScript strict, Tailwind, shadcn/ui (components copied into the repo), Vitest and Playwright. Types
  come from FastAPI's OpenAPI schema through `openapi-typescript`; the SSE event union is typed by hand. The code lives in `web/`.
- **Boundary.** `web/` talks only to `/v1`. Server components call `http://api:8000` over the Docker network; the browser calls the
  same-origin `/v1`. There is no database access and no shared code, and `web` sits beside `mcp_server` as a peer client of the API.
- **Rendering.** Public pages (landing, company, risk changes, filing viewer) are SSR or ISR and anonymous, so they can be cached.
  Authenticated pages (watchlist, account) render on the client after the session is restored. There is no per-user SSR.
- **Streaming.** `POST /v1/qa/stream` is read with `fetch` and `ReadableStream`, because `EventSource` is GET-only. Answers render as
  Markdown with raw HTML disabled (TRD section 10).
- **Dependencies.** Approved: `next`, `react`, `react-dom`, `typescript`, `tailwindcss`, `openapi-typescript`, `vitest`,
  `@playwright/test`, `eslint`, and shadcn/ui components copied in. Anything else needs Savya's yes when it is first needed. That
  includes the packages the copied-in components import, a Markdown renderer for answers and a chart library for the financials.

### Auth

- **Credentials.** Email and password with Argon2id, as TRD section 10 says.
- **Access token.** A 15-minute JWT returned in the JSON body and kept in memory only. Never `localStorage`.
- **Refresh token.** 7 days, in an `HttpOnly; Secure; SameSite=Lax; Path=/v1/auth` cookie. It is stored hashed on the server, rotated on
  every use and revocable.
- **Session restore.** A page load calls `/v1/auth/refresh`.
- **Two-tab race.** Two tabs refreshing at once would trip rotation reuse detection. The client refreshes single-flight (Web Locks or
  BroadcastChannel), and the server accepts the just-rotated token for about 10 seconds. Presenting an older token revokes the token family.
- **CSRF.** Only `/v1/auth/refresh` and `/v1/auth/logout` read the cookie. They require a custom header and an `Origin` check. Every
  other endpoint authenticates by the `Authorization` header, so it is not cookie-borne.
- **Rejected: tokens in `localStorage`.** One XSS leaks both tokens.
- **Rejected for v1: a full BFF** that keeps both tokens in cookies and proxies every call through Next.js. More code and an extra hop.
  It stays the fallback if per-user SSR is wanted later.
- **API keys.** Unchanged, for MCP only.
- **Not in v1:** password reset and email verification. Both need an email sender, and TRD section 7 defers email to P2.

### CORS

- **Production is same-origin.** Caddy serves `/v1/*` and `/health` from `api` and everything else from `web`, so no CORS is involved.
- **Local development is same-origin too** (corrected 2026-12-20): `next dev` forwards `/v1/*` to the API. `ALLOWED_ORIGINS` is not built;
  only split hosting would need it, with an exact origin, never `*`.

### Deployment

| | VM + Caddy (chosen) | Vercel for `web` |
| --- | --- | --- |
| Origin and cookies | Same origin; simple cookies; no CORS | Cross-origin (subdomains are same-site, so cookies work, but CORS is needed). Preview URLs on `*.vercel.app` cannot authenticate |
| Deploy | The one existing pipeline (tag, pull, migrate, up, poll `/ready`, roll back) | A second pipeline and a second set of secrets |
| Streaming | Plain `reverse_proxy`; check Caddy's response buffering (`flush_interval -1`) | Proxying SSE through Vercel rewrites or functions is unverified |
| Memory | Adds a Node container to a 2 vCPU, 8 GB VM that already hosts Postgres and the reranker. Size unmeasured | Offloaded |
| Extras | No CDN; one region | CDN, PR previews, ISR managed |
| Resilience | If credits end or the VM is stopped when idle (TRD section 11), the whole site is down | Cached pages could outlive the VM |
| Terms | None | The Hobby tier is non-commercial (unverified) |

- **Rate limiting.** The anonymous Q&A limit is per IP, so the API trusts the forwarded client IP from Caddy only. Any server-side call
  to `/v1/qa` must forward the client IP.
- **CI.** A new `web` job runs typecheck, eslint, Vitest, build, a check that the generated types are current, and a Playwright smoke
  test against Compose. `npm audit` joins the security job, and Dependabot covers npm.

### API changes (approved with this ADR)

1. A refresh cookie, and `POST /v1/auth/logout` (TRD section 8 has none).
2. A section range or anchor parameter on `GET /v1/filings/{accession}/sections/{item}`, because the endpoint returns whole sections
   and the largest known is SO FY2018 Item 7 at 962,324 characters.
3. An endpoint for the latest risk-factor changes across the universe, for the landing page.
4. The trusted forwarded IP from Caddy.

## Consequences

**What this makes possible**
- **Crawlable pages** for companies, risk changes and filings, and a design that is ours.
- **A typed contract.** The web app breaks at build time when the API changes.

**What it costs**
- **A TypeScript review burden** against "explain every line". The core modules (EDGAR client, Item parser, hybrid search, risk matcher)
  are unaffected.
- **Two weeks of setup before W8** (W7b and W7c in TRD section 12) and a larger W8 and W10. The plan goes from 19 to 21 weeks, after the
  market-signal weeks (prices, indicators, charts, news sentiment, anomalies, screener, alert engine, Grafana) move to "After v1.0".
- **A second CI job and a Node container** on a VM with 8 GB of memory.
- **Admin and Evaluation pages are dropped.** FastAPI `/docs` and the README take their place.

**Documents changed:** the PRD (non-goals, screens, release table, open question), the TRD (sections 1, 2, 7, 10, 11 and 12) and
the decision log. CLAUDE.md needs nothing: `web/` is now in the TRD layout.

## Evidence

- **Verified:** `src/marketlens/ui/` holds only `__init__.py`. ADR-006 exists only as a row in the TRD.
- **Not verified:** stocksbrew.online was not opened, so its style is not part of this decision. Vercel's current streaming and
  duration limits and plan terms were not checked. The memory of a Node container on the VM is a guess to measure in W7b. All week
  figures are estimates at 10 to 12 hours a week, not measurements.

## Revisit when

- VM memory pressure shows up after `web` is added, PR previews or a CDN become worth having, or the VM credits end. `web` is a
  stateless container, so moving it means changing the API URL, CORS and the cookie domain.
- Per-user server rendering is wanted: then the BFF comes back.
- W7b and W7c take much longer than two weeks: re-estimate the plan from the real hours before W8.
- The market signals come back after v1.0: price and news redistribution (PRD section 7) must be settled before pages that show them go public.

## Update, 2026-10-12

The order of work changed (decision log, 2026-10-12): W7b stays before W8, but W7c (auth) moves after the public launch (W8b), because Ask, the filing viewer and the company page are public and anonymous. A read-API unit (W5a) comes first so the TypeScript types have a schema to be generated from. The re-estimate that this ADR attached to W7c now happens at the W8b checkpoint.

## Update, 2026-12-20

W7b built the setup (`docs/specs/web-setup.md`). Savya approved five more development packages: `@tailwindcss/postcss`, `eslint-config-next`, `@types/node`, `@types/react` and `@types/react-dom`. The image runs Next's standalone server instead of `next start`. Measured on the laptop, the `web` container uses 43 MiB after a start and 342 MiB after 2,000 page views. The staging deploy moved to W8b-1 and the SSE check to W8b-2. New question for W8a: server components all call the API from one address, so they share one bucket of the rate limit.

## Update, 2026-12-22

**There is no server** (decision log, "W8b-1: no server"), so the choice in "Deployment" between a VM and Vercel falls away: `web` runs beside the API on the user's own computer, behind Caddy, and a separate showcase site of finished pages goes on GitHub Pages.

- **Unchanged:** the stack, the boundary (`web/` talks only to `/v1`), one origin behind Caddy, and the pages already built.
- **Weaker than before:** the first reason for Next.js was crawlable company pages. Pages on a user's computer are not crawled; only the showcase is. Next.js stays because it is built and works, not because server rendering is still needed.
- **Open:** sign-up, sessions and the refresh cookie ("Auth") assumed a public site with many users. The spec of stage 4 decides what of it an app for one person needs.
