# 0013: One dispatcher, with jobs recorded in Postgres and arq as a replaceable queue

- Status: accepted
- Date: 2026-12-01

## Context

Chrysos runs three kinds of background work: fixed daily jobs such as the chain snapshot, interval jobs such as screeners and trigger checks, and jobs on each user's own schedule such as review reminders. A missed chain snapshot can never be captured again, so a run that didn't happen has to be noticed and, where possible, caught up.

The queue is arq, with Redis as its broker. Redis runs without persistence, so a restart loses whatever was queued. arq may run a job more than once, and the project is in maintenance-only mode ([arq issue 510](https://github.com/python-arq/arq/issues/510)).

## Decision

- Every kind of work is a job type declared in code with its schedule. arq has exactly one cron job, the dispatcher, which runs every minute, works out which slots are due and creates one `Job` row for each.
- The `Job` row in Postgres is the record of what should run, what ran and what was missed. arq carries only a job id.
- `Job` is unique on (`type`, `key`, `scheduled_for`), so one slot never becomes two jobs.
- Each minute the dispatcher also recovers jobs the queue lost. Every handler must be safe to run twice.
- arq is pinned to 0.28 and imported only in `jobs/worker.py` and `jobs/queue.py`.

## Consequences

- Catch-up, retries and missed runs work the same way for every job type.
- A Redis restart delays jobs by a few minutes instead of losing them.
- Schedules can't be read from arq's own configuration; they are in the job type registry.
- Replacing arq means rewriting two modules, with no change to schedules, job history or handlers.

## Considered options

- arq cron jobs for system work plus a dispatcher for user schedules: two code paths, and the system jobs, which include the ones that can't be recaptured, would be the ones without catch-up.
- Redis with persistence, trusting arq's queue as the record: makes Redis something that has to be backed up, and history would still be lost when arq's results expire.
- No queue, with the worker running due jobs from Postgres directly: fewer parts, but timeouts, concurrency and cancellation would have to be written by hand.
