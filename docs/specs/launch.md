# Spec: W8b-1 launch without a server

Status: **architecture approved by Savya, 2026-12-22.** It replaces the plan of 2026-12-21 around an Azure VM (last version: commit
`edf18a9`), which went against Savya's decision of 2026-12-20 not to pay for cloud. Not approved yet: the open decisions of section 13,
and the new files each step of section 11 names. Every code step still starts with a short plan and a yes.
Source: decision log "W8b-1: no server" (2026-12-22), TRD sections 10 to 12, `docs/specs/web-pages.md`.
Markers: [Measured], [GitHub docs] (read on 2026-12-22), [Not tested].

## 1. What launches

Two things, both free. No server, no paid domain, no monthly bill.

| | Showcase website | The full app |
|---|---|---|
| Where | GitHub Pages, public, HTTPS from GitHub | The user's own computer, in Docker |
| What | A video, three demos with real data, how to install | Every page and the API, over the whole database |
| Backend | None: finished pages and files | Postgres, Redis, API, workers, `web`, Caddy |
| Updated by | A daily GitHub Actions job | The app itself, when it opens |

```text
GitHub (free)
├── Code
├── Release: app images + database file ──► User's computer (Docker): the full app
├── Daily job: refreshes the demos
└── GitHub Pages: video, three demos, how to install
```

**What this does not give:** the backend is not live on the internet. It can be installed and run, and that is the claim to make.

Not in scope: Ask, auth, chunking, prices, the crash-recovery design (section 13), a server of any kind.

## 2. The full app on the user's computer

**Installing** (built, `ops/install.sh`), on macOS and Linux:

```
curl -fsSL https://github.com/savya14/marketlens/releases/latest/download/install.sh | bash
```

1. checks that Docker runs and has 2 GB of memory, that 7 GB of disk are free and that the port is;
2. makes `~/marketlens` with an `.env`: random passwords, made on that computer, never printed, readable by that user only;
3. asks for a contact address for the SEC (below), which may be left empty. It asks the terminal, because its input is the script itself;
   without a terminal it asks nothing;
4. downloads the two Compose files and the Caddyfile of the release, and Docker pulls the images;
5. if there is no database yet, downloads its file, checks the checksum and restores it under the name `incoming`, which gets the real
   name only when it is complete. An existing database is never replaced, and one that cannot be asked is not taken for an empty one;
6. runs `alembic upgrade head`, starts the app, opens its first page and prints the address and how to stop, start and delete the app.

Running it again is safe: it finishes what is missing. Updating to a newer release is the same command; a download that fails leaves the
installed release as it is. Settings: `MARKETLENS_PORT`, `MARKETLENS_SEC_EMAIL`, `MARKETLENS_DIR`, `MARKETLENS_RELEASE`.
Migrations may still only add. Going back to an older release has not been tried.

**A release needs these files attached:** `install.sh`, `docker-compose.yml`, `docker-compose.prod.yml`, `Caddyfile` (from `ops/caddy/`),
`marketlens-db.dump` and `marketlens-db.dump.sha256`.

**The SEC contact address.** The SEC asks for one in every request, so each user gives their own; Savya's is never in a release. It stays in
that computer's `.env`. Without it the app works on the data it came with and does not update (built: only `worker-io` refuses to start without
`SEC_USER_AGENT`). The two workers start only with the Compose profile `updates`, which the install command switches on when there is an address.

**Reachable from that computer only** (built, `docker-compose.prod.yml`). Caddy is published on `127.0.0.1:8080` and nothing else is;
`MARKETLENS_PORT` changes the port. The app restarts after a crash, not when Docker starts. It is a Compose project of its own,
`marketlens-app`, so on Savya's laptop it never touches the development database; since step 4 it has a network range of its own too, so both can run.

**What it needs** [Measured on the laptop unless marked]:

| | |
|---|---|
| Memory | about 0.6 GiB without the workers and 0.9 with them, just started, with test data. The development stack after long use: 1.6 GiB, of which the workers 0.74 |
| Download | Postgres image 930 MB (arm64) or 966 MB (amd64), Redis 17, Caddy 25, the database file 53. Our own two images: about 79 and 103 (arm64). Together about 1.2 GB |
| Disk | the Postgres image alone unpacks to 4.2 GB; the database 377 MB |
| Not needed | the 6.1 GB of raw filings |

The Postgres image is by far the largest part, and nothing uses TimescaleDB before prices (stage 3): see section 13.

## 3. Releases

- A release is a Git tag. The CI `build` job (built) pushes both images to `ghcr.io/savya14/marketlens-{app,web}:<tag>` after `lint`, `test`,
  `web` and `install` have passed.
- **Both kinds of computer** (built): each image is built and started once on a machine of its own kind, amd64 and GitHub's `ubuntu-24.04-arm`,
  which is free for public repositories [GitHub docs], and then joined under one tag. Done for the trial release
  `v0.2.0-rc.2` (2026-12-23); the uploads of the first trial, `v0.2.0-rc.1`, failed.
- Both packages are public. Public packages are free [GitHub docs].
- The database file (section 4) and its checksum are attached to the GitHub release. GitHub sets no bandwidth limit on release files [GitHub docs].

## 4. The ready-made database, and checking it

Built in step 3. `make release-database` (`scripts/release_database.py`) reads the local database and writes three files to `dist/`:
`marketlens-db.dump`, its checksum (`.dump.sha256`) and a small JSON with the rows of every table, the Alembic revision and the date of the
newest filing.

- **It reads the finished file, all of it, and refuses it** if it holds the contact address, a password or token from `.env`, the home folder,
  or the name and address in Git's settings; if a table is empty or unknown; if the database is not at the newest migration; or if a
  downloaded 10-K or 10-Q is not parsed. Then there is no file, not even an older one.
- **The job history is left out** (`job_runs`): it holds internal error messages and nothing a user needs.
- The addresses that are in the file are in the text of filings: 40, all at `gs.com` and `amd.com` [Measured 2026-12-22].
- 52.8 MB for 758,447 rows. zstd 15 takes about 40 seconds and saves a third over the default (82.8 MB); it restores in 5 seconds [Measured].
- **`make restore-check`** restores it into a throwaway Postgres and compares the checksum, every count and the revision. A release needs a pass.
- How the install command restores it: `timescaledb_pre_restore()`, `pg_restore --no-owner --exit-on-error`, `timescaledb_post_restore()`, then
  `alembic upgrade head`. Tested with another user and database name than the laptop's.
- The file made on 2026-12-22 is a trial: its newest filing is of 2026-12-18. The one for `v0.2.0` is made in step 9, after an update.
- **Without the raw filings:** a filing is parsed again only when the parser's version changes, and the parser is frozen. If it ever changes,
  the release ships a new database file, because users cannot parse filings they do not have.

## 5. Updates when the app opens

**Status: built 2026-12-23**, on the plan Savya approved that day; 5.3 says where it differs. The goal (section 1): the app updates when it is opened,
opening never waits for it, and the page says how old the data is.

