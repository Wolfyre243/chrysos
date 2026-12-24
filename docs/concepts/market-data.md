# Market data

How Chrysos gets market data, caches it, and records the history that is hard to get later.

## The `MarketData` service

Every consumer (analytics, the screener, the rule engine, the ticker page, the journal, capture jobs) reads market data through one internal service, `MarketData`. Nothing else calls a provider. `MarketData` has one method per kind of data (`quote`, `expirations`, `chain`, `daily_bars`, `earnings`, `fundamentals`, `rate_curve`, `corporate_actions`) and decides where each answer comes from. Two more methods serve the rule engine:

- `quotes(symbols)` is the batch version of `quote`. It reads the cache first, asks the provider wired to `quotes` only for the symbols missing, caches those, and returns every answer, failures included. The provider decides how to batch its vendor calls. Jobs call it right before they evaluate and ignore what it returns, because evaluation reads each quote back from the cache.
- `option(contract)` returns one contract's [chain row](#building-a-chain) from the cached chain of its expiry, fetching the chain on a miss. A contract that isn't in the chain raises `NotListed`.

```python
# one batched call; evaluate reads these from the cache
await data.quotes(symbols)
```

It is built with a `Clock`, which says what "now" is:

- `LiveClock`: wall time. Used by the app and the worker.
- `ReplayClock`: a time set by a backtest, which moves it forward day by day.

Indicators and rules never pass dates around or read the wall clock; they ask `MarketData`, and the clock decides. Reads are routed like this:

