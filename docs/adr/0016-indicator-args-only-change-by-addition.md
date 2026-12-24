# 0016: Indicator args only change by addition, and indicators have no scope

- Status: accepted
- Date: 2026-12-24

## Context

Rules don't pin indicator versions ([ADR 0003](0003-rules-dont-pin-indicator-versions.md)), so a new version that renames, adds or removes an arg in its `args_schema` would leave saved rules that no longer match (OQ-008). Block rules are checked at startup, including those of old block versions that open positions still use and can't be edited. Screener custom rules and alert rules are only checked when they are saved, so a broken one would only show at evaluation.

Indicators also declared a `scope` (stock, option or spread). Once rules are evaluated against subjects ([ADR 0015](0015-rules-are-evaluated-against-nested-subjects.md)), every indicator receives the ticker, and expiries and legs reach it as args. Nothing read `scope`, and what it said could be worked out from `args_schema` and `requires` (OQ-003).

## Decision

- A saved rule must never break because an indicator changed.
- An indicator keeps its id and bumps its `version` when its formula changes or it gains an arg with a default.
- Renaming, removing or retyping an arg, or adding one without a default, ships as a new indicator id, such as `forward_factor_2`. The old id stays registered while any saved rule uses it.
- A lock-file test of every indicator's args catches a breaking change, as the block lock file does for blocks.
- Indicators declare no `scope`. Whether one needs a chain follows from `requires`, and whether it needs expiries or legs, which decides where the ticker page can show it and whether alerts can use it, follows from its args.

## Consequences

- Old indicator ids can pile up. One can be removed once no saved rule, block version or entry snapshot uses it.
- How args, their types and indicator outputs are declared is still open, in [OQ-013](../open-questions.md#oq-013).

## Considered options

- Only additive changes, without new ids: leaves no way to fix a badly named arg.
- Migrate saved rules in the deploy that changes an indicator: old block versions are immutable, so they can't be migrated.
- Check every saved rule at startup, and evaluate a rule that no longer fits as unknown while telling its owner: rules would fail silently until someone read the notice.
- Keep `scope` to filter the ticker page: it would repeat what the args already say, and could disagree with them.
