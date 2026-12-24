# Analytics

Numbers and research that brokerage platforms don't provide.

## Indicator registry

Every indicator or calculator is a plugin registered in code. Once registered, it appears on the ticker page, in entry snapshots and in [rules](rule-engine.md#indicators) (and so in screeners, soft enforcement and alerts), with no other changes. An indicator is any formula Chrysos owns; a value the provider supplies as is, or plain arithmetic with one possible definition, is a [field](rule-engine.md#fields) instead. Each plugin declares:

| Field        | Meaning                                                                                                   |
| ------------ | --------------------------------------------------------------------------------------------------------- |
| `id`, `name` | Identifier and display name                                                                               |
| `version`    | Bumped whenever the formula changes                                                                       |
| `requires`   | Data needed, from the shared set: `quote`, `price_history`, `earnings`, `fundamentals`, `chain`           |
| `args_schema` | Each argument's name and type, such as the two expiries forward factor compares. A rule passes values for them as the indicator operand's `args` |
| `output_type` | `scalar`, `per_strike_series` or `term_curve`                                                             |
| `scalars`    | For non-scalar outputs, the named scalar values rules can use, such as GEX's `call_wall`                  |

The output type selects the visualisation on the ticker page. Scalar outputs, and the named scalars of other outputs, can be used in rules. "Params" is never used for indicator arguments; it only means [playbook parameters](rule-engine.md#thresholds-and-params). Entry snapshots store the indicator version, so historical values are only compared within the same formula version. Indicators read their inputs only through [`MarketData`](market-data.md#the-marketdata-service), never the wall clock, so the same code runs live and in a backtest. IV and greeks Chrysos computes itself, from the bid, ask, underlying price, rate and dividend yield stored on each [chain snapshot](market-data.md#chainsnapshot) row, are indicators too. New stock or option indicators can be added without changes elsewhere.

Indicators declare no scope ([ADR 0016](../adr/0016-indicator-args-only-change-by-addition.md)). Every indicator receives the ticker it is computed for. Whether it needs a chain follows from `requires`, and whether it needs expiries or legs follows from its args, which also decides where the ticker page can show it and whether alerts can use it.

An indicator's args only ever change by addition: a new arg with a default keeps the id and bumps `version`, and renaming, removing or retyping an arg ships as a new id, such as `forward_factor_2`, so a saved rule never breaks. The old id stays registered while anything still uses it, and a lock-file test of every indicator's args catches a breaking change.

> Open: see [OQ-013](../open-questions.md#oq-013) (how args and outputs are declared)

## Starter indicators

Forward factor, IV term structure, expected move, and gamma exposure (per-strike GEX, call and put walls, gamma flip). GEX runs end of day because open interest only updates daily.

## Fundamentals indicators and health score

- P/E and other fundamentals metrics are registry indicators like the rest (`requires` fundamentals), so rules can use them. Rules read P/E only through this indicator; the provider's `pe_ratio` stored on [FundamentalsSnapshot](market-data.md#fundamentalssnapshot) is an input, not a field rules can read, since it goes stale as soon as the price moves.
- The health score is an in-house grade of a stock's overall health and profitability, built from fundamentals such as P/E, margins and revenue. It is a registry indicator too, so a playbook can filter on it.

Both wait on confirming a fundamentals source (see the moomoo "To verify" list in [architecture.md](../architecture.md#moomoo-opend)).

## Research files

A user's file on one stock: a summary of how its business works, plus every [note](journal-and-trade-log.md#notes) that mentions the ticker. Observations and outside factors that could help or hurt the stock are ordinary notes, tagged with hashtags such as `#risk` or `#tailwind`.

## Earnings analysis

Gathers what the market expects from a company's upcoming earnings, so trades around the report can be weighed against what is already priced in.

## Ticker page

Everything about one ticker in one view. The price chart overlays news, the user's own entries and exits, and GEX levels. Below it sit the analytics panels, the user's notes on the ticker (notes that mention it and notes linked to positions on it), recent news, and open positions with their rule status.

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Indicator
*(code)*
- `id`
- `name`
- `version`
- `requires` (quote, price_history, earnings, fundamentals, chain)
- `args_schema`
- `output_type` (scalar, per_strike_series, term_curve)
- `scalars` (named scalar outputs, for non-scalar output types)

Computed values are not stored in a table. They are cached in Redis, shared across users, keyed by indicator id, version, symbol, args and `as_of` (see [caching](market-data.md#caching)). Values that must be kept are copied where they are used, such as an [entry snapshot](journal-and-trade-log.md#entrysnapshot); series over time, such as IV rank's lookback, are recomputed from [history](market-data.md#history).

P/E and the health score are indicators whose `requires` is fundamentals, so they have no tables of their own. The health score's value holds `score` (0 to 100), `grade` (A to F, derived from `score`) and `components` (sub-score per factor, such as valuation, margins, revenue).

### TickerResearch
A user's research file on one ticker. Private to that user; unique on (`user_id`, `symbol`). The file's entries are the user's notes that mention the ticker (see [NoteTicker](journal-and-trade-log.md#noteticker)); they aren't stored here.
- `id`
- `user_id` → User
- `symbol` → Ticker
- `business_summary` (how the company makes money, its segments and competitors)
- `last_reviewed_at`

## Related

- [Market data](market-data.md), the inputs to every indicator
- [Rule engine](rule-engine.md) for using indicators as rule conditions
- [EarningsEvent](market-data.md#earningsevent), [EarningsExpectation](market-data.md#earningsexpectation) and [FundamentalsSnapshot](market-data.md#fundamentalssnapshot), the stored inputs to earnings analysis and fundamentals indicators
