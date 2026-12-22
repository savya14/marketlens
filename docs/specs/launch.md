# Spec: W8b-1 public launch of the data site

Status: plan approved by Savya, 2026-12-21, as written: B2s for W8b-1, the CIK mapping deferred to W20, `ops/deploy.sh`,
`ops/backup.sh`, `ops/systemd/` and `locust` approved. Decisions: `docs/decision-log.md`, "W8b-1".
Source: TRD sections 10, 11 and 12 (W8b-1), ADR-014 ("Deployment"), `docs/specs/web-setup.md`, `docs/specs/web-pages.md` section 2,
STATUS "Open before deployment". Gate (PRD section 8): **a live URL and one measured p95 on the read endpoints.**

## 1. Scope

| Piece | Where |
|---|---|
| Migrations runnable from the image; the API with 2 workers on the VM | `Dockerfile`, `docker-compose.prod.yml` |
| The VM's Compose overrides: images from GHCR, only Caddy published, restart, log rotation, memory limits | `docker-compose.prod.yml` (in the TRD layout, not yet written) |
| HTTPS, security headers, access log, `noindex` while staging | `ops/caddy/Caddyfile` |
| Images built and pushed on a release tag | `.github/workflows/ci.yml`, a `build` job |
| Release and roll back | `ops/deploy.sh` (**new file, needs your yes**) |
| Nightly backup to object storage; a tested restore | `ops/backup.sh`, `ops/systemd/` (**new, needs your yes**), `make restore-check` |
| The `web` bucket safe from made-up accession numbers | `api/rate_limit.py` |
| Operator alerts: failed jobs, concept changes, stale filers | `core/config.py`, a small sender, two beat tasks in `workers/` |
| Load test of the read endpoints and the pages | `load/locustfile.py` (in the TRD layout); `locust` (**new dev package, needs your yes**) |

Not in scope: Ask, auth, chunking, prices, SSE (W8b-2), IPv6 (section 5), Grafana and Prometheus, the CI `security` job, the
predecessor/successor CIK mapping if you take the recommendation in section 7.

## 2. Decision 1: the VM, its cost, and the domain

**Memory, measured today on the laptop** (`docker stats`, idle, the whole stack): Postgres 387 MiB, worker-io 425, worker-cpu 334, api 272,
web 92 (342 after 2,000 page views, W7b), Caddy 31, Redis 20. About 1.6 GiB, 1.9 GiB with a warm `web`. A second uvicorn worker adds
about 250 MiB. Nothing in W8b-1 loads a model; the reranker and embedder arrive in W8b-2.

**Recommended: Azure B2s (2 vCPU, 4 GiB), Ubuntu 24.04 LTS, 64 GB Standard SSD, a 2 GiB swap file.** That leaves about 1.5 GiB of
headroom. Resize to B2ms (8 GiB) at W8b-2, when the models come; a resize is a reboot, not a rebuild. The TRD's "at least 8 GB" is
for the models, so this is a deviation for W8b-1 only.

