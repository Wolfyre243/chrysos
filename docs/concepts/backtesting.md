# Backtesting

A way to replay historical data and test various strategies.

Note: Early concept only; information here is not finalised.

- Replays stored snapshot dates through the same screener, rules, selectors and management triggers as live trading, plus a fill model (fill at mid or mid plus a share of the spread, commissions). Indicators are pure functions of data as of a date, and nothing reads the wall clock.
- A backtest run records the playbook version, params, data range, fill assumptions, code version and seed, so it can be reproduced. Simulated trades are kept apart from real ones.

> Needs a decision on a historical options data source first: own snapshots alone start with no history, and free historical chains don't exist. Stock-only strategies can be backtested on price history from the start.