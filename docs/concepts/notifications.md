# Notifications

A notification is one thing a user is told about. Alerts are one source of them: an alert is a user's standing watch on the market or their positions, and it raises a notification when one of its triggers fires. Other features raise notifications too:

| Raised by | Notification kind | Visibility |
| --- | --- | --- |
| A user's own [alert](#alerts) | `alert` | Private |
| A playbook's [management rule](playbooks.md#management-actions) on an open position | `management_trigger` | Private |
| A [screener](screener.md#new-hits) run with new hits | `screener_hit` | The screener's |
| High-importance [news](news-and-digests.md) (8-K filings, halts, earnings, keyword matches) | `news` | Public for tickers in public watchlists and macro sources, otherwise private |
| A finished session [digest](news-and-digests.md#session-digests) | `digest` | Private |
| The weekly review, or a position due to be closed | `review_reminder` | Private |

## Visibility and the inbox

Every notification is either public or private, following the [data ownership](users-and-access.md) rules. Public ones are only about shared data; anything about what a user owns is private. The table above says which kinds are which.

The in-app inbox reads notifications straight from their table: a user sees every public notification and their own private ones, and each is tagged with its visibility. Only private notifications have a read state, so a public one needs no row per user.

## Titles

Every notification has a title the frontend can show as is. It is generated when the notification is raised and stored, so later edits to whatever raised it don't rewrite the past. How an alert's notifications are titled is under [alert titles](#alert-titles).

## Channels

A channel is an outside service that public notifications are also broadcast to, such as a shared Discord server. Channels come second to the inbox and are optional: whoever hosts Chrysos decides which to use, and it works fully with none.

- A channel is an adapter behind the `Channel` interface. `build_channels(settings)` in `channels.py` returns the ones whose [system settings](system-settings.md) are filled in. A channel with blank settings is off, which is logged at startup.
- Discord is the first, by webhook. Telegram and others can be added later (see the [roadmap](../roadmap.md#future-plans)).
- Only public notifications are broadcast. Nothing private is ever sent to a channel.
- Broadcasting is fire-and-forget. Once the notification is committed, it is sent to every channel at the same time with a 5-second timeout. A failure is logged and never retried, and it never fails the job that raised the notification. A crash between the commit and the send loses that post, but the notification is still in the inbox.

## Alerts

An alert is a user's standing watch: a scope, a cooldown, and a [rule set](rule-engine.md#rules-and-rule-sets) whose rules are each read as a [trigger](rule-engine.md#how-features-read-results). One alert can hold several triggers that share its scope and cooldown, each firing on its own:

```json
{
  "id": 12,
  "user_id": 2,
  "title": "AAPL levels",
  "scope_type": "ticker",
  "scope_ref": "AAPL",
  "cooldown_seconds": 86400,
  "is_enabled": true,
  "rules": [
    {
      "key": "below_200",
      "label": "falls below $200",
      "enabled": true,
      "condition": {
        "op": "lt",
        "left": { "kind": "field", "id": "ticker.price" },
        "right": 200
      }
    },
    {
      "key": "above_250",
      "label": "rises above $250",
      "enabled": true,
      "condition": {
        "op": "gt",
        "left": { "kind": "field", "id": "ticker.price" },
        "right": 250
      }
    }
  ]
}
```

- The scope decides the subjects each rule is checked against: one ticker, every ticker in a watchlist, or the user's open positions.
- An alert has no playbook, so its rules use literals only: no params and no slots. They can read ticker fields and any indicator whose args need no slot, such as GEX's `call_wall`. Position fields can be read only when the scope is `positions`.
- An indicator that takes slots, such as forward factor, can't be used in an alert, because without a structure nothing says which expiries to compare. A private [screener](screener.md) with a custom rule does that job.
- Switching the alert off (`is_enabled`) stops all its rules; disabling one rule stops only that trigger.

### Alert titles

An alert, its rules and its notifications all have titles, generated from the rules unless the user writes their own:

- A rule's `label` is pre-filled from its condition, and the user can change it.
- An alert's `title` is stored only if the user sets one. Otherwise it is generated each time it is read, so it follows edits to the rules.
- A notification raised by an alert is titled with the subject followed by the label of the rule that fired.

| Condition on | Label | Title on AAPL |
| --- | --- | --- |
| `gt`, `gte` on `ticker.price` | rises above $360 | AAPL rises above $360 |
| `lt`, `lte` on `ticker.price` | falls below $200 | AAPL falls below $200 |
| `gt`, `gte` on `ticker.day_change_ratio` | rises above 5% | AAPL rises above 5% |
| `between` on `ticker.price` | moves between $200 and $250 | AAPL moves between $200 and $250 |
| `gt`, `gte` on any other field or indicator | *name* rises above *value* | AAPL average volume (20d) rises above 1,000,000 |
| Anything else (`and`, `or`, `not`, two operands that aren't literals) | meets its conditions | AAPL meets its conditions |

- Values are formatted by the field's `unit`: money as `$360`, ratios as `5%`. Only price and day change leave out their name.
- For a watchlist the generated title starts with "Any in" and the watchlist's name ("Any in Tech rises above $360"), and for positions with "Any position". An alert with several rules uses its first one and adds how many more there are ("AAPL falls below $200, and 1 more").

## Triggers

Management triggers (a playbook's management rules, checked against each open position) and alerts both raise notifications from triggers, following [ADR 0005](../adr/0005-triggers-fire-on-becoming-true.md):

- A trigger fires when it is armed, its result is true for one subject (one ticker or one position), and the cooldown since its last firing has passed. Firing disarms it.
- A false result arms it again. Unknown results change nothing, so a data outage between two true results doesn't raise a second notification.
- A new trigger starts armed, so a condition that is already true when an alert is created fires on the first check.
- A trigger armed again during its cooldown fires on the first true check after the cooldown ends.
- The cooldown belongs to whatever raises the notification, never to the rule: an alert's `cooldown_seconds`, or for management triggers the system-wide `management_trigger_cooldown` [setting](../references/data-model.md#appsetting), one day by default.
- Notifications report changes. Whether a rule is still true is shown as current rule status, on the position page and in session digests.

Three changes to an alert also arm its triggers:

| Change | Cooldown | What happens to the [TriggerState](#triggerstate) rows |
| --- | --- | --- |
| A rule's condition is edited | Cleared | The rule's rows are armed and `last_fired_at` is emptied |
| A subject leaves the scope and comes back | Kept | The subject's rows are armed when it leaves, and kept |
| The alert, or one of its rules, is switched off and back on | Kept | The rows of the rules switched on are armed |

Each happens in the same transaction as the change itself: saving the alert, removing a watchlist item, or moving a scope to a new symbol. Leaving it to the next check would miss a ticker that is removed and added back between two checks, such as over a weekend.

A management rule can carry a [management action](playbooks.md#management-actions), such as rolling the front expiry. Its notification then shows the action, and opening it pre-fills the trade log; Chrysos never places the order. Alert rules have no actions.

Other firing modes, such as on every evaluation while true, at most once a day, or once only, are future options.

## The trigger check

One job type, `trigger_check`, evaluates alerts and management rules together: every 5 minutes during regular hours and every 15 minutes for the rest of [stock hours](scheduling-and-time.md#market-hours), overnight included. Each run:

1. Loads the enabled alerts and the open positions, and expands them into (trigger, subject) pairs: an alert's enabled rules against each ticker or position in its scope, and each position's management rules, from the playbook version it was entered under.
2. Collects the symbols, fields and indicators those rules need, and fetches their quotes in one batched `quotes(symbols)` call through [`MarketData`](market-data.md#the-marketdata-service). Chains are fetched only for rules that need one.
3. Evaluates each pair to true, false or unknown, against a [subject](rule-engine.md#subjects): a `TickerSubject` for an alert on a ticker or watchlist, and a `PositionSubject` for an alert on positions and for management rules. Evaluation reads the quotes from step 2 back from the cache, and anything else when it needs it (see [order of reads](rule-engine.md#order-of-reads)).
4. Updates the pair's [TriggerState](#triggerstate), created on first use. A firing trigger and its notification are saved in one transaction, so a job that runs twice can't notify twice.
5. Finishes its [job](scheduling-and-time.md#job) with `details` of `{subjects, fired, unknown}`.

Outside [option hours](scheduling-and-time.md#market-hours), option prices are left over from the last session. A rule that needs them is unknown in those checks, so a stale price can't fire a profit target overnight. Rules on stock prices, dates and the like are checked as usual (see [option prices outside option hours](rule-engine.md#option-prices-outside-option-hours)).

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Notification
One thing the user is told about.
- `id`
- `visibility` (public, private)
- `user_id` → User (required when private; null when public)
- `kind` (alert, management_trigger, screener_hit, news, digest, review_reminder)
- `title`
- `trigger_state_id` → TriggerState (nullable; set for alert and management_trigger, and through it the alert or position and the rule that fired)
- `screener_id` → Screener (nullable; set for screener_hit)
- `article_id` → NewsArticle (nullable; set for news)
- `digest_id` → Digest (nullable; set for digest)
- `payload` (JSONB; for a trigger, the [evaluated operands](rule-engine.md#evaluatedoperand) that made it fire, as a list in the order they were read, and for an alert's trigger also a copy of the rule's condition, since alert rules can be edited. For a screener, its new hits. A management trigger's action and condition aren't copied: they are read from the immutable block version through `trigger_state_id`)
- `triggered_at`
- `read_at` (nullable; always null when public)

There is no table of deliveries: the inbox is this table, and channels are fire-and-forget.

### Alert
A user's standing watch. Private to its owner.
- `id`
- `user_id` → User
- `title` (nullable; generated when empty)
- `scope_type` (ticker, watchlist, positions)
- `scope_ref` (symbol or watchlist id; null for positions)
- `cooldown_seconds`
- `is_enabled`
- `rules` (JSONB, a rule set; each rule is read as a trigger)

### TriggerState
One trigger watching one subject: a rule of an alert, or a management rule of an open position, checked against one ticker or one position. Rows are kept when their subject leaves the alert's scope, since notifications point at them.
- `id`
- `alert_id` → Alert (nullable; set for an alert's triggers)
- `position_id` → Position (nullable; set when the subject is a position)
- `symbol` → Ticker (nullable; set when the subject is a ticker)
- `block_version_id` → BlockVersion (nullable; set for a position's management triggers: the block version the management rule comes from, one of those the position's playbook version uses)
- `rule_key` (the rule's key in the alert, or in the block version)
- `armed` (true when created, false once it fires, true again after a false result or a [change to the alert](#triggers))
- `last_fired_at` (nullable; the cooldown counts from it)

A row is one of two shapes, enforced by a check constraint: an alert trigger has `alert_id` and exactly one of `position_id` and `symbol`, with no `block_version_id`; a management trigger has `position_id` and `block_version_id`, with no `alert_id` or `symbol`. Unique on (`alert_id`, `position_id`, `symbol`, `block_version_id`, `rule_key`), with nulls treated as equal (`NULLS NOT DISTINCT`).

Owners can't instead hold a single `trigger_id` pointing at their state: each alert has one trigger state per rule per ticker in scope, and each position one per management rule, so the foreign key has to sit on TriggerState. A separate `RuleSet` table that every owner points at was considered and not adopted: playbook rules live in [block versions](playbooks.md#block-versions), and an alert's rules belong to the alert alone ([ADR 0009](../adr/0009-playbook-versions-point-at-immutable-block-versions.md)).

## Related

- [Rule engine](rule-engine.md) for the rule format and how triggers are read
- [Scheduling and time](scheduling-and-time.md) for market hours and how the trigger check is scheduled
- [News and digests](news-and-digests.md) for news notifications and session digests
- [Users and access](users-and-access.md) for what is private and what is shared
- [Screener](screener.md) and [playbooks](playbooks.md) (management rules), the main sources of notifications besides alerts