| Clock  | Requested market date | Source |
| ------ | --------------------- | ------ |
| Live   | today                 | Redis cache; on a miss, the provider, whose answer is cached |
| Live   | a past date           | [History](#history) only. A date that wasn't recorded raises `NotRecorded`; the provider is never asked |
| Replay | up to `now()`         | History only, and only rows already visible at `now()` (see [visibility](#visibility)) |
| Replay | after `now()`         | Refused: that would be lookahead |

There is no fallback between providers. If the provider for a capability fails, the read raises `ProviderFailed` (see [failures](#failures)) and rules see an unknown value, which the [rule engine](rule-engine.md) already handles. Silently asking a second provider would mix sources in history.

See [ADR 0011](../adr/0011-providers-are-live-only.md) for why providers never take an "as of" date.

### Building a chain

A `ChainSource` returns only what its vendor says about each option. `MarketData.chain` adds what belongs to the underlying and the market, so providers never need to know about each other:

```python
@dataclass(frozen=True)
class ChainRow:
  quote: OptionQuote  # from ChainSource
  underlying_price: float | None  # the rest from QuoteSource
  underlying_bid: float | None
  underlying_ask: float | None
  dividend_yield: float | None
  rate: float | None  # from the latest RateCurve
  provider: str  # who supplied the option quote
  fetched_at: datetime
```

- A `ChainRow` holds the same values as a [ChainSnapshot](#chainsnapshot) row, so a chain looks the same whether it was fetched now or read from history.
- If the underlying's quote or the rate can't be read, those values are `None` and the chain is still returned. Indicators that need them are unknown. If the option quotes themselves can't be read, the whole read fails.
- The row is built when the chain is fetched and cached whole. Adding a newer underlying price to older option prices would skew any IV or greek computed from them. The underlying's quote can itself come from the cache, so it is at most 60 seconds older than the option quotes during stock hours.
- A chain with no `underlying_price` isn't cached, so the next read tries again instead of repeating the gap for 10 minutes.

## Providers

A provider is an adapter that translates one vendor's API into Chrysos models. It decides how to call its vendor: how many calls a question takes, how they are batched, which limits they count against and what is worth keeping between them. `MarketData` only asks the question. See [ADR 0014](../adr/0014-providers-own-how-they-call-their-vendor.md) for why.

- `MarketDataProvider` is an abstract base class carrying the provider's `name` (`moomoo`, `yfinance`, `treasury`), which is written to the `provider` column of everything it supplies, and its vendor's [limits](rate-limiting.md#declaring-limits).
- What a provider can do is split into small capability interfaces, each a `Protocol` whose methods are marked `@abstractmethod`, so a provider that forgets a method fails at startup instead of silently returning `None`.
- A provider subclasses `MarketDataProvider` and every capability it implements. Capabilities return Chrysos models (`OptionQuote`, one contract's identity, prices, IV and greeks; `DailyBar`; …), never vendor DataFrames or vendor codes. A provider fills in only what its vendor supplies, and `MarketData` [combines the rest](#building-a-chain).
- A capability asks for what Chrysos needs, not for what one vendor's API looks like. `ChainSource.chain` returns every contract of one expiry, priced. yfinance answers it with one call; moomoo lists the contracts and then prices them in batches of 400.
- Capability methods are `async`. Vendor SDKs block, so the [gateway](#the-gateway) runs them in a thread.
- Each capability is wired to exactly one provider in [`Sources`](#wiring-sources), built in one typed Python module, so the type checker verifies the wiring.

```python
class ChainSource(Protocol):
  @abstractmethod
  async def expirations(self, symbol: str) -> list[date]: ...

  @abstractmethod
  async def chain(self, symbol: str, expiry: date) -> list[OptionQuote]: ...
```

### The gateway

Each provider has two helpers, which the base class builds from its `name`, `limits` and `endpoints`:

```python
class MarketDataProvider(ABC):
  name: ClassVar[str]
  limits: ClassVar[dict[str, Limit]]
  endpoints: ClassVar[dict[str, list[str]]]

  def __init__(self, infra: ProviderInfra):
    self.gateway = ProviderGateway(
      self.name, self.limits, self.endpoints, infra.limiter, infra.call_log
    )
    self.cache = Cache(infra.redis).namespaced(f"p:{self.name}")
```

- `self.gateway` makes vendor calls. For each one it waits for the [rate limiter](rate-limiting.md#waiting-and-priority), runs the call in a thread, writes a [ProviderCallLog](#providercalllog) row, and raises `ProviderFailed` if the call fails.
- `self.cache` avoids vendor calls. It holds data only this provider understands (see [caching](#caching)).

`ProviderInfra` is a frozen dataclass of what providers share: the Redis client, the rate limiter and the call log. It is built once per process and passed in (see [startup](system-settings.md#startup)). Tests use `ProviderInfra.in_memory()`.

Provider code reaches the gateway through a decorator on each vendor method:

```python
def vendor_call(endpoint: str):
  def wrap(fn):
    @functools.wraps(fn)
    async def run(self, *args, **kwargs):
      return await self.gateway.call(endpoint, fn, self, *args, **kwargs)

    run.__vendor_endpoint__ = endpoint
    return run

  return wrap
```

A vendor method is a plain blocking `def` that makes one SDK call and raises if it fails. The decorator makes it awaitable:

```python
class MoomooProvider(MarketDataProvider, ChainSource, QuoteSource):
  name = "moomoo"
  limits = {...}  # see rate limiting
  endpoints = {...}

  def __init__(self, infra: ProviderInfra, host: str, port: int):
    super().__init__(infra)
    self._ctx = OpenQuoteContext(host, port, is_async_connect=True)
    self._ctx.set_sync_query_connect_timeout(5)

  async def chain(self, symbol: str, expiry: date) -> list[OptionQuote]:
    codes = await self._contract_codes(symbol, expiry)  # from self.cache
    quotes = []
    for batch in batched(codes, 400):
      rows = await self._get_option_snapshot(batch)
      quotes += [self._to_quote(row) for row in rows]
    return quotes

  @vendor_call("option_snapshot")
  def _get_option_snapshot(self, codes: Sequence[str]) -> list[dict]:
    ret, data = self._ctx.get_market_snapshot(list(codes))
    self._check(ret, data)  # raises VendorRateLimited or MoomooError
    return data.to_dict("records")
```

- The endpoint is named once, on the vendor method. When a provider class is defined, `__init_subclass__` checks that its `@vendor_call` endpoints, `endpoints` and `limits` all match, so a typo stops the process at startup.
- The SDK client is used only inside `@vendor_call` methods. Nothing enforces this, so look for it in review.
- One moomoo client can serve several threads at once: the SDK locks its shared state, and each request waits for its own reply.
- By default, moomoo's client blocks until OpenD answers, both when it is created and on every call. `is_async_connect` and the connect timeout turn an OpenD that isn't running into failed reads instead of a process that never starts.

### Capabilities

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

- The wiring is code in `providers.py`, never configuration. `build_sources(settings, infra)` constructs each provider with the shared `ProviderInfra` and its own values from [system settings](system-settings.md), and returns `Sources`. The type checker rejects a provider wired to a capability it doesn't implement, so a wrong wiring never reaches runtime. There is no string config, no registry of provider names and no `isinstance` check.
- Changing a provider is a commit and a deploy, never an edited value: the adapter has to exist anyway, and the change shows in the `provider` column of everything recorded afterwards.
- A field set to `None` is an unwired capability: no provider supplies it yet, as with earnings and fundamentals until [OQ-006](../open-questions.md#oq-006) is settled. Startup logs every unwired capability, and reads of one raise `CapabilityUnwired`.
- There is one wiring for every environment. Development runs the same `providers.py` as production; if OpenD isn't running, moomoo's reads fail like any provider outage. There is no "fake" profile, because a worker started on the wrong one would write fake rows into history, which is never deleted. Tests build `Sources(...)` directly with fake providers.
- `Sources` is built once per process at startup and passed to `MarketData` (see [startup](system-settings.md#startup)).

```python
# providers.py, Phase 0
def build_sources(settings: SystemSettings, infra: ProviderInfra) -> Sources:
  yf = YFinanceProvider(infra)
  return Sources(
    chains=yf,
    quotes=yf,
    bars=yf,
    earnings=None,
    fundamentals=None,
    rates=TreasuryProvider(infra),
    corporate_actions=yf,
  )
```

From Phase 1, `chains`, `quotes`, `bars` and `corporate_actions` point at `MoomooProvider(infra, host=settings.opend_host, port=settings.opend_port)`.

### Failures

A read can fail in four ways, each with its own exception so callers can say what went wrong. All four subclass `MarketDataError`, which subclasses Chrysos's shared [`AppError`](rule-engine.md#why-an-operand-is-unknown), so each has a stable `code`, a message and details:

| Exception                              | When                                                                  | Lasts                                     |
| -------------------------------------- | --------------------------------------------------------------------- | ----------------------------------------- |
| `CapabilityUnwired(capability)`        | The capability has no provider in `Sources`                           | Until a deploy wires one                  |
| `ProviderFailed(provider, endpoint)`   | A vendor call errored or timed out, such as OpenD not running, or an interactive call found no room in a [rate limit](rate-limiting.md#waiting-and-priority) in time | Usually briefly; the failure is cached for `FAILED_READ_TTL`, then the next read tries again |
| `NotRecorded(market_date)`             | A past date was asked of history and nothing was recorded for it      | For good, unless an import fills it        |
| `NotListed(contract)`                  | `option(contract)` found no such contract in its expiry's chain       | Until the contract is listed              |

- Direct readers (the ticker page, the journal's entry snapshot, API routes) turn each into its own message, such as "Earnings has no provider configured" or "moomoo didn't respond".
- The rule engine turns each into an [unknown result](rule-engine.md#unknown-and-null). The outcome stays true, false or unknown with no reason, and the error is kept on the [evaluated operand](rule-engine.md#what-evaluate-returns) so the UI can explain it.

#### Failed reads are cached

`MarketData` handles failures itself, so no caller has to. A `ProviderFailed` is cached under the same key as the answer would have been, for `FAILED_READ_TTL` (30 seconds, a constant), and a read that finds it raises it again without a vendor call:

```python
async def quotes(self, symbols: list[str]) -> dict[str, Quote | ProviderFailed]:
  cached = await self.cache.get_many(f"quote:{s}" for s in symbols)
  missing = [s for s in symbols if s not in cached]
  try:
    fetched = await self.sources.quotes.quotes(missing)
  except ProviderFailed as err:
    fetched = {s: err for s in missing}  # one failure covers every symbol
  for symbol, answer in fetched.items():
    failed = isinstance(answer, AppError)
    await self.cache.set(
      f"quote:{symbol}", answer, FAILED_READ_TTL if failed else quote_ttl()
    )
  return cached | fetched
```

- When the batch for 600 tickers fails, every rule that reads one of those quotes finds the cached failure and is unknown, with no further calls to a provider that is already down. Pages see the same failure for the same 30 seconds.
- A failure is stored as its `to_dict()` and rebuilt with `AppError.from_dict`.
- Only `ProviderFailed` is cached. `CapabilityUnwired`, `NotRecorded` and `NotListed` cost no vendor call to find again.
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

- Each provider declares its vendor's limits, and its gateway waits for the shared rate limiter before every call. Pages go ahead of jobs, and long jobs spread their calls over time instead of trying to get around limits. See [rate limiting](rate-limiting.md).
- Every vendor call is logged in [ProviderCallLog](#providercalllog) so quota usage and latency are visible in SQL. Rows are kept for 30 days.

## Caching

The cache holds only what can be fetched or computed again for free, and can be thrown away at any time. It lives in Redis. Anything paid for (LLM summaries) or created by users lives in Postgres, and recorded market data lives in [history](#history).

There are two layers, and neither reads the other's keys:

| Layer        | Holds                                                                  | Who decides how long |
| ------------ | ---------------------------------------------------------------------- | -------------------- |
| `MarketData` | Answers as Chrysos models, the same whichever provider gave them       | Chrysos's own rules on how old a value may be |
| Provider     | Whatever saves that provider a call, in its vendor's terms, under `p:{provider}:` | The provider, from what it knows of its vendor |

| Data                    | Key                                                  | Kept for |
| ----------------------- | ---------------------------------------------------- | -------- |
| Quote                   | `quote:{symbol}`                                     | 60 seconds during stock hours; until stocks next open otherwise |
| Expirations             | `exp:{symbol}:{market_date}`                         | Until options next open |
| Chain fetch             | `chain:{symbol}:{expiry}:{market_date}`              | 10 minutes during option hours; until options next open otherwise. Not cached without an [underlying price](#building-a-chain) |
| Daily bars (live)       | `bars:{symbol}:{market_date}`                        | Until the daily bar capture at 17:00 ET, after which history serves them |
| Intraday bars (chart)   | `ibars:{symbol}:{interval}`                          | 60 seconds |
| Indicator value         | `ind:{id}:{version}:{symbol}:{args_hash}:{as_of}`    | As long as its shortest-lived input when `as_of` is today; 7 days for a past `as_of` |
| Screener results        | `screener:{id}:latest`                               | 4 days, replaced by each run (see [screener](screener.md#results)) |
| moomoo's contract codes | `p:moomoo:contracts:{symbol}:{expiry}:{market_date}` | Until options next open |
| Rate limiter            | `rl:{provider}:{limit}` (see [its keys](rate-limiting.md#state-in-redis)) | Never expires |
| Failed read             | The key of the answer it replaces                    | `FAILED_READ_TTL`, 30 seconds (see [failures](#failed-reads-are-cached)) |

- [Stock hours and option hours](scheduling-and-time.md#market-hours) are defined in one place and differ: stocks trade overnight, options don't.
- Chain prices are kept for less than the 15-minute screener interval, so no run works from option prices fetched more than 10 minutes earlier.
- moomoo lists contracts through a call with a sixth of the quota of the one that prices them, so its provider keeps the codes for the day and most chain fetches only pay for prices. A strike listed during the day appears the next day.
- A chain fetch is always a whole expiry, never a strike window, so every reader of a key gets the same complete chain. The [screener](screener.md#pipeline) limits its fetches by expiry only.
- Redis runs without persistence. A restart empties the cache, the screener results and the job queue, which the [dispatcher](scheduling-and-time.md#lost-and-repeated-jobs) refills from Postgres; the rate limiter forgets its recent calls, so the worst case is one burst of up to twice a limit.
- `maxmemory` is 256 MB with the `volatile-lru` policy, so only keys with an expiry are evicted and the rate limiter's never are. Screener results and queued jobs can be evicted, and both recover as they do from a restart.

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
- The chain snapshot also retries a ticker with no `underlying_price` on some of its rows (see [below](#missing-underlying-price)).
- Each capture job's targets are resolved to their current symbols through [symbol changes](#symbol-changes) first.
- Expected volume is roughly 15 million option rows per year for about 20 watchlist tickers.

#### Missing underlying price

On a page, a missing underlying price is fixed by the next fetch. In a snapshot it is permanent, and without it that day's IV and greeks can't be computed reliably. So the chain snapshot treats a ticker with any row missing `underlying_price` as failed for as long as it can still try again:

```python
# at the end of an attempt
for symbol, rows in incomplete.items():
  if can_retry:  # another attempt can start before 15:58
    manifest.failed[symbol] = "no underlying price"
  else:
    history.write_chain_snapshots(rows)
    manifest.incomplete.append(symbol)
```

- A retry fetches the ticker's chain again. Nothing is written for the ticker before then, because history rows are never replaced.
- The last attempt saves the rows with an empty `underlying_price`, since the option quotes are still worth keeping, and lists the ticker as `incomplete`. If that attempt can't read the option quotes either, the ticker is `failed` and nothing is saved for it.
- A missing `rate` or `dividend_yield` causes no retry. A rate can be worked out later from [RateCurve](#ratecurve).

### Visibility

Under a `ReplayClock`, a row becomes visible at the time it would have existed live: a chain snapshot for date D at 15:45 ET on D, and a daily bar for D at 17:00 ET on D. Corporate actions are visible from their `declared_date`.

### Scripts and importers

One-off loads run by hand from `server/scripts/`, never as scheduled jobs or API endpoints. They build the server's providers and `HistoryStore` the way the server does, so they share its rate limits, standard units and file layout.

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
- `underlying_price` (spot at fetch time, nullable; see [missing underlying price](#missing-underlying-price))
- `underlying_bid`, `underlying_ask` (nullable)
- `rate` (Treasury curve interpolated to the expiry, nullable; see [rates](#rates))
- `dividend_yield` (the provider's quoted yield, nullable)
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
One row per call made to a vendor, for quota visibility. A call that never left because its wait ran out has no row. Rows older than 30 days are deleted.
- `id`
- `provider`
- `endpoint`
- `called_at`
- `status` (ok, error, rate_limited)
- `latency_ms`

## Related

- [Rate limiting](rate-limiting.md) for the kinds of limit, waiting, priority and penalties
- [Analytics](analytics.md), which computes indicators from this data
- [Screener](screener.md) for how the universe is fetched within rate limits
- [Watchlists](watchlists.md), which decide which tickers get chain snapshots
- [Backtesting](backtesting.md), which replays history with a `ReplayClock`
- [Scheduling and time](scheduling-and-time.md) for the scheduled jobs
- [Users and access](users-and-access.md) for watchlist visibility
