# 0015: Rules are evaluated against nested subjects

- Status: accepted
- Date: 2026-12-24

## Context

A rule says what it reads (`ticker.price`, `leg.iv` on `back`, `position.pnl_ratio`), but not what it is about. The screener, soft enforcement, management triggers and alerts each have to hand the evaluator something to read from, and the field groups already assumed one (OQ-001). Two related questions hung off it.

- "Trade" was used loosely. The draft subjects used it for a ticker plus legs, while about 15 places in the docs used it for what is really a position: closed trades, trades in progress, journaling trades against a playbook (OQ-002).
- A position couldn't say which of its legs is `front`. `ExecutionLeg` stored expiry, strike and side, but no leg name, so "front DTE ≤ 7" could only be resolved by guessing from dates. Guessing breaks as soon as one leg is closed, because the remaining leg could be either.

## Decision

- There are three subjects, each a frozen dataclass that wraps the smaller one:
  - `TickerSubject`: one underlying.
  - `TradeSubject`: a structure's legs on one ticker, either proposed by selectors or taken from a fill, with each leg's contract, quantity and price.
  - `PositionSubject`: the trade made of the legs open now, plus every execution.
- Each subject also has a `.ticker` property, and the trade and position subjects a `.trade` property, so field code reads `subject.ticker.symbol` or `subject.trade.legs["back"]` without checking which subject it was given.
- A subject holds only identity and facts Chrysos already has. Market values that change, such as prices, IV and greeks, are read from `MarketData` when a rule needs them, so structure maths stays plain, synchronous code.
- On a position, `trade.*` fields are valued at the open legs' current marks, so `trade.max_loss` is the risk from here. `position.*` fields cover the whole history: `position.net_cost` is the cash put in less the credits taken since, and `position.pnl_ratio` divides P&L by the cost basis (the legs opened by `open` and `adjust` executions), so a roll doesn't move a profit target and a credit trade's profit is a share of the credit.
- "Trade" means only a structure's legs on one ticker, proposed or filled. What a user holds and journals over time is a position. "Trade log" and "trade plan" stay as the names of features.
- `ExecutionLeg` records the `leg_key` of the structure's leg it fills, pre-filled by fast entry. It is null for a leg outside the structure, such as a hedge, which counts only in P&L.

[Rule engine](../concepts/rule-engine.md#subjects) describes the subjects and how each feature builds them.

## Consequences

- A ticker rule can only read `ticker.*`. A trade rule can also read `expiry.*`, `leg.*` and `trade.*`, and a position rule everything.
- A position's legs can stop matching its structure. How that is handled is in [ADR 0017](0017-broken-structures-never-reform.md).

## Considered options

- One subject class with optional legs and executions: fewer types, but every reader needs `None` checks, and nothing stops a ticker rule from reaching for legs.
- Subjects that carry their market values, fetched before evaluation: easier to test, but every value is fetched up front, so a failing cheap rule no longer saves a chain fetch.
- Work out leg names from dates (earliest expiry is `front`): no new column, but ambiguous once a leg is closed or two contracts share an expiry.
- For `trade.max_loss` after a roll, the open legs at their fill prices ($450 in the worked example, which isn't a loss that can happen), or the whole position's net cash (kept as `position.net_cost` instead).
- Keep "trade" loose and give the subject another name: fewer docs to reword, but the subject would be named differently from the `trade.*` fields it reads.
