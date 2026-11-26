# Backtesting

A way to replay historical data and test various strategies. Phase 2.

Note: Early concept only; information here is not finalised.

- Replays recorded market dates through the same screener, rules, selectors and management triggers as live trading, plus a fill model (fill at mid or mid plus a share of the spread, commissions).
- The run drives [`MarketData`](market-data.md#the-marketdata-service) with a `ReplayClock` instead of the live clock. Reads then come only from [history](market-data.md#history), only rows already visible at the clock's time are returned, and anything later is refused, so there is no lookahead. Indicators and rules run unchanged, since they never read the wall clock (see [ADR 0011](../adr/0011-providers-are-live-only.md)).
- Corporate actions are read as of their `declared_date`, and capture manifests in [JobRun](scheduling-and-time.md#jobrun) tell a missed capture apart from a ticker that wasn't covered that day.
- A backtest run records the playbook version, params, data range, fill assumptions, code version and seed, so it can be reproduced. Simulated trades are kept apart from real ones.

## Data

- Chrysos's own chain snapshots start in Phase 1, so options history is short at first. Stock-only strategies can use the daily bars backfilled at the start of Phase 1.
- Longer options history means buying it. Bought history is loaded by an importer into the same Parquet layout as Chrysos's own snapshots, tagged with the vendor as `provider` (see [scripts and importers](market-data.md#scripts-and-importers)).

> Needs a decision on which historical options vendor to buy from, and how it delivers data.
