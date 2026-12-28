# 0017: Broken structures never reform

- Status: accepted
- Date: 2026-12-24

## Context

A position's legs can stop matching its structure. A calendar's front expires while the back is held, one of a double calendar's two fronts is rolled, a hedge put is added, or a scale-in buys two backs against one front. Rules still read the structure's slots ("front DTE ≤ 7") and its maths (`trade.max_loss`), which assume the declared shape.

The obvious fix is to turn the position into the nearest structure that fits, such as a calendar with its front gone into a long call.

## Decision

- The trade log always saves a fill as entered. It may warn, but never rejects a fill for breaking the structure.
- A position never changes structure or playbook by itself. It is clean when each leg name points at exactly one open contract, in the structure's declared ratio, and broken otherwise.
- Reading a slot that doesn't hold exactly one contract is unknown, with a reason such as "front is closed" or "front holds two contracts".
- A `@computes` method runs on a broken structure only if it is marked `any_shape=True`, which suits maths that only sums legs, such as `trade.net_debit` and the greeks. Any other method is unknown on a broken structure.
- `trade.max_loss` falls back to leg by leg. If every open leg is long, max loss is what those legs are worth. If any short leg is open, it is unknown, because a short leg on its own can lose without limit.
- A fill that leaves a structure broken records a `broken_structure` violation, unless it is a close or expiry that leaves only long legs. Without it, a scale-in that adds a short leg would make the sizing rules unknown, and an unknown result isn't a violation, so the riskiest fills would skip the sizing check.
- The UI marks a broken position and suggests closing the rest, or closing it and opening a new position under another playbook. Moving to another structure is always the user's own step.

## Consequences

- A broken position's slot-based management rules go quiet. Rules on `position.*` fields, such as a profit target on `position.pnl_ratio`, still work.
- The weekly review can still see that an FF calendar was kept as a long back after its front expired.

## Considered options

- Reform to the nearest structure: the playbook's edge doesn't list the new structure, its rules name slots the new one lacks, and its actions mean nothing on it. Switching playbooks would detach the position's violations and trigger history from the rules that produced them. Often there is no nearest structure either: an iron condor missing one short leg, or a partial roll with too many legs rather than too few. And it hides what happened.
- Reject fills that break the structure: the trade log would stop recording what really happened.
- No violation for breaking a structure: leaves the sizing loophole above.
