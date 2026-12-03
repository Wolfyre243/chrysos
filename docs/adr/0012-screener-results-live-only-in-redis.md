# 0012: Screener results live only in Redis

- Status: accepted
- Date: 2026-12-01

## Context

Screeners used to run once a night and store every run and hit in Postgres (`ScreenerRun`, `ScreenerResult`). They now run every 15 minutes while the market is open, so each run replaces the one before it within minutes, and users look at the latest hits rather than at past runs. Redis here is a disposable cache without persistence, so anything stored only there can disappear at any time.

## Decision

- A screener's latest hits are one Redis key per screener, overwritten by each successful run and kept for 4 days so they last through a long weekend. The frontend polls them through the API.
- There are no `ScreenerRun` and `ScreenerResult` tables. A run is a [Job](../concepts/scheduling-and-time.md#job) whose `details` hold the playbook version and the counts of each stage.
- New hits are copied into the notification that announces them, which lives in Postgres. Finding which hits are new reads that market date's notifications, so a Redis restart never announces the same hits twice.

## Consequences

- Losing Redis empties the screener pages until each screener's next run. Nothing has to be rebuilt by hand.
- Past runs can't be browsed. Only the hits that raised a notification can be looked up later.
- A position can't point at the hit it came from, only at the screener ([OQ-009](../open-questions.md#oq-009)). The legs and indicator values are kept by the trade plan and the entry snapshot.
- Anything that needs hits over time must store its own copy when they appear. The Phase 2 shadow portfolio does this with its paper trades.
- A screener run no longer freezes a playbook version, since no row references it. Only positions do.

## Considered options

- Runs and hits in Postgres: keeps full history and gives positions a row to point at, but stores dozens of nearly identical result sets a day per screener that nothing in the app reads.
- Only the latest run in Postgres: survives a restart, but adds a table for data the next run recomputes for free.
