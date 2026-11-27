# 0010: Market history is stored in Parquet files, not Postgres

- Status: accepted
- Date: 2026-11-26

## Context

Chrysos records end-of-day option chains and daily bars from Phase 1, for IV rank, changes between days and Phase 2 backtesting. Chain snapshots alone come to roughly 15 million rows a year for about 20 tickers, and a bought bulk history in Phase 2 would add far more. The rows are written once by a capture job and never updated. The earlier design kept them in date-partitioned Postgres tables and planned to move them to Parquet files when backtesting arrived, with entry snapshots, earnings expectations and cached indicator results pointing at a `ChainSnapshot` header row by foreign key.

## Decision

- History (`ChainSnapshot` and `DailyBar`) is written as Parquet files from the first recorded day, partitioned by market date and queried with DuckDB. There is no history table in Postgres.
- Code reaches history only through the `HistoryStore` interface (a `Protocol`, implemented by `ParquetHistoryStore`), so the format can change without touching callers.
- Nothing in Postgres points into history. Entry snapshots copy the traded legs' quotes, earnings expectations keep their implied move with its capture time, and cached indicator values live in Redis keyed by `as_of`.
- Only capture jobs and scripts write history, adding new part files and never rewriting old ones. `worker` mounts the files read-write and `server` read-only.
- Small market tables that get updated or referenced (tickers, earnings, fundamentals, rate curve, corporate actions) stay in Postgres.

## Consequences

- No migration from Postgres to Parquet is ever needed, and bought history lands in the same layout as Chrysos's own snapshots.
- Postgres backups stay small; history is backed up by copying a folder.
- DuckDB joins the stack in Phase 1, as an embedded library rather than another service.
- History has no foreign keys or transactions. Integrity comes from the single-writer rule and from writing each file under a temporary name before renaming it.

## Considered options

- Postgres partitioned tables in Phase 1, exported to Parquet in Phase 2: builds a table that is going to be replaced, plus a migration script, and grows Postgres backups by millions of rows a year in the meantime.
- Postgres only, forever: works at Chrysos's own volume, but bulk vendor history and column scans over years of chains are what columnar files are made for.