### 5.1 What the user sees

One line in the footer of every page, read by the browser, because the pages themselves are cached for five minutes:

| Situation | The line |
|---|---|
| Just installed, or no email given | Filings up to Dec 18, 2026. Not updated since it was installed. |
| Updated | Filings up to Dec 22, 2026. Last update: Dec 23, 2026, 2:05 PM. |
| An update is running | the same, and "Updating now…" |
| The last one failed | the same, and "The last update did not finish. It is tried again within the hour." |

The time is on the visitor's own clock. The line asks again every 10 seconds during an update, otherwise every minute; if it gets no answer it keeps what it said.

### 5.2 What was tested first [Measured, 2026-12-23]

On throwaway copies of the release with the trial database file, no internet and no SEC requests (`scratch/step5/closed.sh`, `offline_run.sh`):

| Question | Result |
|---|---|
| The app is closed during an update, then opened | **The next update is skipped** ("already running"): the lock of the stopped task stays for up to 2 hours (7,242 s left) |
| Power cut with 50 facts jobs waiting | **No company gets new figures any more.** The messages are lost, the rows stay `queued`, and asking again queues 0 new jobs: "already waiting 50" |
| The same two, with the old rows closed and the locks removed before the workers start | Both work: the update runs, and 50 new jobs are queued |
| The computer is offline | **Every job of the chain succeeds**, with all companies in discover's `failed` list, so the page would say "updated". With three companies it took 33 s; 50 would take about 9 minutes |
| A worker that sends itself a task at its start and on a timer | Works, without the scheduler (`beat` alone takes 75 MB) |
| How long the figures of all 50 companies take | 56 s (the real run of 2026-12-20) |

An update keeps the SEC's answers on disk: 278 MB on the laptop (209 MB of company facts, 69 MB of submissions).

### 5.3 The rules

- **When it is checked:** `worker-io` sends the task `marketlens.update_if_due` when it is ready, and every hour after that, because a laptop can
  sleep for days with the app open. Only with the new setting `UPDATE_ON_OPEN`, which is on in a release and **off in the development copy**: so
  `make up` never contacts the SEC by itself.
- **When it is due:** no complete update in the last **20 hours** (the plan said 24: somebody who opens the app at nine every morning would then be
  skipped every second day, because the last update ended a few minutes after nine). "Complete" is read from `job_runs`: the older of the newest successful
  `parse_sections` and the newest successful `refresh_company_facts`. No new table and no migration. A new install has no job history, so it is due.
- **What runs:** one chain, discover, download, parse, then the figures. A link that fails stops the rest, so a success at the end proves the
  links before it. Nothing starts while one of these four steps is running. Jobs for one company's figures do not count: those left over from a
  closed app would hold the update up for an hour. A row that is unfinished after 5 hours is not believed to be running.
- **Which figures:** all companies if the last *full* refresh is more than 7 days old (or there was none), otherwise only companies with a filing
  in the last 7 days. The two periods are the same, so no filing falls between them, and restated values arrive weekly, as in the Sunday run.
- **Offline:** discover stops with `EdgarUnavailable` when three companies in a row get no answer. The task then fails after its normal retries, and
  the next hourly check starts again.
- **A closed app:** a worker that starts first closes the `queued` and `running` rows of its own queue ("Interrupted: the app was closed") and removes
  their locks. This is right because there is one worker per queue. A message that survived may run once more, which every task allows.
  **This is not the crash-recovery design** (section 13): a single task that dies while its worker lives is still not handled.

### 5.4 Commits

| # | Change | Where |
|---|---|---|
| 1 | A starting worker clears what a closed app left | **new** `workers/app_update.py`, `workers/celery_app.py`, `db/job_runs.py` |
| 2 | Discover stops when the SEC does not answer three companies in a row | `ingestion/filings.py` |
| 3 | The setting, the rule, the task, the chain with the figures, the hourly check | `core/config.py`, `workers/tasks.py`, `workers/app_update.py`, **new** `ingestion/updates.py`, `docker-compose.prod.yml` |
| 4 | `GET /v1/status`: newest filing date, last update, `idle`, `updating` or `failed`. Never cached, no error text | **new** `api/routers/status.py`, the OpenAPI snapshot and the web types |
| 5 | The line in the footer | **new** `web/components/data-status.tsx`, the footer in `web/components/site-header.tsx` |
| 6 | Documents | TRD section 4 and 6, this file, STATUS, decision log |

Each comes with its tests. No new package, no new service. `ingestion/updates.py` was not in the plan: it reads the state of the updates from
`job_runs` for the workers and for the API, which may not import each other, and `db/` may not know the names of the tasks.

### 5.5 How it was checked [Measured, 2026-12-23]

The release on the trial database file, as two throwaway projects at the same time, with a stand-in for the SEC: its saved answers and one made-up
new 10-Q (`scratch/step5/app_life.sh`, `app_offline.sh`). No request went to the SEC.

| What was done | Result |
|---|---|
| First open | The site is up after 20 s, before the update ends. After 150 s all steps and the figures of 50 companies are done, and the new filing is on its page with its sections |
| Closed and opened again | "The data is recent": 0 new requests |
| Two days later, closed during the update, opened | The interrupted job is closed as failed, and the update runs to its end by itself, 42 s after the site is up |
| The same with the containers killed, as in a power cut | The same, after 109 s |
| Opened offline | The site works. It says "Updating now…" for 256 s, then that the update did not finish |
| Internet is back, opened again | The update runs and the new filing is there. The figures of 34 of 50 companies were done when the script stopped looking after 150 s |
| Browser tests | 9 of 9, with a new one that follows an update to its end |

Against the live SEC, on the development copy (2026-12-23): about 90 s, every step succeeded, one new 8-K, and nothing in the SEC's lists that the
database does not have.

Not checked: a new 10-K or 10-Q on the way through the live chain (there was none that day), and a laptop that sleeps for days with the app open (the hourly timer is tested with a short period).

The plan for these checks was:

- All tests, lint and the browser tests.
- The release as a throwaway project with a stand-in for the SEC that has one made-up new filing: open it and the filing appears; open it again and
  nothing runs; close it during an update and open it; pull the plug; open it offline.
- The real database is not touched, and no request goes to the SEC.
- **Once, by Savya, when they want:** a real update of the development copy, started with one command. It is the first run of the whole chain
  against the live SEC, and step 9 needs the fresh data anyway.

### 5.6 What it does not do

- No "update now" button, and nothing new for the nightly schedule, which stays off by default.
- One company whose figures fail does not count as a failed update. It is tried again the next day if it filed in the last 7 days, otherwise by the
  weekly full refresh.
- The list of companies does not change by itself: that needs the company sync, with stage 3's 500 companies.

## 6. Alerts (built)

