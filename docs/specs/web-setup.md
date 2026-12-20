# Spec: W7b frontend setup

Status: plan approved by Savya, 2026-12-20.
Source: ADR-014, TRD sections 2, 7 ("UI"), 10 ("Network") and 11, `docs/specs/read-api.md` sections 4 and 5.

## 1. Scope

One page, a list of companies from `GET /v1/companies`, that proves the whole path: database, API, web server, Caddy, browser.

| Piece | Where |
|---|---|
| Next.js App Router, strict TypeScript, Tailwind, shadcn/ui defaults, eslint, Vitest | `web/` |
| Types generated from `tests/contract/openapi.json`, and a check that they are current | `web/lib/api/schema.d.ts` |
| `web` image and Compose service | `web/Dockerfile`, `docker-compose.yml` |
| Caddy routes | `ops/caddy/Caddyfile`, `docker-compose.yml` (profile `prod`) |
| The client address, read from Caddy only | `src/marketlens/api/rate_limit.py`, `core/config.py` |
| One Playwright test through Caddy, and the `web` CI job | `web/tests/e2e/`, `tests/seed_compose.py`, `.github/workflows/ci.yml` |

Not in scope: every other page (W8a), CORS, HTTPS, security headers, deployment and a check of SSE buffering (W8b-1 and W8b-2), Ask, accounts,
`npm audit` and Dependabot (there is no `security` CI job yet).

## 2. The client address

`client_ip` decides which bucket of the rate limit a request is counted in.

- `TRUSTED_PROXY_IPS`: a comma-separated list of addresses, empty by default. Single addresses, never ranges.
- The socket address is in the list: use the **last** entry of `X-Forwarded-For`, the one our proxy wrote. Caddy discards what the client
  sent and writes one entry, so last and only are the same; if a proxy appended instead, the entries before the last would be the client's.
- Anything else (no list, another peer, no header, an entry that is not an IP address): the socket address. A bad header never gets its own bucket.
- Uvicorn runs with `--no-proxy-headers`, because by default it rewrites the socket address itself for callers on 127.0.0.1. One place decides.

Caddy has a fixed address on its own Compose network, `edge`, shared with `web` and `api`. Trusting the subnet instead would trust `web`
and every request that enters through the published port of `api`, which arrives from the network's gateway.
`web` and Caddy are not on the default network, so neither can reach Postgres or Redis.

## 3. Routes

| Path | Goes to |
|---|---|
| `/v1/admin`, `/v1/admin/*` | 404 from Caddy; nothing is proxied |
| `/v1/*`, `/health` | `api:8000` |
| everything else, `/ready` and `/docs` included | `web:3000` |

The admin rule must also hold for spellings that the API would read as the same path (`/v1//admin`, `/v1/%61dmin`, `/v1/x/../admin`).

## 4. The web app

- **Boundary.** `web/` calls `/v1` and nothing else, and shares no code with Python. The contract is `tests/contract/openapi.json`.
- **Types.** `make openapi` writes the snapshot from the API, `make web-types` writes the types from the snapshot. A pytest test fails when
  the first is stale, `npm run types:check` when the second is.
- **Fetching.** `lib/api/client.ts` is a small typed `GET`. It returns the body or throws an `ApiError` made from the problem JSON. The base
  URL is `API_BASE_URL`, read on the server at run time: `http://api:8000` in Compose, `http://localhost:8000` otherwise.
- **Rendering.** On request, with the API's answer cached for 300 seconds, the same as its `Cache-Control`. The page is not prerendered,
  because an image build has no API to ask.
- **Rate limit.** Calls from the server side all come from the `web` container, so they share one bucket. With one cached URL that is at
  most one request in five minutes. W8a has many URLs and needs a decision before the filing viewer.

## 5. Versions

TypeScript 5.9 (`openapi-typescript` accepts only 5) and ESLint 9 (the plugins in `eslint-config-next` do not accept 10). Node 22 everywhere,
like the laptop; its support ends in April 2027.

## 6. Acceptance

- The Playwright test passes through Caddy in CI: the page lists companies, `/health` is 200, `/v1/admin/jobs` is 404.
- Two clients behind Caddy have two buckets; a client that sends its own `X-Forwarded-For` stays in its own, with or without Caddy.
- Changing the snapshot without the types fails CI.
- The memory of the `web` container is measured and recorded.