| Monthly item (estimates, **not checked**: from memory of Azure's list prices) | B2s | B2ms |
|---|---|---|
| VM, Linux, pay as you go, running all month | about $30 | about $60 |
| 64 GB Standard SSD (E6) | about $5 | about $5 |
| Static public IPv4 | about $4 | about $4 |
| Blob storage for backups (a few GB, cool tier) | under $1 | under $1 |
| Outbound traffic (the first 100 GB a month are free) | $0 | $0 |
| **Total** | **about $40** | **about $70** |

**The problem:** the Azure for Students credit is $100 for 12 months (check what is left in the portal). At $40 a month it lasts about
**two and a half months**, to about mid-March, not to July. "Stop it when idle" (TRD 11) does not work for a public site. So:

- Launch on Azure as planned; nothing in the deploy is Azure-specific except the backup upload (section 4) and the firewall.
- **By mid-February, choose where it runs after the credit** (it is the PRD's open question "what may be spent per month"). Candidates
  to check, none verified: the GitHub Student Pack's DigitalOcean credit; Oracle Cloud's always-free ARM VM (free, but arm64 images and
  its capacity limits); a small paid VM (Hetzner, about EUR 5 to 8 a month). Moving is: new VM, restore the last backup, change DNS.
- Pick the region by price and by distance from you: Central India or South India against East US. Check both in the pricing calculator.

**Domain.** Recommended: buy a `.com` (or another TLD you like) at a registrar that sells at cost (Cloudflare Registrar, about $10 a
year), and use its DNS **without** Cloudflare's proxy: the proxy would hide visitors' addresses behind Cloudflare's and add another
proxy to trust. Free first-year domains (Student Pack) renew at full price, and a URL on a CV should not change. The name is yours to
choose; check that `marketlens` is not someone else's product first. Records: `A staging.<domain>` first, then `A <domain>` and
`www` at launch. **No AAAA record** (section 5).

## 3. Decision 2: how a release reaches the VM, and how a bad one is rolled back

The repository is public, so `git clone` needs no token on the VM. Neither do the images once their two GHCR packages are public: GitHub
creates a package private, so after the first tag Savya sets both to public (package settings, "Change visibility").

- **Build.** A new CI job, `build`, on tags `v*` only and after `lint`, `test` and `web` have passed on that tag: builds both images
  (`app` for all Python services, and `web`) with plain `docker build`, without a layer cache because GitHub does not let one tag read
  another's (corrected 2026-12-22), and pushes them to `ghcr.io/savya14/marketlens-{app,web}:<tag>`. Only on tags, to keep it simple and storage
  small. (The TRD also builds on every merge to `main`; not needed yet.)
- **Deploy.** `ops/deploy.sh <tag>`, run on the VM by you over SSH. It:
  1. records the tag now running (`.release`);
  2. `git fetch --tags && git checkout <tag>` in `/opt/marketlens`, so the Compose files and the Caddyfile match the images;
  3. `docker compose pull`;
  4. takes a `pg_dump` into `/opt/marketlens/backups/pre-<tag>.dump` (kept for the last 3 releases);
  5. `alembic upgrade head` in a one-off `api` container (needs `alembic/` and `alembic.ini` in the image: a change to the Dockerfile);
  6. `docker compose up -d --wait`, then a restart of Caddy, which reads its Caddyfile only at a start;
  7. checks: `/ready` from inside `api`, and through Caddy: `/health`, `/`, `/companies/NVDA`, `/v1/companies` all 200, `/v1/admin/jobs` 404;
  8. on any failure: checks out the old tag and runs `up -d --wait` again with the old images, then exits non-zero.
  Going back by hand is `ops/deploy.sh <old tag> --no-migrate`: the old image does not know newer migrations, so Alembic would refuse.
- **The rule that makes rollback safe:** a migration may only add (tables, nullable columns, indexes), so the previous release still
  runs on the new schema. A migration that removes or renames is split over two releases. If a release ever has to go back across a
  migration that is not additive, restore `pre-<tag>.dump`; the steps are in section 13.
- **Rejected for now: the TRD's `deploy` job in GitHub Actions** (SSH from GitHub with a manual approval). It needs a private SSH key in
  GitHub secrets and the VM's SSH port open to GitHub's runners. The script is the same one that job would run, so it can come later
  (W8b-2) without rework. This is a deviation from TRD 11 that I'd record in the decision log.
- **Release names:** `v0.2.0-rc.1`, `-rc.2` on staging; `v0.2.0` at launch.

## 4. Durability: backups and a tested restore

TRD 10: a nightly `pg_dump` to object storage, 7 daily and 4 weekly copies, a restore tested once a month.

- `ops/backup.sh`, from a systemd timer at 05:30 UTC (after the 04:00 and 04:30 facts jobs): `pg_dump -Fc` inside the `postgres`
  container, a small JSON beside it with the row count of every table, then both uploaded to an Azure Blob container under `daily/`,
  and on Sundays also `weekly/`.
- **The VM can write backups but not delete them:** it holds a SAS token for that container with "create" only, which cannot overwrite either (corrected 2026-12-22: the plan said
  create and write, and write may overwrite). Retention is a
  lifecycle rule on the storage account (`daily/` deleted after 7 days, `weekly/` after 28), so a broken or compromised VM cannot remove
  old copies.
- Upload with `curl` and the Blob REST API (a PUT with the SAS URL), so no Azure CLI on the VM.
- A failed backup sends an alert (section 6).
- **Restore check:** `make restore-check FILE=<dump>` on the laptop: restores into a throwaway Postgres container (same pinned image,
  with TimescaleDB's `timescaledb_pre_restore()` and `post_restore()`), runs `alembic current`, and compares every table's row count
  with the JSON. Done once in W8b-1 with a real nightly copy, then monthly (a line in STATUS).
- **First data:** a `pg_dump -Fc` of the laptop (462 MB), copied with `scp`, restored the same way. From then on **the VM is the
  source of truth** and the laptop is for development. The raw filings (6 GB) stay on the laptop; the VM downloads only new ones.

## 5. Decision 4: does Caddy see visitors' real addresses?

- **IPv4.** Docker publishes Caddy's ports through iptables NAT, which keeps the source address. Checked on staging:
  1. From home Wi-Fi, and from your phone on mobile data with Wi-Fi off, open the site and `/v1/companies`. Note each device's address
     from `https://api.ipify.org`.
  2. On the VM: both addresses appear as `remote_ip` in Caddy's access log, and as buckets in Redis
     (`redis-cli --scan --pattern 'marketlens:ratelimit:public:*'`). Neither is a `172.x` address.
  3. From the laptop, 130 quick requests to `/v1/companies`: 429 after 120, while the phone still gets 200.
- **IPv6: not at launch.** Azure VNets are IPv4-only unless set up dual-stack, and without IPv6 on the Docker network an IPv6 visitor
  would arrive through `docker-proxy` with the gateway's address, all in one bucket. So: no AAAA record, and step 4 of the check is
  `dig AAAA <domain>` returning nothing. Before IPv6 is ever turned on: IPv6 on the `edge` network, and IPv6 buckets per /64 instead of
  per address (one home gets a whole /64, so per-address buckets are free for the taking).
- **A known limit to write down:** many Indian mobile users share one IPv4 address through their carrier's NAT, so they share a bucket.
  It matters little now, because pages are rendered by `web` from its own bucket; only later section windows and comparisons are counted
  per visitor.

## 6. Decision 3: where alerts go

Two things, because the VM cannot report its own death:

- **From inside: one webhook, `ALERT_WEBHOOK_URL`** (a secret in `.env`; empty means alerts are only logged). Recommended target: a
  **Discord channel webhook**, which is one URL, no bot, and pushes to your phone. A Telegram bot is the alternative (a bot token and a
  chat id). The sender is one small function, so the target can change later.
  - Hourly beat task (`alert_jobs`, at :20): `job_runs` that failed in the last week and were not reported yet, each with its type, params
    and error; and finished facts jobs whose stats count `concept_choice_changed`.
  - Daily beat task (`alert_stale_filers`, 06:30): universe companies with no new 10-K or 10-Q in 120 days, repeated weekly while it lasts.
  - Built 2026-12-22 in `workers/operator_alerts.py`, with two changes from the plan. **Every alerted job is remembered in Redis, not the
    last id:** jobs do not finish in the order of their ids, so a slow job that fails after a newer one would never be reported. **One
    message a run with a line per alert** (10 lines, then a count), not one message each: when the SEC blocks us all 50 facts jobs fail at
    once, and Discord refuses a burst. A message that could not be sent is found again by the next run.
  - The two tasks leave no `job_runs` row: a webhook that is down would otherwise add a failure every hour to the next message.
  - **120 days is a little short.** Since 2019, 21 of the 1,543 gaps between two filings of a universe company were longer (11 companies;
    COST nearly every October), the longest 132 days: about three false alerts a year. At 135 there would have been none.
  - `ops/backup.sh` posts on failure.
- **From outside: UptimeRobot's free plan** (a new account, yours): an HTTPS check of `/health` and of `/companies/NVDA` every 5 minutes,
  alerting by email and its app. It also warns when the certificate is close to expiry.
- Not built: the TRD's Prometheus alerts (failure rate, lag, 5xx rate, disk). Disk: `ops/backup.sh` also posts when the disk is over 80%.
- **What these alerts cannot see.** A job whose process was killed (out of memory) stays `running`, which is not `failed`; for a facts job
  this also blocks the company, because the refresh finds the row and queues no new job. And both checks run on `beat` and `worker-io`, so
  they say nothing when one of those is down.

To see it work on staging, a facts job for a company that does not exist, which fails before it asks the SEC anything (`COMPOSE_FILE` and
`RELEASE` as in section 13). The message arrives within seconds; the failed row stays in `job_runs`:

```bash
JOB="$(docker compose exec -T postgres sh -c 'psql -qAt -U "$POSTGRES_USER" "$POSTGRES_DB"' <<'SQL'
insert into job_runs (job_type, params, stats, attempt)
values ('company_facts', '{"ticker": "ZZZZ"}', '{}', 0) returning id;
SQL
)"
call() { docker compose exec -T worker-io celery -A marketlens.workers.celery_app call "$@"; }
call marketlens.ingest_company_facts --args="[$JOB]"
sleep 10
call marketlens.alert_jobs
```

## 7. The predecessor/successor CIK mapping

STATUS lists it before deployment. **Recommendation: build the 120-day check now (section 6), and defer the mapping to W20.**

- No universe company needs it today: XOM was replaced by MPC on 2026-10-03.
- The mapping is not small. CIKs come from the SEC's ticker map and are never typed by hand (`universe.yaml`); a predecessor CIK has no
  SEC source, so it would be the first hand-typed CIK, with its own check. Discover and facts would read two CIKs per company, and the
  concept choice per metric could differ between the two.
- The 120-day check finds exactly the case the mapping is for, and at 500 companies (W20) such cases become likely, so the mapping is
  designed there with real examples.

If you want it in W8b-1 anyway, it gets its own short spec first.

## 8. Decision 5: made-up accession numbers and the `web` bucket

Today a made-up accession number of the right form costs one call from `web`'s bucket (1,200 a minute, shared by every visitor's pages),
because a 404 is not cached. About 20 such requests a second empty it, and pages not in the cache then fail for everyone.

**Recommended: a 404 answered to `web` is not counted in its bucket.** The token is taken before the handler runs, as now, and given
back when the answer is a 404 and the caller is `web` (known by its socket address, as now; no header). A real filing is unaffected; a
made-up one costs one indexed lookup of about a millisecond and nothing from the bucket. The load test runs real pages while another
client sends made-up numbers, and the real pages' p95 is compared with and without it. (Built 2026-12-22.)

**Still open, for the load test to settle: real numbers can empty the bucket too.** The API also has the 5,267 listed 8-Ks, and `web`
shows a page for each, though no page links to them; `web-pages.md` section 2 counted only the 1,593 10-Ks and 10-Qs. Each page is cached
for five minutes, so 6,860 filings can cost up to 1,372 calls a minute, more than the 1,200. Checked with a limit of 60: of 100 8-K pages
40 failed, and so did the next company page. A limit of about 2,000 a minute would cover every page there is; whether the VM carries that
(the target of 50 requests a second is 3,000 a minute) is what the load test shows.

Rejected:
- **A rate limit in Caddy per visitor address.** The right general defence, but Caddy has none built in: it needs a third-party module
  (`caddy-ratelimit`) and a custom Caddy image. Worth reconsidering if the load test shows Caddy or `web` saturating.
- **`web` forwards the visitor's address and the API charges the visitor too.** Next.js may put request headers into its fetch cache
  key, which would give every visitor their own cache copy; not verified, and it adds trust in a second header.
- **Caching 404s in `web`.** Does not help: an attacker never repeats a number.

## 9. HTTPS, headers and the Caddyfile

- The site address comes from `{$SITE_ADDRESS}`: `:80` locally (`make site-up` keeps working on 8080), `staging.<domain>` and later
  `<domain>, www.<domain>` on the VM. Caddy gets the certificates from Let's Encrypt by itself; its `/data` goes on a named volume so
  restarts do not ask again. `www` redirects to the bare domain.
- Headers on every answer: `Strict-Transport-Security: max-age=86400` at first (raised to a year after a week without problems, no
  `preload`); `X-Content-Type-Options: nosniff`; `Referrer-Policy: strict-origin-when-cross-origin`; `Permissions-Policy` with camera,
  microphone and geolocation off; `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self'
  'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src
  'none'`; the `Server` header removed.
  - `'unsafe-inline'` for scripts because Next.js writes inline scripts; nonces need middleware on every page. Acceptable while every page
    shows only our data and filing text rendered as text. Revisit in W8, before answers render Markdown.
- While staging: `X-Robots-Tag: noindex`, removed at launch.
- Access log: JSON to stdout, rotated by Docker (`json-file`, 3 files of 10 MB), so addresses are kept for a few days only.

## 10. Load test (the gate)

- `load/locustfile.py`, two user classes. **Browsing** (through Caddy, over HTTPS): landing, a company, its financials, a comparison, a
  filing and a second window of a section, spread over all 50 companies and real accession numbers read from `/v1/filings` at start.
  **API** (`/v1` routes directly through Caddy). A third, off by default: made-up accession numbers (section 8).
- Target from TRD 10: **p95 at or under 200 ms at 50 requests a second** on the read endpoints.
- Locust runs from the laptop against staging; the laptop-to-VM round trip is measured and reported beside it. During a run,
  `PUBLIC_RATE_LIMIT_PER_MINUTE` is raised on staging (the limit is per address, and all of Locust is one address), and set back after; a
  separate check shows the 121st request gets a 429.
- **Before and after:** measure, profile the worst route, fix one bottleneck, measure again. The first candidate, already known: the API
  runs one uvicorn worker today and the TRD wants 2 on the VM. The table goes in the decision log.

## 11. Order of work

Each code step is one commit on a branch from `main`; the operations steps are commands I give you and you run.

| # | Step | Who |
|---|---|---|
| 1 | Dockerfile: `alembic/` in the image; prod command with 2 uvicorn workers | code |
| 2 | `docker-compose.prod.yml` | code |
| 3 | Caddyfile: site address, HTTPS, headers, access log, `noindex` switch | code |
| 4 | CI `build` job on tags | code |
| 5 | `ops/deploy.sh` with rollback | code |
| 6 | `ops/backup.sh`, systemd timer, `make restore-check` | code |
| 7 | `web`'s 404s not counted, with tests | code |
| 8 | `ALERT_WEBHOOK_URL`, failed-jobs and stale-filers tasks, beat entries, tests | code |
| 9 | `load/locustfile.py` and `locust` | code |
| A | Accounts and resources: VM, firewall, domain, storage account, Discord webhook, UptimeRobot | you, with my exact steps |
| B | VM set-up: Docker, swap, unattended upgrades, `/opt/marketlens`, `.env`; restore the laptop's dump | you, my commands |
| C | Tag `v0.2.0-rc.1`, deploy to `staging.<domain>`; the address check (section 5); backup and restore check | you, my commands |
| D | Start `beat` on the VM; watch one nightly chain, the first against the live SEC with its third step | you |
| E | Load test, fix one bottleneck, test again | both |
| F | Tag `v0.2.0`: main domain, `noindex` off; decision log, STATUS, TRD 11 and ADR-014 updated | both |

**Rough timing** at 10 to 12 hours a week: steps 1 to 6 and A to B by 2027-01-04; C and 7 to 8 by 01-11; D, 9 and E by 01-18; F by
01-25. Tight but possible; if it slips, step 9's third user class and the IPv4 burst test are the first to give.

## 12. Acceptance

- `https://<domain>` serves the site over HTTPS with the headers of section 9; `/v1/admin/*` is 404 from outside.
- A deploy of a new tag and a rollback to the old one have both been run on the VM.
- A nightly backup exists in Blob storage and `make restore-check` passed on it.
- A failed job, made on purpose on staging, reaches the webhook; UptimeRobot reports the site up.
- The address check of section 5 passed and is written down.
- The load test table: p95 per route at 50 requests a second, before and after one fix. **Gate: the live URL and that p95.**
- `make lint`, `make test` and the `web` job pass.

## 13. Restoring a dump on the VM

For the first data (step B), for a disaster, and for going back across a migration that did more than add. The old database is kept under
another name until you drop it. Set the first two lines; before the first deploy there is no `.release`, so write the tag itself.

```bash
cd /opt/marketlens
export RELEASE="$(cat .release)" DUMP=backups/pre-v0.2.0.dump
export COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml COMPOSE_PROFILES=prod,scheduler
pg() { docker compose exec -T postgres sh -c "$1"; }

docker compose up -d --wait postgres
docker compose stop caddy web api worker-io worker-cpu beat
pg 'createdb -U "$POSTGRES_USER" restored'
pg 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d restored -c "create extension if not exists timescaledb" -c "select timescaledb_pre_restore()"'
pg 'pg_restore --no-owner --exit-on-error -U "$POSTGRES_USER" -d restored' < "$DUMP"
pg 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d restored -c "select timescaledb_post_restore()" -c "analyze"'
pg 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c "alter database \"$POSTGRES_DB\" rename to before_restore" -c "alter database restored rename to \"$POSTGRES_DB\""'
```

Run them one at a time and stop at the first error: until the last one, the old database is untouched. Then start the site with
`ops/deploy.sh <tag>` (with `--no-migrate` when going back to an older release). When all is well:
`pg 'dropdb -U "$POSTGRES_USER" before_restore'`.
