# Chrysos architecture

Stack, deployment and external dependencies. For how the system behaves, see the [concepts](README.md#concepts); for the data model, see the index in [data-model.md](references/data-model.md).

## Stack

**Frontend**
- Typescript (pnpm)
- React Router (framework mode)
- shadcn/ui for components library base
- Redux (RTK Query) for state management and frontend caching of API calls
- TradingView `lightweight-charts` for charting

**Backend**
- Python (uv)
- FastAPI
- SQLModel as the ORM
- Alembic for migrations

**Data stores**
- PostgreSQL: application data (users, playbooks, journal, screeners, alerts, news).
- Redis: disposable data only, such as cached chain fetches and quotes, and the shared rate-limiter state. Anything that must survive a restart lives in Postgres or the history store. If the worker ever needs a job queue, it uses Redis as the broker.
- History store: [history](concepts/market-data.md#history) (chain snapshots and daily bars) as Parquet files, partitioned by market date and queried with DuckDB through the `HistoryStore` interface. Recorded from Phase 1; bought history lands in the same layout (see [ADR 0010](adr/0010-market-history-in-parquet.md)).

## Deployment

- Docker Compose stack: `postgres`, `redis`, `server`, `worker`, `client`, `opend`.
- The history store's Parquet files sit on a host directory bind-mounted into `worker` (read-write, the only writer) and `server` (read-only).
- OpenD has no official Docker image as far as known; community images exist. Before using one, confirm it pulls the official OpenD binary and supports headless first-login phone verification.
- During development, OpenD runs natively on Windows.
- The second user connects through Tailscale, so no ports are exposed publicly.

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
| `Notifier`           | Deliver alert events and digests                                                                      | Discord webhook (shared server, public alert events only) |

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

- Discord, behind `Notifier`: one webhook into a shared server, for public alert events only (see [alerts](concepts/alerts.md#delivery)). The webhook URL works as a credential, since anyone holding it can post, so it is set as an environment variable (`DISCORD_WEBHOOK_URL`, see [system settings](concepts/system-settings.md#variables)) rather than stored in the database.
- In-app notifications, a second `Notifier` for private alert events, come later (see [roadmap.md](roadmap.md#future-plans)).

### News feeds

Candidate sources are CNBC, MarketWatch, Nasdaq, Fed press releases, SEC EDGAR, and per-ticker feeds from Yahoo Finance and Google News. Avoid scraping the Unusual Whales Discord or site; replicating their calculations from raw data is the cleaner path.

> Open: see [OQ-007](open-questions.md#oq-007)