`workers/operator_alerts.py`: `alert_jobs` (hourly) reports failed jobs and changed XBRL concepts, `alert_stale_filers` (daily) universe
companies with no 10-K or 10-Q for 120 days, to `ALERT_WEBHOOK_URL`. Empty, the default, means they are only logged. They run with the
scheduler, so on an installed app they are off unless someone turns both on; for Savya's own copy they are useful.

- **Every alerted job is remembered in Redis, not the last id:** jobs do not finish in the order of their ids. **One message a run**, 10 lines
  and then a count. A message that could not be sent is found again by the next run.
- The two tasks leave no `job_runs` row: a webhook that is down would otherwise add a failure every hour to the next message.
- **120 days is a little short:** 21 of 1,543 gaps since 2019 were longer, the longest 132 days. At 135 there would have been none.
- **What they cannot see:** a job whose process was killed stays `running`, which is not `failed`. For a facts job this also blocks the
  company.
- UptimeRobot and the backup alerts are dropped with the server.

## 7. The showcase website

On `https://savya14.github.io/marketlens/`: what MarketLens is, the video, the three demos, the measured numbers, how to install, and the
"no investment advice" line on every page.

**The three demos** are real output of the real code, not mock-ups:

| Demo | Shows |
|---|---|
| A company page | Key figures, each with its source filing |
| A comparison | One metric over several companies and years |
| A filing | A section in the viewer, with a link to the original |

They are not searches yet, because Ask does not exist. In W8b-2 real questions with cited answers replace them.

**The daily refresh**, a scheduled GitHub Actions job:

1. starts Postgres and Redis on GitHub's machine and restores the release's database file;
2. runs the normal ingestion for the few demo companies only;
3. reads the demos from the API and builds the pages;
4. publishes them, only if every step passed. Otherwise yesterday's pages stay.

Each demo shows the date of its data and of its last refresh, so an old one never looks new. Nothing is kept between runs.

**Risks:**

- **The SEC may refuse GitHub's machines**, whose addresses are shared by many. Tried first (7.1): 10 of 10 were answered. A refused day is tried
  once more, and otherwise yesterday's pages stay, with their date.
- The job needs a contact address too: a GitHub Actions secret, set by Savya.
- GitHub runs schedules only on `main`, can start them late, and switches them off after 60 days without activity in the repository
  [GitHub docs].
- GitHub Pages: at most 1 GB, about 100 GB of traffic a month, and no commercial service [GitHub docs]. Enough here; not for stage 7.

### 7.1 Step 6: does the SEC answer GitHub's machines?

**Status: built 2026-12-23, on the plan Savya approved that day. Answered the same day: yes, 10 of 10 machines. GitHub refreshes the demos.**

**The result** [Measured, 2026-12-23, two runs by hand at 06:24 and 06:27 UTC]: all ten machines got all three answers. Nine were on Azure and one on AWS,
in seven regions, and the logs show no address. **One condition of the rule below is not met:** both runs were at the same time of day, at night in the US.
The daily refresh runs at about that time too, so step 7 does not wait. A run during the US working day is still to come; if it is refused, the daily
refresh stays at night, where it was answered.

**The question is small, the decision is not:** it settles who starts the daily refresh, GitHub or the laptop. It must not settle how the refresh is
built. So step 7 makes the refresh **one command that runs on either**, and is not blocked by the answer.

**Found first** [Measured, 2026-12-23, without a request to the SEC; `scratch/step6/`]

| Question | Result |
|---|---|
| Is one try enough? | No. The jobs of five past runs ran in two clouds (Azure and AWS) and nine regions, so every machine may get another answer |
| Can the contact address reach a public log? | **Yes.** GitHub hides only exact copies of a secret. If the value is mistyped, the settings error prints it shortened in the middle, and parts of the address stay readable. The same error can print the database password |
| Does a refusal say why? | **No.** "You did not say who you are" (our mistake) and "too many requests" (an address shared with others) are both a 403, and our client logs the same words for both |
| How much is asked | Three requests a machine, about 6 MB: the filing list and the figures from `data.sec.gov`, one report from `www.sec.gov`. These are the kinds the refresh needs |

**Commits**

| # | Change | Where |
|---|---|---|
| 1 | Settings errors name the setting but never show its value | `core/config.py` |
| 2 | A refusal says why: the title of the SEC's page goes into the log line and the error | `ingestion/edgar_client.py` |
| 3 | The check: the real client asks for the three things, one request a second, both hosts even if one refuses; a host that refuses is not asked a second time; one line each, exit code 1 if any fails | **new** `scripts/sec_check.py` |
| 4 | The workflow: by hand on five machines, one after another; every day at 05:17 UTC on one | **new** `.github/workflows/showcase.yml` |
| 5 | Documents, with the results | this file, STATUS, decision log |

- **The secret is `SEC_CONTACT_EMAIL`, the address alone**, not the whole User-Agent: then it is hidden wherever it is printed. Only the step that asks the
  SEC gets it. The workflow never runs for a pull request, so a fork cannot reach it.
- **Polite:** the SEC allows 10 requests a second per user, over all machines [sec.gov]. This is one a second, on one machine at a time.
- 05:17 UTC is after EDGAR closes for the day, and not at the start of an hour, when GitHub's schedules are late most often.
- The same workflow file grows into the daily refresh in step 7. The check stays as its first step: it takes seconds, and the rest takes minutes.

**Checked** [Measured, 2026-12-23]: the workflow's own steps on clean Linux (arm64) with a stand-in for the SEC (`scratch/step6/as_github.sh`): it answers; both hosts refuse; one
refuses; the secret is missing; the secret is mistyped. The exit code and the reason are right each time, no request goes out without an address,
and no part of the address can be read in the output. On GitHub it then ran the same way (the result above). **Not checked:** what the SEC's real refusal looks like.

**Run it by hand** (after the merge): `gh workflow run showcase.yml`, then `gh run watch`. Since step 7 this is a whole refresh on one machine, not five.

**The decision, fixed before the result is known.** Two runs by hand at different times of day: 10 machines.

| Machines that got all three answers | Then |
|---|---|
| 9 or 10 | GitHub refreshes the demos; a refused day tries one more machine |
| 5 to 8 | GitHub, with up to three machines a day |
| 0 to 4 | The laptop refreshes them, with the same command. The site shows the date |
| "Undeclared tool", on any | Our mistake: corrected and run again. It does not count |

10 of 10 still allows a refusal on up to one machine in four (95% confidence). That is why there is a second try, and why the daily run goes on while
step 7 is built.

**Not done, on purpose:** no proxy, no browser disguise and no other way around a refusal. No runner of our own on the laptop: GitHub advises against it for
public repositories. No database, no pages and no publishing yet (step 7).

### 7.2 Step 7: the site and its daily refresh

