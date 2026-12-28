# 0011: Providers are live-only; "as of" comes from the `MarketData` clock and history

- Status: accepted
- Date: 2026-11-26

## Context

Backtests must replay history through the same indicators, rules and selectors as live trading, without lookahead, so every read of market data needs an "as of" time. The obvious place for it is a date parameter on the provider: fetch the chain as of this date. But the providers Chrysos uses (yfinance, moomoo OpenD) only serve the current chain, so an `as_of` on `ChainSource` would be a parameter no implementation could honour.

## Decision

- Provider capabilities take no date for "as of". They return what the vendor has now.
- `MarketData`, the single service every consumer reads through, is built with a `Clock`. A `LiveClock` reads today's data from the Redis cache or the provider, and past dates from history. A `ReplayClock`, set by a backtest, reads from history only, sees only rows already visible at its current time, and refuses anything later.
- Indicators and rules never pass dates or read the wall clock; they ask `MarketData`.
- Bought history doesn't come in through a historical capability on the live path. It enters through an importer that writes to the history store, shaped by how the Phase 2 vendor delivers its data.

## Consequences

- A backtest runs the exact live code path with a different clock, and lookahead is refused in one place instead of being guarded in every indicator.
- History only contains what capture jobs and importers wrote. A live read of a past date that wasn't recorded returns nothing rather than falling back to a provider.
