# Scheduling and time

- All timestamps are stored in UTC.
- All market-session logic runs in `America/New_York`, so US daylight saving changes are handled correctly. Half days and holidays come from the market calendar.
- User-facing schedules (weekly review) use each user's own timezone.

## Market hours

US stocks move to 23/5 trading on 6 December 2026, before Chrysos is deployed, so the design assumes it from the start. Stocks and options keep different hours:

| | Hours (ET) |
| --- | --- |
| Stock hours | Sunday 21:00 to Friday 20:00, with a pause from 20:00 to 21:00 each day |
| Regular hours | 09:30 to 16:00 on trading days (13:00 on half days) |
| Option hours | The same as regular hours |

- A market date runs from 21:00 ET the evening before to 20:00 ET. A quote from Sunday 21:30 belongs to Monday.
- Some options also trade before and after regular hours on Cboe. Chrysos doesn't cover those sessions yet.
- These hours, the screener windows and the stale-quote limit are constants in one module, `app/common/market_hours.py`. Nothing else spells out a session time, so following a change in the market means editing that file.

> Open: see [OQ-010](../open-questions.md#oq-010)

## Jobs

Background work runs in `worker`. Each kind of work is a job type, declared in code, and each run of one is a [Job](#job) row in Postgres ([ADR 0013](../adr/0013-one-dispatcher-with-jobs-in-postgres.md)). One-off loads such as the daily bar backfill are scripts run by hand, not jobs (see [scripts and importers](market-data.md#scripts-and-importers)).

A job type declares:

| Property | Meaning |
| --- | --- |
| `type` | Identifier, such as `chain_snapshot` |
| `schedule` | When its slots fall: `Daily(time)`, `Every(interval, window)` or `Weekly(day, time, timezone)`. Each names its calendar: trading days or every day |
| `subjects` | Optional. Lists what to run it for, one job per subject with its own `key`, such as every enabled screener (`screener:42`) or every user with a review due (`user:2`) |
| `catch_up` | How late a slot may still start |
| `retry` | Maximum attempts and the wait between them |
| `timeout` | How long one attempt may take |

The job types:

| Type | Runs |
| --- | --- |
| `chain_snapshot`, `daily_bars` | The [capture jobs](market-data.md#capture-jobs), from Phase 1 |
| `earnings_refresh`, `earnings_capture`, `fundamentals_refresh`, `rate_curve_refresh`, `corporate_actions_refresh`, `universe_refresh` | The refresh jobs, which update [reference data](market-data.md#reference-data) |
| `screener` | Every 15 minutes per screener, inside its [window](screener.md#when-screeners-run) |
| `trigger_check` | Every 5 minutes in regular hours, every 15 minutes in the rest of stock hours (see [the trigger check](notifications.md#the-trigger-check)) |
| `review_reminder` | Weekly, on each user's review day and time |
| `news_poll`, `digest` | See [news and digests](news-and-digests.md) |
| `cleanup` | Daily: deletes provider call logs and jobs older than 30 days, except the capture jobs, whose manifests are kept for good |

### The dispatcher

arq runs one cron job, the dispatcher, every minute. Each time it:

1. Works out which slots of each job type and subject have come due, from the schedule and the market calendar.
2. Inserts a `Job` row for each slot that should run, with status `queued`. The unique constraint makes a second insert of the same slot a no-op.
3. Enqueues the row's id in arq under the id `{type}:{key}:{scheduled_for}`.
4. Recovers lost jobs (see below).

The worker then runs the job type's handler through one shared runner, which marks the row `running`, then `succeeded` or `failed`, and counts attempts. arq only ever carries a job id.

### Overlap and catch-up

- Two jobs of the same type and key never run at once. While one is queued or running, the dispatcher creates no other for that pair.
- Only the latest due slot runs. Older ones that never ran are written with status `missed`, so a gap shows up and an outage isn't followed by a burst of old runs.
- A slot starts only within its `catch_up`. After that it is written as `missed`. The chain snapshot's ends at 15:58 ET (12:58 on half days), because quotes after the close aren't a valid snapshot.
- A failed attempt goes back to `queued` and is retried after a wait, until its attempts or its `catch_up` run out. Then it is `failed`.
- A capture job's retry fetches only the tickers its manifest lists as failed. The runner tells the handler whether another attempt can still start, because the chain snapshot's last attempt saves tickers it would otherwise retry (see [missing underlying price](market-data.md#missing-underlying-price)).

### Lost and repeated jobs

Redis has no persistence and may evict queued jobs, and arq runs a job again if the worker stops in the middle of it. So each minute the dispatcher also looks for:

- rows `queued` for more than 2 minutes, which it enqueues again under the same id (arq ignores the call if it still has the job);
- rows `running` for longer than their `timeout`, which count as a failed attempt.

Either becomes `failed` once its `catch_up` has passed. arq keeps no results (`keep_result=0`), since it refuses an id whose result it still holds. Every handler must be safe to run twice.

### Code layout

```text
server/app/
  common/
    market_hours.py       # stock, regular and option hours, screener windows, stale-quote limit
  modules/
    jobs/
      registry.py         # JobType, Daily, Every, Weekly, @job_type
      dispatcher.py       # due slots, Job rows, catch-up, recovery
      runner.py           # wraps every handler: status, attempts, retries
      queue.py            # enqueue(job): the only place that adds to arq's queue
      worker.py           # run_worker: arq's Worker with the dispatcher cron, one function per job type, startup
      types/              # one thin module per job type
    screener/service.py   # domain logic, called by jobs and API routes alike
    alerts/service.py
    notifications/
      channels.py         # build_channels(settings)
```

- There is one arq function per job type, generated from the registry, because arq sets the timeout and retry limit per function and the chain snapshot needs far longer than arq's default of 300 seconds.
- `worker` builds its services at [startup](system-settings.md#startup) and passes them to the handlers.
- A job type's module only connects the schedule to a service. The work itself lives in the feature's service, so it can be tested without a queue.

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Job
One run of a job type for one schedule slot. Has no owner, so nothing private goes in `details` or `error`. Unique on (`type`, `key`, `scheduled_for`), with nulls treated as equal (`NULLS NOT DISTINCT`).
- `id`
- `type` (a job type from the registry)
- `key` (nullable; the subject within the type, such as `screener:42`)
- `scheduled_for` (the slot this job fills)
- `status` (queued, running, succeeded, failed, missed)
- `attempts`
- `enqueued_at`
- `started_at` (nullable)
- `finished_at` (nullable)
- `error` (nullable)
- `details` (JSONB, nullable; for capture jobs, the manifest: `{targets: [...], captured: [...], incomplete: [...], failed: {symbol: error}}`, so a failed capture can be told apart from a ticker that wasn't covered. `incomplete` lists tickers saved without an [underlying price](market-data.md#missing-underlying-price); they don't make the job `failed`)

## Related

- [Market data](market-data.md), [analytics](analytics.md), [screener](screener.md), [news and digests](news-and-digests.md) and [notifications](notifications.md), which own the job types
- [System settings](system-settings.md) for how `worker` starts