**Status: built 2026-12-23 on the plan Savya approved that day; merged and public the same day (PR #18): <https://savya14.github.io/marketlens/>.** Open: three days in a row by itself (section 12).

**All 50 companies since 2026-12-24 (Savya; branch `web-redesign`, not merged yet).** The first version had five: AAPL, AMZN, GOOGL, MSFT and NVDA. The
site is now the product and no longer a demo of it. What is written below about five companies and 25 pages is the record of the first version.

**The pages.** They have the addresses of the app, so the links inside its components work unchanged.

| Page | Shows |
|---|---|
| `/` | What MarketLens is, in ten parts |
| `/dashboard` | A comparison of up to five companies, a table of all 50 with six metrics, the 10 newest reports |
| `/companies` | All 50 by sector, each with its newest yearly revenue; a search and a filter by sector |
| `/companies/{ticker}` | Two sentences, six metrics by year and by quarter, the newest reports, the details |
| `/companies/{ticker}/financials` and `…/financials/quarterly` | All 18 metrics, a chart of one of them, a CSV file |
| `/compare`, and one page for each other metric | The same comparison as on the dashboard, for one of six metrics |
| `/filings/{accession}`, and one page for each other section | The newest 10-K and 10-Q of each company, whole sections, with a link to the original |
| `/install` | The install command, what it does step by step, how to stop, start, update and remove the app, and what helps when it stops. A test compares it with `ops/install.sh` |
| `/metrics`, `/how-it-is-built`, `/about` | The 18 metrics in plain words; the parts and what was measured; who made it, and what the browser stores |
| `/data/{ticker}.json` | Not a page: the profile, 18 metrics by year and by quarter with everything a receipt needs, and the reports of one company. A page loads it from this site when it is needed |
| `/share/{ticker}.jpg`, `sitemap.xml` | The picture for shared links, and the list of all pages |

Every page says "Filings up to …, refreshed …" and "Research only, not investment advice".

**One company that fails does not stop the day.** `scripts/showcase.py` takes its companies from `config/universe.yaml` (or from `--only AAPL,JPM`), and refreshes them one after another.

| What happens | What the script does |
|---|---|
| The SEC refuses one company, or its report cannot be downloaded or parsed, or its figures are refused | It keeps the data that the release file has for this company, takes out what the failed attempt had added, notes the company, and goes on |
| A sixth company fails | It stops at once and asks about no further company; yesterday's site stays |
| One of the three questions at the start is refused, or the SEC answers 403 at any time | It stops at once; yesterday's site stays |
| A page is missing or broken, a link leads nowhere, a data file cannot be read | It stops; yesterday's site stays |
| A report was read only in part (`partial`, `unsupported`) | Nothing: that is a known state of our data and not a failure |

`data.json` keeps `refreshed`, which the job `due` reads, and has two new lists: `not_refreshed` and `companies`. A company that was not refreshed says "Not refreshed today" with
the date of its newest data, on its page and in the dashboard.

**The check of the finished pages** has everything from before, and in addition: every company has its four pages and its data file; every data file can be read, is about that
company, has quarters and reports, and has revenue for its newest year; `sitemap.xml` names every page and nothing that is not there.

**Measured on the laptop, 2026-12-24** (MacBook Air M4, data of `v0.2.0-rc.2`, no request to the SEC)

| What | Five companies | All 50 | Target |
|---|---|---|---|
| Pages | 47 | 473 | |
| Files, and their size | 303, 22 MB | 2,498, 222 MB | under 300 MB |
| Building the pages | 38 s | 42 s, 16 to 24 s when Next.js still has its cache | under 5 minutes |
| `make showcase ARGS=--no-update`, both halves | 13 s (25 pages) | 29 s | |
| Every page of the sitemap in a browser, at 1,280 and 375 pixels | | 470 pages: no console error, no failed request, none to another site, none wider than the screen | |

**Not measured:** the daily run on GitHub with all 50. The first version took 1 min 39 s there. Fifty companies need about ten times as many questions to the SEC, through the same
client with the same limit, and the pages take longer on a small machine. We expect a few minutes; the job may take 20. The first run by hand on the branch will show it.

**Found first** [Measured on the laptop, 2026-12-23, no request to the SEC; `scratch/step7/`]

| Question | Result |
|---|---|
| Can the components of `web/` become finished pages? | **Yes**, as a second Next.js app inside `web/`: the same packages, no new one. 25 pages (first written here as 27, which counted the "not found" pages), 5 MB, built in 3 s. Opened in a browser under `/marketlens/`: no dead link, no failed request, no script error |
| Do they look like the app? | Only after telling Tailwind to read `web/components/` as well; without that the tables lost their spacing and alignment |
| Does the ingestion need a change for "a few companies only"? | **No.** Every step takes the companies marked `in_universe`, so one SQL line in the throwaway database is enough. The API then knows only these five too |
| Does the data half work without Celery? | **Yes, in 22 s:** restore 5 s, figures of five companies 10 s. A report removed from the database came back through discover, download and parse |
| How often is the API asked? | 39 times; the limit is 120 a minute |
| What goes wrong silently? | **Two things.** A second build asks the API nothing and uses the old answers again. A failed build leaves the old pages in place |
| Is one window of text enough for a section? | No. Four sections of these companies are longer than the API's largest window (up to 130,406 characters of 100,000) |

**One command, two halves:** `make showcase` runs both, on GitHub or on the laptop.

| Half | Does | Knows the contact address |
|---|---|---|
| 1. Data | Asks the SEC the three questions of 7.1 first; starts a throwaway Postgres and Redis on free ports; downloads the database file of the release and checks its checksum; restores it, runs the migrations, keeps five companies; discover, download, parse, figures | yes |
| 2. Pages | Starts the API, builds from nothing, checks the pages, puts them into `dist/showcase/marketlens/` and removes the containers | **no** |

- **Why two halves:** the second runs code of several hundred npm packages. On GitHub each half is its own step, the packages are installed after the first,
  and the second is never given the address. **This is not a wall:** both steps run on one machine, where a package made for it could search the memory of
  GitHub's own program for the secret. Stricter would be a job of its own, with the database handed over as a file. Not done, because the secret is
  a contact address and opens nothing.
- **One company that failed stopped everything** in the first version. The rule of today is above.
- **The check of the pages:** every expected page is there, every link inside the site leads somewhere, every company has its newest revenue, and the
  advice line is on every page. Only then are they copied, so a failed build cannot leave old pages that look new.
- `make showcase ARGS=--no-update` skips the SEC and shows the release file as it is, and the pages say so. This is for work on the pages.
- The development copy and its database are not used or touched.

**On GitHub:** `showcase.yml` has the jobs `due`, `refresh` and `publish`. Only `publish` may write, and only to Pages; it has no secret and no code of ours.
**The second machine of 7.1** is a second start at 06:47 UTC: `due` ends it if the site already has today's date, which it reads from `data.json` on the site. So it helps with every kind of failure,
not only with a refusal. A run by hand on a branch builds everything and publishes nothing. The five machines by hand of step 6 go away.

**Commits**, on the branch `week-8b1-showcase`

| # | Change | Where |
|---|---|---|
| 1 | The section text accepts several windows from the start | `web/components/section-text.tsx`, the filing page |
| 2 | The pages, and a CI step that builds them on the test data | **new folder** `web/showcase/`, `web/package.json` (one script), `ci.yml` |
| 3 | The data half | **new** `scripts/showcase.py`, `Makefile` |
| 4 | The pages half and the check | the same |
| 5 | The daily refresh and the publishing | `showcase.yml` |
| 6 | Documents | TRD 2 and 11, this file, STATUS, decision log |

**Approved with it:** the folder `web/showcase/`, the script `scripts/showcase.py`, two actions made by GitHub (`actions/upload-pages-artifact`,
`actions/deploy-pages`, pinned by commit like the others), and the five companies.

**Savya does:** the push and the PR; before the merge, once, Settings, Pages, Source: "GitHub Actions" (it is off now); then one run by hand.

**How it will be checked:** tests for every function; both halves on the laptop with a stand-in for the SEC, also with one company refused, a damaged file
and a build that fails; the pages in a browser, also at 375 pixels; `make lint`, `make test`, the `web` job. On GitHub: one run on the branch, one
after the merge, and then three days in a row by itself (section 12). **Not testable before:** the workflow itself and how GitHub Pages serves the pages.

**Checked** [Measured on the laptop, 2026-12-23, with a stand-in for the SEC; `scratch/step7/rehearse2.py`]

| Situation | Result |
|---|---|
| Everything answers | Both halves in 27 s. A report that was removed from the database before came back and is on its page; the pages say "Refreshed on" that day |
| The filing list of one company is refused | Stops after 9 s, the pages of before stay, no container is left |
| The figures of one company are refused | Stops after 16 s, the same |
| Everything is refused | Stops after 1 s, before anything is downloaded |
| Only half of the release file is there | Downloaded again, and the data is right |
| The pages cannot be built | Stops, the pages of before stay |
| `make showcase ARGS=--no-update` | 13 s; the pages say "Not refreshed since release v0.2.0-rc.2" |
| Every page in a browser, at 1,200 and 375 pixels | 25 pages; no dead link, no failed request, no other site asked, no script error, none wider than the phone |

**The first run on GitHub** [Measured, 2026-12-23, 06:59 UTC, run 51271241288, by hand on the branch, a machine on Azure in `centralus`]: green in 1 min 39 s.

| Step | Result |
|---|---|
| The SEC's three questions | All answered. With 7.1 that is 11 of 11 machines, all at night in the US |
| Data | 60 s, with the images and the 53 MB release file to download. No new filing: the release file is from the day before |
| Installing the npm packages | 6 s |
| Pages, with their check | 10 s; the same pages as on the laptop by name, and as many files (120). Their contents were not compared |
| `publish` | Skipped, as it must be on a branch |
| The log | The contact address shows as `***`, and no other mail address is in it |

**The first public refresh** [Measured, 2026-12-23, 07:14 UTC, run 51273912503, by hand on `main`]: green in under 2 minutes, 6 s of it for publishing. The SEC answered again.

| The live site, opened page by page in a browser (`scratch/step7/live.mjs`) | Result |
|---|---|
| 25 pages, at 1,200 and 375 pixels | No dead link inside the site, no failed request, no other site asked, no script error, none wider than the phone |
| On every page | The advice line, and "Filings up to Dec 9, 2026. Refreshed on Dec 23, 2026." |
| Every company | Has the revenue of its newest year |
| Addresses | `http` leads to `https`; without the last slash GitHub adds it; one that does not exist gives our "Not found" page with a 404 |

GitHub lets browsers keep a page for 10 minutes, so a refresh can show up that much later.

**The first refresh by the clock** (2026-12-24): GitHub started it at 12:23 UTC, seven hours late. Green in 2 min 23 s, published, no new filing. The second start of the day, at 14:22 UTC, saw that the site was of that day and stopped after 6 s, as it should.

**Still open:** two more days in a row by the clock, and a new filing on its way through this command from the live SEC (there was none yet).
The 30 links to sec.gov were not opened.

2,672 Python tests (1 strict xfail), 74 Vitest and 6 browser tests pass, coverage 99%. To look at the pages: `make showcase ARGS=--no-update`,
`python3 -m http.server 8090 -d dist/showcase`, then `http://localhost:8090/marketlens/`.

**Good to know**

- The site is public from the first run after the merge, without the video. Show it to people after step 9.
- Until `v0.2.0` there is no "latest" release, so the install command on the page names the trial release. The tag stands in one place, for the
  database file too, and step 9 changes it.
- The page invites people to install, so the licence (section 13) is needed before the site is shown to anyone.

**Not in the first version:** search, a choice of companies or periods, charts, the p95 (step 8). They are in it since the redesign. Publishing from the laptop is still not there, which 10 of 10 answers make unnecessary.

## 8. The rate limit of `web` (built)

A 404 answered to `web` is not counted in its bucket, so made-up accession numbers cannot empty it (`api/rate_limit.py`). Real ones still
could: 6,860 filing pages, each cached five minutes, are up to 1,372 calls a minute against a limit of 1,200. **Settled 2026-12-22: it stays at
1,200.** On one person's computer nobody else shares the bucket. Look at it again if the app ever runs on a server.

## 9. Security headers and the network (built)

- The Caddyfile sends the security headers on every answer, its own errors included, and answers 404 for `/v1/admin/*`.
- Its HTTPS part (`SITE_ADDRESS`, certificates, `www`, `SITE_NOINDEX`) is not used: `localhost` needs none, and GitHub gives the showcase
  site its certificate. `Strict-Transport-Security` is ignored by browsers over plain HTTP.
- GitHub Pages does not let us set headers, so the showcase loads nothing from other sites unless section 13 decides otherwise.

## 10. Step 8: the load test (the gate's number)

**Status: done 2026-12-23, on the plan below (approved that day). The result is in 10.1.**

**The question:** does the full app answer 95 of 100 requests within 200 ms at 50 requests a second (TRD 10)? And what gives way first when more come?

**Found first** [Measured on the laptop, 2026-12-23, on a throwaway copy of the release files with the release's data and high rate limits;
`scratch/step8/`. Short trials of 5 to 12 seconds: they shape the plan, they are not the numbers to quote]

| Question | Result |
|---|---|
| Is the target far away? | **No, it is met.** At 50 a second: `/v1` p95 13 ms, pages p95 23 ms, no failed answer |
| What gives way first? | **The API: one process, and so one processor core.** It stops at about 235 requests a second for a company's figures and about 700 for small answers. Postgres then uses a fifth to a half of a core, and no query stands out |
| And the pages? | 230 to 470 a second. Next.js keeps the answers of the API for five minutes, so the API has almost nothing to do |
| Does a second API process help? | A company's figures 246 to 446 a second, a comparison 284 to 559, small answers no gain. It costs about 110 MB of memory |
| Can the code be made cheaper instead? | Hardly. Two variants of the most expensive route saved nothing or 7% |
| Can the test itself be wrong? | **Yes, in two ways.** (1) 50 Locust users who click in the same instant got a p95 of 290 ms, 50 who click independently 18 ms, with the same app and the same 50 a second. Caddy's log confirms it: 99% against 0% of the requests came in bunches of ten or more within 20 ms. A random start alone does not help: with Locust's `constant_throughput` 87 to 92% still came in bunches. (2) A simple load script in Python was the bottleneck itself from 300 a second on and showed seconds of waiting that the app did not have |
| Do the rate limits get in the way? | Yes: 120 a minute for a visitor. Both limits are settings, so the run needs no change in the code |

**What this means:** the number for the gate is easy to reach. The worth of this step is a test that can be believed and repeated, and an honest answer to
"what would you do with more users?".

**How it is measured**

| | |
|---|---|
| Visitors | Independent of each other: each one waits a random time before every request, one second on average, never Locust's `constant_throughput`. 50 visitors are 50 requests a second |
| Browsing | Landing page, a company, its figures, a comparison, a filing: tickers and filings taken from the running app |
| API | All nine public `/v1` routes, in equal parts (the trials had eight, without `/v1/filings`) |
| Rounds | Browsing at 50 a second, API at 50, API at 200. One minute each after ten seconds of warm-up, three times; the middle one counts, and all three are written down |
| Also written down | Failed answers (one is enough to fail the round), the processor use of each container, and that Locust was not the busy one |
| First visits | Pages just after a start, when nothing is kept yet: a line of its own, because on one person's computer that is the usual case |
| Label on every number | Apple M4, 16 GB; Locust on the same machine; no network in between |

**The one fix: the number of API processes becomes a setting,** `API_PROCESSES`, one line in `docker-compose.yml`. uvicorn already knows how to start several, and
the rate limit is counted in Redis, so they share it.

- **It stays at 1 by default** (recommended). One process carries more than four times the target, and an installed app has one user, who would pay 110 MB for nothing.
- In the trial, at 200 a second, two processes brought the p95 from 51 to 8 ms. At 50 a second there was no difference (18 and 16 ms). The table will show both.

**Commits**, on a branch `week-8b1-load-test`

| # | Change | Where |
|---|---|---|
| 1 | The scenarios and `make load-test`, which fails if an answer fails or the p95 is over 200 ms | **new** `load/locustfile.py` (in the TRD layout), `Makefile`, `pyproject.toml`, `uv.lock` |
| 2 | The setting `API_PROCESSES`, with a test | `docker-compose.yml`, `.env.example` |
| 3 | The table before and after, and what it means | decision log, this file, TRD 10, STATUS |

**To approve with it**

- Locust in a dependency group of its own, `load`, like `baseline`. It is approved as a development package, but it brings 21 new packages, among them a web server.
  In a group of its own neither CI nor `uv sync` installs them.
- The fix, and that its default is 1.

**How it will be run:** on a throwaway copy, never on the development copy or its database, and without a request to the SEC. For anybody else: start the site
with the two limits raised, `make load-test`, start it again without them. The measuring takes about 25 minutes, most of it waiting.

**Not in it:** a load test in CI (GitHub's machines differ from run to run), Ask and search (they do not exist; W8b-2), the showcase site (it is GitHub's server),
load while an update runs, and any change for speed that no number asks for.

### 10.1 Result

**The gate's number: at 50 requests a second the p95 is 22 ms for the pages and 16 ms for the API; the target is 200 ms.** [Measured 2026-12-23 with
`make load-test` on a throwaway copy of the release with the release's data: MacBook Air M4, 16 GB, on battery and in ordinary use; Locust on the
same machine; no network in between. About 57 counted seconds a round, three rounds, the middle one counts]

