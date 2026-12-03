# Market data

How Chrysos gets market data, caches it, and records the history that is hard to get later.

## The `MarketData` service

Every consumer (analytics, the screener, the rule engine, the ticker page, the journal, capture jobs) reads market data through one internal service, `MarketData`. Nothing else calls a provider. `MarketData` has one method per kind of data (`quote`, `expirations`, `chain`, `daily_bars`, `earnings`, `fundamentals`, `rate_curve`, `corporate_actions`) and decides where each answer comes from.

It is built with a `Clock`, which says what "now" is:

- `LiveClock`: wall time. Used by the app and the worker.
- `ReplayClock`: a time set by a backtest, which moves it forward day by day.

Indicators and rules never pass dates around or read the wall clock; they ask `MarketData`, and the clock decides. Reads are routed like this:

| Clock  | Requested market date | Source |
| ------ | --------------------- | ------ |
| Live   | today                 | Redis cache; on a miss, rate limiter → provider → call log → Redis |
| Live   | a past date           | [History](#history) only. A date that wasn't recorded raises `NotRecorded`; the provider is never asked |
| Replay | up to `now()`         | History only, and only rows already visible at `now()` (see [visibility](#visibility)) |
| Replay | after `now()`         | Refused: that would be lookahead |

There is no fallback between providers. If the provider for a capability fails, the read raises `ProviderFailed` (see [failures](#failures)) and rules see an unknown value, which the [rule engine](rule-engine.md) already handles. Silently asking a second provider would mix sources in history.

See [ADR 0011](../adr/0011-providers-are-live-only.md) for why providers never take an "as of" date.

## Providers

A provider is an adapter that translates one vendor's API into Chrysos models. Providers are stateless and know nothing about storage, caching or rate limits; `MarketData` handles all three.

- `MarketDataProvider` is an abstract base class carrying the provider's `name` (`moomoo`, `yfinance`, `treasury`), which is written to the `provider` column of everything it supplies.
- What a provider can do is split into small capability interfaces, each a `Protocol` whose methods are marked `@abstractmethod`, so a provider that forgets a method fails at startup instead of silently returning `None`.
- A provider subclasses `MarketDataProvider` and every capability it implements. Capabilities return Chrysos models (`OptionQuote`, one contract's quote with the same fields as a [ChainSnapshot](#chainsnapshot) row; `DailyBar`; …), never vendor DataFrames.
- `ChainSource` lists an expiry's contracts separately from pricing them, because moomoo does: its chain call returns contracts without prices and allows far fewer requests (10 per 30 seconds) than the snapshot call that prices them (60 per 30 seconds, 400 contracts each). `MarketData` caches the two for different times. A provider that returns both in one call, such as yfinance, still implements both methods.
- Each capability is wired to exactly one provider in [`Sources`](#wiring-sources), built in one typed Python module, so the type checker verifies the wiring.

```python
class MarketDataProvider(ABC):
  name: ClassVar[str]


class ChainSource(Protocol):
  @abstractmethod
  def expirations(self, symbol: str) -> list[date]: ...

  @abstractmethod
  def contracts(self, symbol: str, expiry: date) -> list[OptionContract]: ...

  @abstractmethod
  def chain(self, contracts: list[OptionContract]) -> list[OptionQuote]: ...


class MoomooProvider(MarketDataProvider, ChainSource, QuoteSource, BarSource):
  name = "moomoo"
  ...
```

| Capability              | `Sources` field     | Supplies                                                            | Planned provider                         |
| ----------------------- | ------------------- | ------------------------------------------------------------------- | ---------------------------------------- |
| `ChainSource`           | `chains`            | Expirations and option chains, with the provider's IV and greeks   | yfinance (Phase 0), moomoo (Phase 1)     |
| `QuoteSource`           | `quotes`            | Quotes for stocks and options, including the quoted dividend yield | yfinance (Phase 0), moomoo (Phase 1)     |
| `BarSource`             | `bars`              | Daily and intraday bars, unadjusted                                 | yfinance (Phase 0), moomoo (Phase 1)     |
| `EarningsSource`        | `earnings`          | Earnings dates and consensus estimates                              | To verify (see [OQ-006](../open-questions.md#oq-006)) |
| `FundamentalsSource`    | `fundamentals`      | Fundamentals per reporting period                                   | To verify (see [OQ-006](../open-questions.md#oq-006)) |
| `RateSource`            | `rates`             | The daily US Treasury par yield curve                               | treasury (home.treasury.gov)             |
| `CorporateActionSource` | `corporate_actions` | Dividends, splits and other [corporate actions](#corporate-actions) | moomoo, yfinance as needed               |

### Wiring: `Sources`

`Sources` says which provider serves each capability. It is a frozen dataclass with one field per capability, each typed to that capability's `Protocol`:

```python
@dataclass(frozen=True)
class Sources:
  chains: ChainSource | None
  quotes: QuoteSource | None
  bars: BarSource | None
  earnings: EarningsSource | None
  fundamentals: FundamentalsSource | None
  rates: RateSource | None
  corporate_actions: CorporateActionSource | None
```

- The wiring is code in `providers.py`, never configuration. `build_sources(settings)` constructs each provider with its own values from [system settings](system-settings.md) and returns `Sources`. The type checker rejects a provider wired to a capability it doesn't implement, so a wrong wiring never reaches runtime. There is no string config, no registry of provider names and no `isinstance` check.
- Changing a provider is a commit and a deploy, never an edited value: the adapter has to exist anyway, and the change shows in the `provider` column of everything recorded afterwards.
- A field set to `None` is an unwired capability: no provider supplies it yet, as with earnings and fundamentals until [OQ-006](../open-questions.md#oq-006) is settled. Startup logs every unwired capability, and reads of one raise `CapabilityUnwired`.
- There is one wiring for every environment. Development runs the same `providers.py` as production; if OpenD isn't running, moomoo's reads fail like any provider outage. There is no "fake" profile, because a worker started on the wrong one would write fake rows into history, which is never deleted. Tests build `Sources(...)` directly with fake providers.
- `Sources` is built once per process at startup and passed to `MarketData` (see [startup](system-settings.md#startup)).

```python
# providers.py, Phase 0
def build_sources(settings: SystemSettings) -> Sources:
  yf = YFinanceProvider()
  return Sources(
    chains=yf,
    quotes=yf,
    bars=yf,
    earnings=None,
    fundamentals=None,
    rates=TreasuryProvider(),
    corporate_actions=yf,
  )
```

From Phase 1, `chains`, `quotes`, `bars` and `corporate_actions` point at `MoomooProvider(host=settings.opend_host, port=settings.opend_port)`.

### Failures

A read can fail in three ways, each with its own exception so callers can say what went wrong:

| Exception                              | When                                                                  | Lasts                                     |
| -------------------------------------- | --------------------------------------------------------------------- | ----------------------------------------- |
| `CapabilityUnwired(capability)`        | The capability has no provider in `Sources`                           | Until a deploy wires one                  |
| `ProviderFailed(provider, capability)` | The wired provider errored or timed out, such as OpenD not running    | Usually briefly; the next read tries again |
| `NotRecorded(market_date)`             | A past date was asked of history and nothing was recorded for it      | For good, unless an import fills it        |

- Direct readers (the ticker page, the journal's entry snapshot, API routes) turn each into its own message, such as "Earnings has no provider configured" or "moomoo didn't respond".
- The rule engine turns all three into an [unknown result](rule-engine.md#unknown-and-null). Outcomes stay true, false or unknown and carry no reason.
- An unwired capability never fixes itself, so rule validation warns about it up front instead of leaving every evaluation unknown (see [validation](rule-engine.md#validation)).

Bought history from a paid vendor in Phase 2 doesn't come in through a capability. It enters through an [importer](#scripts-and-importers) whose shape depends on how the vendor delivers data.

### Standard units

Each adapter converts its vendor's values to one standard, so stored data reads the same whatever the provider. Converting units doesn't change the information, so the values still count as raw.

| Value                       | Standard                                    |
| --------------------------- | ------------------------------------------- |
| Prices                      | USD per share                               |
| `iv`                        | Decimal, annualised (0.241, not 24.1)       |
| `delta`                     | -1 to 1, per share                          |
| `gamma`                     | Change in delta per $1 move in the underlying |
| `theta`                     | USD per share per calendar day              |
| `vega`, `rho`               | USD per share per 1 point of volatility or rate |
| `rate`, `dividend_yield`    | Decimal, annualised                         |
| Timestamps                  | UTC                                         |

The provider's IV and greeks are [fields](rule-engine.md#fields): values taken as the provider computed them. Different providers use different models, so compare `iv` across providers with care. IV and greeks Chrysos computes itself, from bid, ask, underlying price, rate and dividend yield, are [indicators](analytics.md#indicator-registry), never columns.

## Rate limiting and call logging

- A token-bucket rate limiter enforces each provider's quotas, with one bucket per provider and endpoint. Its state lives in Redis, so the `server` and `worker` processes share it. Long jobs spread their calls over time instead of trying to get around limits.
- Every provider call is logged in [ProviderCallLog](#providercalllog) so quota usage and latency are visible in SQL. Rows are kept for 30 days.

## Caching

The cache holds only what can be fetched or computed again for free, and can be thrown away at any time. It lives in Redis. Anything paid for (LLM summaries) or created by users lives in Postgres, and recorded market data lives in [history](#history).

| Data                    | Key                                                  | Kept for |
| ----------------------- | ---------------------------------------------------- | -------- |
| Quote                   | `quote:{symbol}`                                     | 60 seconds during stock hours; until stocks next open otherwise |
| Expirations             | `exp:{symbol}:{market_date}`                         | Until options next open |
| Contract list           | `contracts:{symbol}:{expiry}:{market_date}`          | Until options next open |
| Chain fetch (prices)    | `chain:{symbol}:{expiry}:{market_date}`              | 10 minutes during option hours; until options next open otherwise |
| Daily bars (live)       | `bars:{symbol}:{market_date}`                        | Until the daily bar capture at 17:00 ET, after which history serves them |
| Intraday bars (chart)   | `ibars:{symbol}:{interval}`                          | 60 seconds |
| Indicator value         | `ind:{id}:{version}:{symbol}:{args_hash}:{as_of}`    | As long as its shortest-lived input when `as_of` is today; 7 days for a past `as_of` |
| Screener results        | `screener:{id}:latest`                               | 4 days, replaced by each run (see [screener](screener.md#results)) |
| Rate-limiter bucket     | `rl:{provider}:{endpoint}`                           | Never expires |

- [Stock hours and option hours](scheduling-and-time.md#market-hours) are defined in one place and differ: stocks trade overnight, options don't.
- Chain prices are kept for less than the 15-minute screener interval, so no run works from option prices fetched more than 10 minutes earlier.
- A chain fetch is always a whole expiry, never a strike window, so every reader of a key gets the same complete chain. The [screener](screener.md#pipeline) limits its fetches by expiry only.
- Redis runs without persistence. A restart empties the cache, the screener results and the job queue, which the [dispatcher](scheduling-and-time.md#lost-and-repeated-jobs) refills from Postgres; rate-limiter buckets come back full, so the worst case is one burst up to a bucket's capacity.
- `maxmemory` is 256 MB with the `volatile-lru` policy, so only keys with an expiry are evicted and rate-limiter buckets never are. Screener results and queued jobs can be evicted, and both recover as they do from a restart.

## History

History is market data Chrysos records and never throws away. It is the source of truth for lookback indicators such as IV rank, for changes between days such as open interest, and for backtests. Free historical options data is scarce, so Chrysos builds its own.

History holds two series:

- [ChainSnapshot](#chainsnapshot): the complete option chain of each covered ticker on each market date.
- [DailyBar](#dailybar): unadjusted daily OHLCV.

Both are stored as Parquet files, partitioned by market date and queried with DuckDB, behind the `HistoryStore` interface. See [ADR 0010](../adr/0010-market-history-in-parquet.md) for why history isn't in Postgres.

- `HistoryStore` is a `Protocol` (`write_chain_snapshots`, `read_chains`, `write_daily_bars`, `read_daily_bars`, …). `ParquetHistoryStore` implements it. Callers never see the file format.
- Layout: one folder per series and market date, such as `chain_snapshot/market_date=2026-11-24/part-0.parquet`. A writer adds new part files and never rewrites existing ones; each file is written to a temporary name and then renamed, so a half-written file is never visible.
- There is no DuckDB database file, only Parquet files, so readers in `server` and `worker` never hold a lock.
- The files sit on a host directory bind-mounted into `worker` (read-write) and `server` (read-only). Backing up history is a folder copy.
- History rows are never updated or deleted, and have no `created_at` / `updated_at`; `fetched_at` records when each row was captured.

### Who writes history

Only capture jobs and scripts write history. Reads never do: an on-demand chain fetch at 15:50 never becomes the day's snapshot, and every history row comes from one known job.

Recording starts in Phase 1, once moomoo OpenD is integrated (see the [roadmap](../roadmap.md#phase-1)). Phase 0 records no history. Until enough has built up, history-dependent indicators such as IV rank and IV percentile show "insufficient history".

### Capture jobs

| Job                      | Runs                                      | Covers                                         |
| ------------------------ | ----------------------------------------- | ---------------------------------------------- |
| Chain snapshot           | 15:45 ET (12:45 on half days)             | Every watchlist ticker and every open position |
| Daily bars               | 17:00 ET (14:00 on half days)             | The screener universe, every watchlist ticker and every open position |

- The chain snapshot captures every expiry and strike, unpruned and uncleaned. It runs before the close because quotes after 16:00 are often zero or stale; data vendors snapshot at 15:45 for the same reason.
- `underlying_price` is the spot price at fetch time, not the official close. The daily bar holds the close.
- Each run records which tickers it targeted, captured and failed in its [Job](scheduling-and-time.md#job) `details`. The chain snapshot retries failed tickers until 15:58 (12:58 on half days) and then gives up, because a missed day can't be captured after the close. The manifest lets backtests and indicators tell a failed capture from a ticker that wasn't covered.
- Each capture job's targets are resolved to their current symbols through [symbol changes](#symbol-changes) first.
- Expected volume is roughly 15 million option rows per year for about 20 watchlist tickers.

### Visibility

Under a `ReplayClock`, a row becomes visible at the time it would have existed live: a chain snapshot for date D at 15:45 ET on D, and a daily bar for D at 17:00 ET on D. Corporate actions are visible from their `declared_date`.

### Scripts and importers

One-off loads run by hand from `server/scripts/`, never as scheduled jobs or API endpoints. They import the server's providers, rate limiter and `HistoryStore`, so they use the same standard units and file layout as the capture jobs.

- **Daily bar backfill** (start of Phase 1): `uv run python -m scripts.backfill_bars --years 5` loads unadjusted bars for the screener universe from moomoo. It skips any symbol and market date already in history, so it can be stopped and run again in batches to fit moomoo's historical-data quota. yfinance can't be used, because its bars are always split-adjusted. Don't run it while the 15:45 or 17:00 job is running.
- **Bought history** (Phase 2): an importer per vendor, writing through `HistoryStore` with `provider` set to the vendor. If the vendor delivers by API, it gets its own capability; if by file dump, the importer is a script that reads the files.

## Reference data

Smaller market data lives in Postgres: [Ticker](#ticker), [EarningsEvent](#earningsevent), [EarningsExpectation](#earningsexpectation), [FundamentalsSnapshot](#fundamentalssnapshot), [RateCurve](#ratecurve) and [CorporateAction](#corporateaction). These tables are small, get updated (an earnings date is confirmed, a dividend corrected), and are referenced by other tables. Refresh jobs write them and `MarketData` reads them directly; there is no Redis layer in front.

| Refresh job         | Runs                                 |
| ------------------- | ------------------------------------ |
| Earnings            | Daily                                |
| Fundamentals        | Weekly                               |
| Rate curve          | Daily, after Treasury publishes      |
| Corporate actions   | Daily                                |
| Universe            | Weekly                               |
| Earnings expectation captures | Several times as each earnings date approaches |

### Rates

The rate on each chain snapshot row comes from the daily Treasury par yield curve, interpolated linearly in days to the row's expiry, using the shortest tenor for expiries before it. The raw curve is kept in [RateCurve](#ratecurve), so bought history that arrives without rates can be filled in, and so an indicator that needs a different interpolation can read the curve itself.

### Corporate actions

Events that change a stock's shares, price history or symbol. They let indicators build adjusted price series from unadjusted bars, and price options with discrete dividends. Reads in history are point in time: a backtest only sees an action once its `declared_date` has passed.

| Type               | Meaning                                                    | Recorded from |
| ------------------ | ---------------------------------------------------------- | ------------- |
| `cash_dividend`    | A regular cash dividend                                    | Phase 1       |
| `special_dividend` | A one-off cash dividend; large ones adjust option contracts | Phase 1       |
| `split`            | A forward or reverse split, including stock dividends      | Phase 1       |
| `symbol_change`    | The ticker symbol changes                                  | Phase 1, as sources allow |
| `spinoff`          | Shareholders receive shares in a new company               | Later         |
| `merger`           | The company is acquired for cash, shares or both           | Later         |
| `delisting`        | The stock stops trading                                    | Later         |

The last three matter for survivorship bias in backtests over the universe, but free sources barely cover them, so they are filled once a source exists. The quoted dividend yield isn't a corporate action; it is stored on each [ChainSnapshot](#chainsnapshot) row.

### Symbol changes

`symbol` stays the key of [Ticker](#ticker) and of every table that refers to a ticker; there is no surrogate ID that survives renames. When FB becomes META:

1. The corporate actions refresh records a `symbol_change` with `symbol` META and `details.old_symbol` FB, and a META ticker row is created.
2. Things that look forward follow the new symbol: watchlist items and alert scopes on FB are moved to META, and capture jobs resolve FB to META before fetching.
3. Records of the past keep the old symbol: positions, executions, notes, chain snapshots and daily bars stay under FB.
4. Readers that span the rename, such as the price chart and IV rank, follow the chain of `symbol_change` actions to join FB's history with META's.

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Ticker
Populated on demand, not a maintained master list.
- `symbol` (PK)
- `name`
- `asset_type` (stock, etf, index)
- `exchange`
- `is_optionable`
- `in_universe` (bool, screener universe membership)
- `universe_source` (sp500, liquid_optionable)
- `last_refreshed_at`

### ChainSnapshot
*(history, Parquet)* One row per option contract per market date. The chain snapshot of a ticker on a date is all its rows for that date. Key: `market_date` + `contract_symbol`. Values are raw (no cleaning, no dropped rows, no gap-filling) in [standard units](#standard-units).

`symbol`, `root`, `expiry`, `strike` and `option_type` can be derived from the OCC symbol, and `underlying_*`, `rate` and `dividend_yield` repeat on every row of a chain. Both breaks from third normal form are deliberate: the schema stays flat and stable, one row per contract, for research and bought history.
- `market_date`
- `contract_symbol` (OCC)
- `symbol` (the underlying)
- `root` (OCC root; tells SPX from SPXW, and AAPL from an adjusted AAPL1)
- `expiry`
- `strike`
- `option_type` (call, put)
- `multiplier` (shares per contract, normally 100; differs on contracts adjusted after a split or special dividend)
- `bid`, `ask`, `bid_size`, `ask_size`
- `last`, `open`, `high`, `low`
- `volume`
- `open_interest` (as of the previous close, since OCC updates it overnight)
- `iv`, `delta`, `gamma`, `theta`, `vega`, `rho` (the provider's model, nullable)
- `underlying_price` (spot at fetch time)
- `underlying_bid`, `underlying_ask`
- `rate` (Treasury curve interpolated to the expiry; see [rates](#rates))
- `dividend_yield` (the provider's quoted yield)
- `quoted_at` (the provider's quote time, nullable)
- `provider`
- `fetched_at`

Exercise style and settlement are not stored; they follow from `root` and the ticker's `asset_type`.

### DailyBar
*(history, Parquet)* Unadjusted daily OHLCV. Key: `symbol` + `market_date`. Adjusted series are derived from [corporate actions](#corporate-actions), never stored, because a provider's adjusted close changes for every past day after each dividend.
- `symbol`
- `market_date`
- `open`, `high`, `low`, `close`
- `volume`
- `provider`
- `fetched_at`

### CorporateAction
Unique on (`symbol`, `action_type`, `ex_date`); a refresh updates the row when a provider corrects an event.
- `id`
- `symbol` → Ticker
- `action_type` (cash_dividend, special_dividend, split, symbol_change, spinoff, merger, delisting)
- `ex_date`
- `declared_date` (nullable; some sources don't provide it, and an action without it can't be used safely in point-in-time reads before its `ex_date`)
- `details` (JSONB, shape depends on `action_type`, validated in code per type)
- `provider`
- `fetched_at`

Examples of `details`:

| `action_type`   | `details` |
| --------------- | --------- |
| `cash_dividend` | `{"amount": 0.26, "record_date": "2026-11-10", "pay_date": "2026-11-13"}` |
| `split`         | `{"from": 1, "to": 10}` |
| `symbol_change` | `{"old_symbol": "FB"}` |
| `merger`        | `{"acquirer": "ABC", "cash_per_share": 12.5, "shares_per_share": 0.3}` |

### RateCurve
The daily Treasury par yield curve, as published. Unique on (`market_date`, `tenor`).
- `market_date`
- `tenor` (1M, 2M, 3M, 4M, 6M, 1Y, 2Y, …, 30Y)
- `yield` (decimal, as published on a bond-equivalent basis)
- `provider`
- `fetched_at`

### EarningsEvent
- `id`
- `symbol` → Ticker
- `date`
- `timing` (before_open, after_close, unknown)
- `is_confirmed`
- `source`

### EarningsExpectation
What the market expects ahead of an earnings event. Captured more than once as the date approaches.
- `id`
- `earnings_event_id` → EarningsEvent
- `captured_at`
- `implied_move_pct` (options-implied move to the first expiry after the report)
- `eps_estimate` (consensus, nullable)
- `revenue_estimate` (consensus, nullable)
- `source`

### FundamentalsSnapshot
Fundamentals for one reporting period, used by fundamentals indicators such as P/E and the health score.
- `id`
- `symbol` → Ticker
- `period_end`
- `period_type` (quarter, annual, ttm)
- `revenue`
- `revenue_growth_yoy`
- `gross_margin`, `operating_margin`, `net_margin`
- `eps`
- `pe_ratio` (at capture time)
- `other` (JSONB, further metrics the provider returns)
- `source`
- `captured_at`

### ProviderCallLog
For quota visibility. Rows older than 30 days are deleted.
- `id`
- `provider`
- `endpoint`
- `called_at`
- `status`
- `latency_ms`

## Related

- [Analytics](analytics.md), which computes indicators from this data
- [Screener](screener.md) for how the universe is fetched within rate limits
- [Watchlists](watchlists.md), which decide which tickers get chain snapshots
- [Backtesting](backtesting.md), which replays history with a `ReplayClock`
- [Scheduling and time](scheduling-and-time.md) for the scheduled jobs
- [Users and access](users-and-access.md) for watchlist visibility
