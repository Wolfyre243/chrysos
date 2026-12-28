# Roadmap

The rough outline and plan for Chrysos, split into phases.

## Phase 0 (MVP)

- Auth (two users, CLI-seeded, session login and logout)
- Data layer (rate limiter, cache)
  - At this point in time, we will use yfinance as the primary `MarketDataProvider` while we continue experimenting with MooMoo's OpenD and enable it in Phase 1.
- Jobs (dispatcher, job types and `Job` records, with the refresh and cleanup jobs running and the capture jobs being tested)
- Analytics registry with the starter set (forward factor, term structure, expected move, GEX, etc.)
- Rule engine and playbooks (structures, edges, add-ons and presets as code, block versions, param values, management actions, versioning with version history, public playbooks)
- Journal and trade log (notes with ticker mentions and hashtags, plans, feelings, positions, executions, entry snapshots, soft enforcement, violations)
- Ticker page (chart with trade markers and GEX levels, analytics panels)
- Weekly review (with suggestions from self-analytics)

The data layer here should be done quick to prototype the entire system, but kept easily swappable behind the `MarketDataProvider` interface for flexibility.

## Phase 1

- Screeners (two-stage, every 15 minutes while their market is open, calendar and vertical, latest hits in the app with stale-quote warnings, shared chain cache across screeners, one public screener per public playbook)
- News (configurable sources, ticker tagging, session digests read in the app, notifications for high-importance news, news markers on the ticker page)
- Gateway and rate limiter for every adapter: before building news, move the gateway setup out of `MarketDataProvider` into a shared base class, so news, LLM and channel calls use it too ([ADR 0014](adr/0014-providers-own-how-they-call-their-vendor.md), [OQ-012](open-questions.md#oq-012))
- Preserve historical data
  - Once the integration of MooMoo's OpenD is ready, start recording history: end-of-day chain snapshots and daily bars. Nothing is recorded in Phase 0, while the capture jobs are built and tested.
- Alerts and management triggers, evaluated together by the trigger check, stock hours included overnight
- In-app inbox for all notifications: management triggers, screener hits, digests, review and position reminders, users' own alerts and news
- Optional channels that broadcast public notifications, starting with a Discord webhook

## Phase 2

- Backtesting
  - Run playbooks against historical data and sweep their named parameters (and swap edges or structures) to find the best configuration for each.
- Quant foundations
  - Validation: walk-forward splits, bootstrap confidence intervals, etc.
  - Performance statistics: Sharpe, Sortino, max drawdown, Calmar, profit factor, expectancy in R-multiples, MAE/MFE.
  - Statistical indicators with a lookback `window`: z-score, percentile, rolling beta and correlation, and the realized-volatility family (close-to-close, Parkinson, Garman-Klass, Yang-Zhang, EWMA).
  - Indicator research report: for any registered indicator, forward-return relationship, information coefficient and quantile spreads.
  - Greek P&L attribution
  - Daily portfolio snapshot: net greeks, exposure, drawdown and account equity.
  - Shadow portfolio: every screener hit paper-traded per playbook version, for out-of-sample results beyond the few real trades. Screener results aren't kept, so it stores its own paper trade when a hit appears ([ADR 0012](adr/0012-screener-results-live-only-in-redis.md)).
- Per-user notification settings (which notifications each user receives, and where). Not designed yet.
- Import/export trade records via `.csv` files for versatility across brokers, and for faster entry of trade records.

## Phase 3 (planned)

More advanced quant work, building on Phase 2's backtesting and statistics.

> Items listed below are loose, vague and still subject to change, as they are early concepts.

- Advanced validation: purged k-fold with embargo, combinatorial purged cross-validation, probability of backtest overfitting, and multiple-testing corrections (White's Reality Check, Benjamini-Hochberg).
- Regime tagging at entry (volatility regime, VIX term structure, trend versus range, optionally a hidden Markov model), and performance broken down by regime.
- Factor and beta attribution: regress returns on SPY and style factors to separate edge from market or short-volatility exposure.
- Forecasting models: GARCH and HAR-RV volatility forecasts feeding the variance risk premium.
- Volatility surface work: SVI or SABR fits, skew metrics (risk reversal, butterfly), arbitrage checks, model-free implied variance, vanna and charm exposure, and implied correlation.
- Composite scores: weighted z-scored indicators that rank screener hits, while rules only gate. Needs a `universe` indicator scope for cross-sectional rank and percentile.
- Portfolio-level rules (net vega, positions per sector) through a `portfolio` operand, and sizing that computes a size: fractional Kelly, volatility targeting, CVaR.
- Portfolio risk: stress tests, historical VaR and expected shortfall, and position correlation.
- Multi-underlying legs or a basket structure, enabling pairs and statistical arbitrage (cointegration, OU half-life, Kalman hedge ratio, Hurst exponent), beta-hedged trades and dispersion.
- Strategy lifecycle (idea, backtest, paper, live, retired) with alpha-decay monitoring that compares live results with the backtest distribution.
- Auto-generated strategy tear sheet: equity curve, drawdown, monthly returns, rolling Sharpe, greek attribution, regime split, parameter heatmap and overfitting statistics.
- Event studies on earnings: implied move against the distribution of realized moves, per ticker.
- LLM sentiment stored as a time series and tested as a factor like any other indicator.
- Machine-learning extensions: triple-barrier labels and meta-labeling (see Future Plans for models on positions and market history).

## Future Plans

- More channels for public notifications, such as Telegram, and a feed others can subscribe to (Atom or JSON). Each stays optional for whoever hosts Chrysos
- A schedule or interval per screener, instead of one for all
- A logging system that stores logs, beyond the 30 days of job and provider call records
- More ways for a trigger to fire: on every evaluation while true, at most once a day, or once only (see [ADR 0005](adr/0005-triggers-fire-on-becoming-true.md))
- Pre-trade checklist: questions a playbook asks before entry, answered in the trade plan (removed from the MVP, see [ADR 0009](adr/0009-playbook-versions-point-at-immutable-block-versions.md))
- Playbook extras, if the simple model falls short: one-click apply for suggestions, user rules (rules a playbook's owner adds without a deploy), following a public playbook with personal overrides, and an optional cooling-off period before structural edits apply
- Fundamentals indicators (P/E) and the health score, once a fundamentals source is confirmed
- Research files (a business summary per ticker, shown with the notes that mention it)
- Per-user setting to require a linked thesis before entering a trade
- Earnings analysis, with an earnings calendar showing implied move and open-interest-heavy contracts
- Models on the user's positions and on stored market history
- SEC filing parser that reads specific filing sections into structured data, plus insider trades (Form 4), 13F holdings and Congress trades from public filings
- Automatic fill import from moomoo, with unplanned-position detection
- Sharing watchlists with specific users
- More indicators: IV rank and percentile once history exists, skew, vanna, charm and delta exposure alongside GEX, IV term structure and ATM IV by expiry, open interest and volume changes between daily snapshots, seasonality, and a technical-pattern and market-breadth panel
- Volatility radar that ranks the watchlist by IV anomaly
- Short interest (FINRA) and economic calendar
- Ticker page confluence view: flow, GEX and IV in one place
- AI analyst: an LLM that answers questions over Chrysos's own data (positions, snapshots, indicators), within the LLM budget