| Round | One process: p50, p95, p99 | p95 of all three | Two processes: p50, p95, p99 | p95 of all three |
|---|---|---|---|---|
| Pages, 50 a second | 8, **22**, 41 ms | 22, 44, 19 | 9, 32, 90 ms | 36, 32, 21 |
| API, 50 a second | 6, **16**, 35 ms | 16, 21, 16 | 6, 15, 41 ms | 18, 15, 14 |
| API, 200 a second | 4, 200, 680 ms | 200, 210, 120 | 4, 8, 46 ms | 34, 6, 8 |

- None of the 102,427 counted answers failed. Locust never used more than a tenth of a processor core.
- **At the target's rate the second process changes nothing.** At 200 a second it was better in all three pairs. It costs about 110 MB (83 to 191 MB).
- **The 200 ms of one process at 200 a second is not a stable number.** Six shorter rounds (30 counted seconds) a few minutes later gave 32, 9 and 9 ms
  with one process and 7, 7 and 9 ms with two. What can be said: one process sometimes makes everybody wait, two did so far less.
- **It is a waiting line in front of the process, not a slow query:** in the round with 200 ms all nine routes had about the same p95 (170 to 230 ms),
  the smallest included, while half of all answers took 4 ms or less. The process was only about half busy on average. What starts such a line was not found.
  Too few kept database connections was tried as the reason and is not it: with 15 kept ones instead of 5 the p95 was 8, 16 and 29 ms.
