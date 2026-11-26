# Scheduling and time

- All timestamps are stored in UTC.
- All market-session logic runs in `America/New_York`, so US daylight saving changes are handled correctly. Half days and holidays come from the market calendar.
- User-facing schedules (weekly review) use each user's own timezone.
- Scheduled jobs:
  - Capture jobs, which write [history](market-data.md#capture-jobs): end-of-day chain snapshots (15:45 ET) and daily bars (17:00 ET), from Phase 1.
  - Refresh jobs, which update [reference data](market-data.md#reference-data): earnings, earnings expectation captures, fundamentals, the rate curve, corporate actions and the screener universe.
  - Nightly screener, news polling, session digests, management trigger checks, review reminders, and deleting provider call logs older than 30 days.
- One-off loads such as the daily bar backfill are scripts run by hand, not scheduled jobs (see [scripts and importers](market-data.md#scripts-and-importers)).

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### JobRun
- `id`
- `job_name` (chain_snapshot, daily_bars, screener, news_poll, digest, management_check, review_reminder, earnings_refresh, earnings_capture, fundamentals_refresh, rate_curve_refresh, corporate_actions_refresh, universe_refresh, call_log_cleanup)
- `started_at`
- `finished_at`
- `status`
- `error`
- `details` (JSONB, nullable; for capture jobs, the manifest: `{targets: [...], captured: [...], failed: {symbol: error}}`, so a failed capture can be told apart from a ticker that wasn't covered)

## Related

- [Market data](market-data.md), [analytics](analytics.md), [screener](screener.md), [news and digests](news-and-digests.md) and [alerts](alerts.md), which own the scheduled jobs
