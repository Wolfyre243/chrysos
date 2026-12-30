# Chrysos architecture

Stack, deployment and external dependencies. For how the system behaves, see the [concepts](README.md#concepts); for the data model, see the index in [data-model.md](references/data-model.md).

## Stack

**Frontend**
- Typescript (pnpm)
- React Router in framework mode with `ssr: false`: a single-page app built to static files, so no Node process runs in production ([ADR 0018](adr/0018-client-is-a-single-page-app.md))
- shadcn/ui for components library base
- Redux (RTK Query) for state management and frontend caching of API calls
- TradingView `lightweight-charts` for charting
- An installable app with a [service worker](#service-worker), so it opens without a connection

**Backend**
- Python (uv)
- FastAPI
- SQLModel as the ORM
- Alembic for migrations

**Data stores**
- PostgreSQL: application data (users, playbooks, journal, screeners, alerts, news).
- Redis: disposable data only, such as cached chain fetches and quotes, each screener's latest results ([ADR 0012](adr/0012-screener-results-live-only-in-redis.md)), the shared rate-limiter state and the job queue. Anything that must survive a restart lives in Postgres or the history store.
- Job queue: arq with Redis as its broker. Schedules are code and job records are Postgres rows, so the queue holds nothing that can't be rebuilt, and arq can be replaced (see [jobs](concepts/scheduling-and-time.md#jobs) and [ADR 0013](adr/0013-one-dispatcher-with-jobs-in-postgres.md)).
- History store: [history](concepts/market-data.md#history) (chain snapshots and daily bars) as Parquet files, partitioned by market date and queried with DuckDB through the `HistoryStore` interface. Recorded from Phase 1; bought history lands in the same layout (see [ADR 0010](adr/0010-market-history-in-parquet.md)).

## Deployment

- Docker Compose stack: `postgres`, `redis`, `migrate`, `server`, `worker`, `client` and, from Phase 1, `opend`. Each is described [below](#services). Development starts only `postgres` and `redis` from it and runs the rest natively, the worker included: on Windows it handles Ctrl+C itself, since arq can't there.
- `server`, `worker` and `migrate` run one image, built from `server/Dockerfile`, with different commands. `migrate` builds it. `client` has its own, built from `client/Dockerfile`. Both images are multi-stage, install from the lock files and run as a non-root user.
- `server` and `worker` wait for `migrate` to succeed, so neither runs against an old schema. If a migration fails, neither starts, and nor does `client`, which waits for `server`.
- `server`'s health check is `GET /api/health`, which touches no dependency. It publishes no port, since `client` is the entry point. `postgres` and `redis` publish theirs for native development. Every published port binds to `127.0.0.1`.
- Compose reads the same `.env` as native development but sets the database and Redis hosts itself (see [system settings](concepts/system-settings.md#in-compose)).
- Postgres data is in the named volume `postgres-data`, which outlives the containers.
- When stopped, `worker` gives its jobs 5 seconds to finish and puts the rest back in the queue. It reports its health to Redis every 30 seconds through arq's health check, which `python -m app.modules.jobs.worker --check` reads. That command is its health check in Compose, where a stuck worker shows as unhealthy within about a minute. Compose waits 20 seconds before killing it, since giving back a job that hangs can take 9.
- Migrations are applied by an explicit command (`alembic upgrade head`), never by `server` or `worker` on startup, since the two would race. In Compose, `migrate` runs it. The [README](../README.md#migrations) explains the workflow.
- The history store's Parquet files sit on a host directory bind-mounted into `worker` (read-write, the only writer) and `server` (read-only).
- OpenD has no official Docker image as far as known; community images exist. Before using one, confirm it pulls the official OpenD binary and supports headless first-login phone verification.
- During development, OpenD runs natively on Windows.
- The second user connects through Tailscale, so no ports are exposed publicly.

### Services

| Service | Role | Starts after | Published port |
| --- | --- | --- | --- |
| `postgres` | Application data, in a named volume | | 5432 |
| `redis` | Disposable data, with no persistence and a memory cap | | 6379 |
| `migrate` | Applies the migrations, then exits | `postgres` healthy | |
| `server` | FastAPI | `migrate` succeeded, `redis` healthy | |
| `worker` | arq | `migrate` succeeded, `redis` healthy | |
| `client` | Caddy: the built client, and a proxy to `server` | `server` healthy | 8080 |
| `opend` | Market data from moomoo; not in `compose.yaml` until Phase 1 | | |

### Caddy

[Caddy](https://caddyserver.com/) is the web server in the `client` image, configured by `client/Caddyfile`. The client and the API share its address, so session cookies need no cross-origin rules.

- `/api` and everything under it goes to `server`, so an unknown path there gets the API's own error shape. If `server` is down, Caddy answers 502 with no body, which the client shows as the server being unreachable.
- Any other path returns the built file with that name, or `index.html` if there is none, so a deep link opens the app.
- Files under `/assets/` have a hash of their content in their name, so browsers keep them for a year. Browsers must check everything else, including `index.html` and the service worker, for a newer version before each use.
- It serves plain HTTP. HTTPS, where needed, comes from whatever is in front of it, such as `tailscale serve`.
- Port 8080 differs from the dev server's 5173 on purpose. A service worker belongs to an address, so on a shared one the built client's would take over the page during development.

## Service worker

The client is a progressive web app: `client/public/manifest.webmanifest` and its icons let a browser install it, and a service worker lets it open offline.

- It caches only the client's own built files, and answers any page address with the cached `index.html`. It never caches or answers `/api`, so offline the app opens and says it can't reach the server rather than showing old data. Fonts come from Google Fonts and aren't cached, so offline text uses the system font.
- A new version is downloaded in the background and waits. The app asks the user to reload, and only the tab where they accept reloads; other open tabs keep their prompt. One gap remains: React Router reloads a tab by itself when it can't load a page's code, which can happen when a tab still on the old version opens a page it hasn't loaded yet. With a single page this can't happen, so it must be solved when the second is added. An open app looks for a new version every hour and whenever it comes back into view.
- Workbox (`workbox-build`) generates it after the build, from the `buildEnd` hook in `client/react-router.config.ts`. `vite-plugin-pwa` 2.0.0 was tried first and doesn't work with React Router 8 in framework mode: it ignores React Router's output folder, and runs before `index.html` is written, so its file list was empty. The build fails if Workbox warns, for example about a file too big to cache.
- `pnpm dev` has no service worker. Browsers allow one only over HTTPS or on `localhost`, so installing from another device through Tailscale needs HTTPS, which `tailscale serve` can provide.

## Configuration

- Connection details and secrets (database and Redis URLs, the history folder, OpenD's host and port, the OpenAI key, the Discord webhook) are environment variables, read into one `SystemSettings` class from `.env`. `.env.example` is committed; `.env` never is. See [system settings](concepts/system-settings.md).
- Which provider serves which market data capability is code in `providers.py`, not configuration (see [wiring](concepts/market-data.md#wiring-sources)).
- moomoo login credentials live in OpenD's own configuration, not in Chrysos.

## External dependencies

### Adapters

This list is non-exhaustive. Every external dependency sits behind an interface so providers can be swapped.

| Interface            | Responsibility                                                                                        | First implementation                                 |
| -------------------- | ----------------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| `MarketDataProvider` | Quotes, option chains, bars, earnings and estimates, fundamentals, rates, corporate actions, split into capability interfaces (see [providers](concepts/market-data.md#providers)) | yfinance (Phase 0), moomoo (OpenD) from Phase 1, Treasury for rates; fundamentals and estimates to verify |
| `BrokerProvider`     | Positions and fills (read-only)                                                                       | None yet; interface only                             |
| `NewsSource`         | Fetch and parse news items                                                                            | Generic RSS                                          |
| `LLMProvider`        | Summaries and digests                                                                                 | OpenAI                                               |
| `Channel`            | Broadcast public notifications outside the app; optional                                              | Discord webhook                                      |

Each market data provider makes its vendor calls through a gateway that applies a shared [rate limiter](concepts/rate-limiting.md) and logs every call (see [the gateway](concepts/market-data.md#the-gateway) and [ADR 0014](adr/0014-providers-own-how-they-call-their-vendor.md)).

Broker credentials, if ever added, are read-only. Chrysos records trades and never places orders.

### Market data providers

Each capability (`ChainSource`, `QuoteSource`, `BarSource`, `EarningsSource`, `FundamentalsSource`, `RateSource`, `CorporateActionSource`) is wired to exactly one provider in `Sources`, or left unwired, with no fallback between them (see [market data](concepts/market-data.md#wiring-sources)).

- yfinance: chains, quotes and bars for Phase 0, while OpenD is evaluated (see [roadmap.md](roadmap.md)). Its bars are always split-adjusted, so it can't supply unadjusted history.
- moomoo OpenAPI via OpenD: the long-term provider for chains, quotes, bars and corporate actions, and the source of recorded history from Phase 1.
- US Treasury (home.treasury.gov): the daily par yield curve, behind `RateSource`. Free and official.
- Bought history (Phase 2): loaded by an importer script, not a provider; the vendor is not chosen yet.

#### moomoo OpenD

> Open: see [OQ-006](open-questions.md#oq-006)

### LLM

- OpenAI Platform, behind `LLMProvider`. Spend is capped near USD 5 a month (see [news and digests](concepts/news-and-digests.md#llm-budget)).

### Notifications

- In-app notifications are rows in Postgres that the inbox reads, not an adapter (see [notifications](concepts/notifications.md#visibility-and-the-inbox)).
- Channels broadcast public notifications outside the app. Each is optional: a self-hosted deployment turns on the ones it wants by filling in their settings, and works fully with none (see [channels](concepts/notifications.md#channels)).
- Discord is the first channel: one webhook into a shared server. The webhook URL works as a credential, since anyone holding it can post, so it is set as an environment variable (`DISCORD_WEBHOOK_URL`, see [system settings](concepts/system-settings.md#variables)) rather than stored in the database.

### News feeds

Candidate sources are CNBC, MarketWatch, Nasdaq, Fed press releases, SEC EDGAR, and per-ticker feeds from Yahoo Finance and Google News. Avoid scraping the Unusual Whales Discord or site; replicating their calculations from raw data is the cleaner path.

> Open: see [OQ-007](open-questions.md#oq-007)