- **First visits,** one person, every page once, right after the start (three starts each). With new containers, as after an install or an update: the
  start page 163 to 226 ms, all 152 pages together p95 20 to 24 ms. Stopped and started again: 97 to 121 ms and 12 to 13 ms, because Next.js keeps its
  answers on disk.

**Different from the plan**

- The round at 200 a second is reported and not judged: the target names 50, and a command that fails at random is of no use.
- Locust adds 23 packages to `uv.lock`, not 21 (two are for other systems), and it needs a newer `certifi`, the list of trusted certificates. The app uses
  that one too, so it moved from 2026.7.22 to 2026.11.20.
- `make load-test` runs Locust in an environment of its own (`uv run --isolated`), because Locust brings a plugin that pytest would load.

## 11. Order of work

Done on the old plan and kept: migrations in the image, the CI `build` job, security headers, `make restore-check`, the `web` rate limit,
the alerts. Each code step below is one or a few commits, after its own short plan and a yes.

| # | Step | New files or changes to approve then |
|---|---|---|
| 1 | These documents | none |
| 2 | Done 2026-12-22. Release files for a user's computer: `docker-compose.prod.yml` without a server, arm64 images, `SEC_USER_AGENT` optional | none new |
| 3 | Done 2026-12-22. The database file: dump, counts, nothing private in it, `make restore-check` | `scripts/release_database.py` |
| 4 | Done 2026-12-22. The install command, and a CI job that runs it on a clean Linux machine. TimescaleDB's usage reports are off in a release | `ops/install.sh`, CI job `install` |
| 5 | Done 2026-12-23 (section 5). Update when the app opens; the age of the data on the page | `workers/app_update.py`, `ingestion/updates.py`, `api/routers/status.py`, `web/components/data-status.tsx` |
| 6 | Done 2026-12-23 (section 7.1): 10 of 10 machines were answered. Try the SEC from GitHub's machines | `scripts/sec_check.py`, `.github/workflows/showcase.yml` |
| 7 | Done 2026-12-23 (section 7.2) and public; the three days by itself are still to come. The showcase website and its daily refresh | `web/showcase/`, `scripts/showcase.py`, two GitHub actions |
| 8 | Done 2026-12-23 (section 10.1): p95 22 ms for pages, 16 ms for the API, target 200. Load test, one fix, load test again | `load/locustfile.py`, `locust` in a group of its own, the setting `API_PROCESSES` |
| 9 | **In progress, plan approved 2026-12-23 (section 11.1).** Video; first release `v0.2.0`; TRD, STATUS and the decision log | `LICENSE`, `web/showcase/public/`, `.github/workflows/release-check.yml` |

