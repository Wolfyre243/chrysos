# Screener

Finds trade candidates that match a playbook.

- Each screener runs one playbook's entry rules, plus its own custom rules, across the universe: the S&P 500 plus liquid optionable names. The first ones cover calendar and vertical playbooks.
- It runs every 15 minutes while its market is open, as a background job.
- It screens in two stages to stay within rate limits (see below).
- Users watch the latest hits in the app, and a run that finds new hits raises a [notification](notifications.md).
- A hit becomes a trade plan in one click, pre-filled with the playbook, legs and the indicator values at screening time.

## When screeners run

Every enabled screener runs at the same 15-minute interval, set in code. Which hours it covers depends on its playbook's structure:

| Screener | Structure | Window | Constant |
| --- | --- | --- | --- |
| Stock screener | Stock legs only | All [stock hours](scheduling-and-time.md#market-hours), overnight included | `STOCK_SCREENER_WINDOW` |
| Option screener | Any option leg | 09:45 to 15:30 ET (12:30 on half days) | `OPTION_SCREENER_WINDOW` |

- Both windows and the interval are constants in `market_hours.py`, so changing one is a one-line edit. A schedule per screener may come later (see the [roadmap](../roadmap.md#future-plans)).
- The option window ends before the [chain snapshot](market-data.md#capture-jobs) at 15:45, so screeners don't compete with it for quota.
- A stock screener's rules that need a chain are only evaluated inside the option window. Outside it they are unknown, so no ticker passes them.
- Two runs of one screener never overlap (see [overlap and catch-up](scheduling-and-time.md#overlap-and-catch-up)).

## Pipeline

Rate limits are handled by doing less work:

1. Stage 1 (cheap, whole universe): evaluate the rules that need no option chain and read no legs, such as price, average volume, options volume and earnings date. Expected to cut roughly 600 tickers to 50 to 100.
2. Stage 2 (expensive, survivors only): run the edge's leg selectors to decide which expirations to fetch (near the target DTEs for forward factor, either side of the earnings date for IV crush), fetch only those, each as a whole expiry with every strike, then evaluate the remaining rules. Fetches are limited by expiry, never by strike, so the cache never holds a partial chain.
3. Save the hits as the screener's [latest results](#results), and raise one notification if any of them are [new](#new-hits).

Stage 2 fetches go through the shared [cache](market-data.md#caching), so when several screeners need the same expiry it is fetched once, whatever each screener's visibility. With moomoo, most runs only fetch prices, because its provider [keeps the day's contract codes](market-data.md#caching). Screeners are background work, so they leave part of each [rate limit](rate-limiting.md#waiting-and-priority) free for pages. Whether every screener fits into 15 minutes within moomoo's limits is still to be tested.

> Open: see [OQ-006](../open-questions.md#oq-006)

## Results

A screener's latest hits are kept only in Redis ([ADR 0012](../adr/0012-screener-results-live-only-in-redis.md)), under `screener:{id}:latest`:

```json
{
  "job_id": 48213,
  "playbook_version_id": 42,
  "finished_at": "2026-12-07T15:02:11Z",
  "hits": [
    {
      "symbol": "AMZN",
      "legs": [ … ],
      "metrics": { "forward_factor": 0.34 },
      "rank": 1,
      "quoted_at": "2026-12-07T15:00:40Z"
    }
  ]
}
```

- Each successful run replaces the key, which is kept for 4 days so Friday's results last through a long weekend. A failed run leaves the previous results in place.
- If Redis loses the key, there are no results until the next run.
- The key is deleted when the screener is edited or disabled, or its playbook is archived, so hits of the old rules don't linger.
- The frontend polls the API every 5 minutes, and the API reads this key after checking that the user may see the screener. A manual refresh does the same read; it never starts a run.

### Stale quotes

A hit's `quoted_at` is the oldest quote time, as given by the provider, among the prices it was computed from. Whenever hits are read, the API marks each one whose `quoted_at` is missing or more than `STALE_QUOTE_AFTER` old (30 minutes, a constant in `market_hours.py`), and the app shows a warning. One check covers both cases: a price that isn't updating, such as a stock nobody is trading overnight, and results left over from the last session.

Stale hits are still listed and can still raise a notification. The notification keeps each hit's `quoted_at` and shows the same warning.

## New hits

A hit is new if its symbol isn't in an earlier notification from the same screener on the same market date. A run raises one notification listing its new hits, or none if there aren't any. The notification is public for a public screener and private to the owner for a private one.

## Public and private screeners

A screener's visibility follows its playbook:

- A [public playbook](playbooks.md#public-playbooks) can have at most one public screener, created and managed by the playbook's owner. Its hits hold only market data (ticker, proposed legs, indicator values), never who traded them, so they are shared: every user sees them in the app and they are broadcast to the deployment's [channels](notifications.md#channels).
- Any user can also create private screeners on their own playbooks or on a public one, for example with their own [custom rules](#custom-rules). Their hits stay private.
- An archived playbook's screeners stop running.

## Custom rules

A screener reads its rules from its playbook: each run evaluates the entry rules of the blocks the playbook's current version uses, and records that version. A screener has no version of its own, so it picks up edits and [block updates](playbooks.md#block-updates) on its next run. On top of them, a screener can have its own custom rules:

- They are combined with the playbook's entry rules using `and`, so they can only narrow the results, never loosen them. A user who wants looser settings builds their own playbook from the same preset.
- They can do anything an entry rule can, including reading the slots of the playbook's structure, and are staged automatically like every other rule.
- They use literals only. The screener owns its numbers instead of borrowing the playbook's params, so it doesn't change when the playbook's owner edits them.
- They only affect that screener's results. Soft enforcement and management triggers never read them, so entering a trade the custom rules would have screened out isn't a violation.
- Custom rules aren't [add-ons](playbooks.md#add-ons): an add-on is a playbook block, and a screener can't attach one.
- They are stored only on the screener and never copied into a run's job, because jobs have no owner and a private screener's rules are private.

For example, Bob creates a private screener on Alice's public "FF calendar" playbook with two custom rules, price under $300 and forward factor above 0.3. His screener finds the same kind of trades as hers, but only the cheaper, stronger ones. A worked run is in the [rule engine](rule-engine.md#example-a-screener-run).

## Stage assignment

Rules are assigned to a stage automatically from what their fields and indicators [require](rule-engine.md#requires): a rule runs in stage 2 if it needs `chain` or reads a leg, since legs are only picked in stage 2, and in stage 1 otherwise. The IV crush edge's "earnings within N days" rule is therefore a stage 1 rule without being written as one. Custom rules are staged the same way.

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Screener
- `id`
- `user_id` → User
- `playbook_id` → Playbook
- `name`
- `visibility` (public, private; public only on a public playbook owned by the same user, at most one per playbook)
- `custom_rules` (JSONB, a rule set combined with the playbook's entry rules)
- `is_enabled`

Runs and hits have no tables. A run is a [Job](scheduling-and-time.md#job) with `type` screener and `key` `screener:{id}`, whose `details` hold `{playbook_version_id, universe_count, stage1_count, stage2_count, hit_count}`.

## Related

- [Playbooks](playbooks.md) for entry rules and leg selectors
- [Rule engine](rule-engine.md) for the rule format and a worked screener run
- [Notifications](notifications.md) for the notifications screeners raise
- [Scheduling and time](scheduling-and-time.md) for market hours and how runs are scheduled