Savya does: the push and PR of each part, the first tag, both packages set to public, Pages switched on, the contact-address secret, the video
and the README.

The date stays 2027-01-25. That is about five weeks at 10 to 12 hours (an estimate). If it slips, step 5 is the first to move after the
launch: the app then updates by a command.

### 11.1 Step 9: the video and the first release

**Status: approved by Savya on 2026-12-23. The first PR is merged (PR #20). `v0.2.0` passed its test on both kinds of computer and is the latest release since 2026-12-25 (rows 1 to 7 of the second table); row 8, the second PR, is merged (PR #21).**

**Found first** [Measured on the laptop, 2026-12-23, on a throwaway copy; `scratch/step9/`]

| Question | Result |
|---|---|
| Can the video be made without anybody recording a screen? | **Yes.** A script walks through the real app in a browser and takes pictures, and macOS's own encoder makes a video of them: 33 s in full HD, sharp text, 1.5 MB, plays in Chrome. 148 pictures in 11 s. (`ffmpeg` on the laptop is broken: a library it needs was updated under it) |
| Does the install command fit on the start page? | No: 1,094 pixels in a box of 990. The short command, which works from the first real release on, is exactly 990; on a phone it needs three lines, so the box has to wrap |
| Does a package forbid a licence like MIT? | No. All 119 allow it. One library in the `web` image is LGPL (`libvips`); it is shipped unchanged as a file of its own, which that licence allows |
| Is `v0.2.0` only the trial release under a new name? | **No.** Updates when the app opens (step 5) came after `v0.2.0-rc.2`. They have run on throwaway copies, never from a public release |
| Has the update run against the real SEC? | Yes, on the development copy on 2026-12-23: all steps succeeded, newest filing of 2026-12-21 |

**What the plan does about it**

- **The release starts as a trial and is promoted only after it was tested.** `v0.2.0` is published as a pre-release, installed from GitHub with its public
  command on both kinds of computer, and only then made the latest release. A fault then costs a `v0.2.1` and no visitor.
- **The showcase moves to `v0.2.0` in a second, small PR.** It downloads the database file of the release it names, so naming one that does not exist
  yet would break the daily refresh, and with it the three days in a row.

**The video on the site is the third one, of 2026-12-26** (89 s, full HD, 60 pictures a second, with a voice, music and sound effects, 9.7 MB). It tells
one story: somebody reads NVIDIA's yearly revenue and wants to know where it comes from. The app leads from the number to the line in the report, calculates
the missing fourth quarter, and shows nothing where a calculation cannot be trusted. Then one diagram says how it is built. The second one, of 2026-12-25,
had 45 s and listed features. What follows describes the first one.

**The video**, 57 seconds, silent, with a line of text at the bottom that says what is seen: search a company, its key figures and their sources, all
metrics by quarter, a comparison, the risk factors of a report, the same data from the API, and the install command. It does not start by itself, and the page
says in words what it shows. The file, 3.4 MB, is in the repository (`web/showcase/public/`), so the daily build needs nothing new; the check for large
files gets an exception for it. The script that makes it stays in `scratch/`.

**Checked on the first PR** [Measured on the laptop, 2026-12-23]

| What | Result |
|---|---|
| The start page in Chrome at 1280, 768 and 375 pixels | The video plays and is loaded only after a click; the command fits; nothing is wider than the screen |
| `make showcase ARGS=--no-update` | 25 pages, no dead link, no request to another site |
| The steps of `release-check.yml` on the public `v0.2.0-rc.2` | Installed in 135 s, with the image of Postgres already there; 50 companies open; refused at the laptop's network address; `/v1/admin/jobs` is 404; the 8 browser tests of that release pass. A tag that does not exist fails the step, and so does a company without a report |
| `release-check.yml` on GitHub, by hand on `v0.2.0-rc.2` (2026-12-23) | Green. **On Linux amd64 the public command had the app running after 69 s**; 50 companies open; refused at the machine's network address; 8 of 8 browser tests |
| The live site after a refresh by hand (2026-12-23) | The video plays at the three widths; 25 pages, no dead link. The SEC answered; there was no new filing |

**Commits, first PR** (branch `week-8b1-release`)

| # | Change | Where |
|---|---|---|
| 1 | The licence. It covers the code; the text and the figures of the filings are the companies' and the SEC's | **new** `LICENSE`, `pyproject.toml`, `web/package.json` |
| 2 | The start page: the video, an install command that wraps and is the short one for a real release, and the load test among the measured numbers | `web/showcase/app/page.tsx`, **new** `web/showcase/public/` with the video and its first picture, `scripts/showcase.py` (its check finds a missing video already, and learns to find a missing first picture), `.pre-commit-config.yaml` |
| 3 | A release is tested on GitHub's machine: the public install command on Linux (amd64), the pages, how long it took. Runs when a release is published, and by hand | **new** `.github/workflows/release-check.yml` |
| 4 | Version 0.2.0 | `pyproject.toml`, `uv.lock` |

**Then, in this order**

| # | What | Who |
|---|---|---|
| 1 | **Done 2026-12-23.** Merge the first PR; try `release-check.yml` by hand on `v0.2.0-rc.2`: `gh workflow run release-check.yml -f release=v0.2.0-rc.2` | Savya |
| 2 | **Done 2026-12-25.** One real update of the development copy: `make run-task TASK=update_if_due`. 50 of 50 companies answered in 82 s; no new filing; the figures of DE and MU were fetched again and are as many as before | Savya |
| 3 | **Done 2026-12-25.** `make release-database` (52.8 MB, 758,448 rows, newest filing 2026-12-21, nothing private in it, 44 s) and `make restore-check` (passed, 11 s). The numbers of the start page are the same: 1,593 reports, 721,276 figures, 99.0% (394 of 398 10-Ks) and 98.0% (1,171 of 1,195 10-Qs) | Claude |
| 4 | **Done 2026-12-25.** The tag `v0.2.0`; all CI jobs passed and both images are there for both kinds of computer | Savya |
| 5 | **Done 2026-12-25.** The release with its six files, as a pre-release. The files on GitHub are the same as here (SHA-256) | Savya |
| 6 | **Done 2026-12-25.** Installed with its public command, without an address for the SEC. Laptop (arm64): running after 200 s, with the images of Postgres, Redis and Caddy already there; every table has the rows of the file; 152 of 152 pages; 9 of 9 browser tests; refused at the laptop's network address; `/v1/admin/jobs` is 404; installed again it restores nothing (97 s); stop, start (22 s) and delete work. GitHub's Linux (amd64), `release-check.yml`: running after 72 s, the pages of 50 companies, 9 of 9 browser tests | Claude |
| 7 | **Done 2026-12-25.** Make it the latest release. The short command gets the `install.sh` of `v0.2.0` | Savya |
| 8 | **Done 2026-12-25 (PR #21).** **Second PR:** the showcase names `v0.2.0`, the results in the documents. The numbers of the start page did not change. `make showcase ARGS=--no-update` on the files of `v0.2.0`: 35 s, no page names the trial release; the start page in Chrome at 1280, 768 and 375 pixels: the short command fits and the video plays | Claude, Savya |

**Approved with it:** MIT as the licence, in the name "Savya Raj"; the video made by a script, silent, and in the repository; the new workflow `release-check.yml`.

**Savya's own part:** the README. The rewrite in the working tree is older than the site: it calls the data site "next", has neither the showcase nor the install
command, and its numbers are from before the last updates (1,541 reports, 699,117 facts, 2,100 tests; now 1,593, 721,276 and about 2,700). It is the first page a
visitor of the repository sees, so it should be ready at row 7.

**Between the merge and row 7** the video ends with the short install command, which works only when there is a latest release. The page itself names the
trial release until row 8, and that command works. So the site is shown to people after row 8, as section 7.2 already says.

**How it is checked:** the start page in a browser at three widths, with the video playing; `make showcase ARGS=--no-update`; all tests; rows 1, 3 and 6 above.

**Still open after it, because only time can show it:** the showcase refreshing itself on three days in a row, and a new filing arriving in an installed app from the real
SEC. For the second one Savya installs the release with their own address and opens it again some days later.

**Not in it:** a voice or music, a video that is made again by itself, a check for new releases inside the app, Windows, signing the images, and everything of W8b-2.

### 11.2 The release v0.2.1: the new design

**Status: prepared on 2026-12-25 on the branch `web-redesign`, not merged.** It changes `web/`, the public site and its script. `src/`, the migrations, the Compose files, the Caddyfile and
`install.sh` are those of `v0.2.0`, so it takes the same database file.

**Everything from row 2 on happens on one day.** The daily refresh builds the public site from `main`. If it runs between the merge and row 6, the site shows the new design while
its command still installs the old one. So the day starts after that day's refresh has finished, and leaves until 05:17 UTC of the next day.

| # | What | Who |
|---|---|---|
| 1 | **Done 2026-12-25.** The trial of the refresh with 50 companies, the version 0.2.1, and the rehearsal below | Claude, Savya |
| 2 | After the day's refresh: the PR, merged with `--merge`. The branch contains a merge of `main`, which `--rebase` leaves out, so its conflict could come back | Savya |
| 3 | The tag `v0.2.1` on `main`; wait for CI, which builds the images (13 minutes for `v0.2.0`). The first try, 2026-12-25, stopped before anything was published: CI still expected a 404 from `/healthcheck`, which the new design answers with 200. Repaired, and tagged again | Savya |
| 4 | The release with its six files, as a pre-release. `release-check.yml` starts by itself and tests it on Linux (amd64) | Savya |
| 5 | Installed from GitHub on the laptop: as an update of `v0.2.0`, and new | Claude |
| 6 | Make it the latest release, then `gh workflow run showcase.yml` on `main`: the new site is public | Savya |
| 7 | Look at the live site: the command, a few pages, the video | Claude |

**If row 4 or 5 finds a fault,** the release stays a pre-release, so nobody installs it. Then either the fault is repaired as `v0.2.2` on the same day, or the merge is reverted before
the next refresh.

**Rehearsed on the laptop (arm64), 2026-12-25,** with the public `v0.2.0` and with images of this branch under the name `v0.2.1`:

| What | Result |
|---|---|
| Update of an installed `v0.2.0` | 17 s without downloads. Nothing is restored, every table keeps its rows, and a row that was changed by hand stays changed |
| First install | 30 s without downloads |
| The steps of `release-check.yml` on both | Three pages of each of the 50 companies open; refused at the laptop's network address; `/v1/admin/jobs` is 404 |
| The browser tests on the data of the release | 34 of 34 |

## 12. Acceptance

- The showcase is public, with the video and three demos, and has refreshed by itself on three days in a row (or, if the SEC refuses GitHub,
  from the laptop).
- On a computer that never had the project: the install command brings up the app with data, on an Apple Silicon Mac and on Linux amd64. How
  long it took is written down.
- After an update, a filing newer than the release's database file is in the app.
- Nothing but `127.0.0.1:8080` is open; `/v1/admin/*` is 404 there.
- The release's database file passed `make restore-check` and contains no contact address.
- The load-test table exists, before and after one fix (done, section 10.1). **Gate: the public showcase, a clean install, and that p95.**
- `make lint`, `make test` and the `web` job pass.

## 13. Open decisions

| Decision | Recommendation | Needed before |
|---|---|---|
| Licence | **Settled 2026-12-23 (Savya):** MIT, in the name "Savya Raj" (`LICENSE`) | the first release |
| Windows | not supported: its visitors have the showcase. WSL 2 later, if somebody asks | open |
| How the showcase pages are made | **Settled 2026-12-23:** with the components of `web/`, so demos look like the app (section 7.2) | step 7 |
| Where the video is | **Settled 2026-12-23:** a file on the site, 3.4 MB (section 11.1) | step 9 |
| The large Postgres image | keep it for this launch: changing it touches the migrations, CI and ADR-002. An image with pgvector only is 170 MB | stage 3, with prices |
| 135 days instead of 120; an alert for jobs running over a day | yes to both, small changes; not needed for the launch | any time |
| **Crash recovery** (a job whose worker dies): designed in `scratch/`, not built, no version approved | a much smaller version than the current draft, on its own branch | not part of this launch |
| Ask needs an LLM key | each user's own key in their `.env`; the showcase shows stored answers | W7 |

**Stages that assumed a server.** Accounts and email alerts (stage 4), a hosted MCP endpoint (6) and paid plans (7) are planned around one.
They are not changed here; each is planned again in its own spec.

## 14. Built for the server, and removed

`ops/deploy.sh`, `ops/systemd/` and the server settings in `docker-compose.prod.yml` and `.env.example` were deleted in step 2. They ran on the
laptop with stand-ins, never on a real server. `ops/backup.sh` followed in step 3; `make release-database` makes the dump now. If a server is ever wanted, start from
commit `edf18a9`.
