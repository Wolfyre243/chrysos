# Rule engine

Chrysos has one rule format and one evaluator. Rules are written, stored and exported as JSON only ([ADR 0004](../adr/0004-rules-are-json-only.md)): Pydantic models parse the JSON into a tree of conditions, which is checked when it is saved and evaluated when a feature runs.

| Feature | Evaluates | Rules stored on | Reads results as |
| --- | --- | --- | --- |
| [Screener](screener.md) | Its playbook's entry rules, plus its own custom rules | The blocks of the playbook's current version; screener | Requirements |
| [Soft enforcement](journal-and-trade-log.md#soft-enforcement) | The playbook's entry and sizing rules | The blocks of the playbook version the position is entered under | Requirements |
| Management triggers | The playbook's management rules | The blocks of the playbook version the position was entered under | Triggers |
| [Alerts](notifications.md#alerts) | The alert's own rules | Alert | Triggers |

News, digest and reminder notifications evaluate no rules.

The sections below build up from what a rule can read (fields and indicators), to operands and conditions, to rules and rule sets. They then cover how features read results, unknown values, evaluation (what a rule is checked against, how its values are read and what comes back) and validation, and end with a screener run that puts it together.

## Fields and indicators

Rules read two kinds of value, both declared in code. Neither is defined inside a rule; rules combine them.

### Fields

A field is a value Chrysos stores or the provider supplies as is, or plain arithmetic with only one possible definition, such as days to expiry or P&L. Fields take no arguments and have no version. They are declared in groups, like the columns of a table:

```python
class TickerFields(FieldGroup, prefix="ticker", subject=SubjectKind.TICKER):
  price = Field(
    Type.NUMBER,
    Unit.USD,
    requires={Requires.QUOTE},
    description="Latest price",
  )
  next_earnings_date = Field(
    Type.DATE,
    nullable=True,
    requires={Requires.EARNINGS},
    description="Date of the next scheduled earnings report",
  )

  @reads(price)
  async def read_price(ticker: TickerSubject, data: MarketData) -> float:
    return (await data.quote(ticker.symbol)).price
```

A field's id is its group's `prefix` plus its name, such as `ticker.price`, so it is never typed twice and never depends on a class name. Group classes end in `Fields` so they don't clash with table classes such as `Ticker` and `Position`. How a field gets its value, through a `@reads` function next to it or a structure's `@computes` method, is under [reading fields](#reading-fields).

| Group | Subject | Read on | Example fields |
| --- | --- | --- | --- |
| `ticker` | ticker | | `price`, `day_change_ratio`, `avg_volume_20d`, `option_volume_20d`, `next_earnings_date` |
| `expiry` | trade | one expiry slot | `date`, `dte` |
| `leg` | trade | one leg | `strike`, `option_type`, `side`, `mark`, `iv`, `delta`, `open_interest` |
| `trade` | trade | | `net_debit`, `max_loss`, `quantity`, `min_leg_open_interest`, `max_leg_spread_ratio` |
| `position` | position | | `pnl`, `pnl_ratio`, `net_cost`, `days_held` |

A leg has no expiry or DTE of its own: those are read on the expiry slot the leg sits on, so a rule about expiries works on every structure with those slots (see [slots](#slots)). `trade.*` fields a structure calculates, such as `max_loss` and `width`, are only available on structures that expose them (see [playbooks](playbooks.md#maths-exposed-fields-and-actions)).

A trade is a structure's legs on one ticker, proposed or filled; a position is what a user holds over time. On a position, `trade.*` fields describe the legs open now, valued at their current marks, and `position.*` fields cover its whole history (see [trades on a position](#trades-on-a-position)).

> Open: see [OQ-004](../open-questions.md#oq-004) (the account value behind sizing fields)

Each field declares:

- `type`: `number`, `integer`, `bool`, `date` or `enum` (a value from a declared list).
- `unit`, with one convention everywhere: ratios and percentages are fractions (`0.25` is 25%, and the UI shows 25%); durations, DTE included, are whole calendar days; money is USD; dates are ISO trading dates in `America/New_York`.
- `nullable`: whether the value can legitimately be missing, such as an earnings date that hasn't been announced (see [unknown and null](#unknown-and-null)).
- `requires`: the kinds of provider call the value needs (see [below](#requires)).
- `instruments`: for leg fields, the instruments the field exists for. Option-only fields such as `strike`, `iv` and `delta` declare `instruments={Instrument.OPTION}`, so reading `leg.iv` on a stock leg fails validation.
- `description`, which must hold for every structure that supplies the field.

Whether a field is read on a slot follows from its group: `expiry` fields need an expiry slot and `leg` fields need a leg, named in the operand (see [operands](#operands)).

Field names are snake_case. A lookback window is a suffix (`_20d`), dates end in `_date`, and ratios end in `_ratio` and are fractions, never `_pct`, so nobody wonders whether 25 means 25% or 2500%.

Rules that apply across structures, such as an add-on's, can't name slots. Per-leg checks read summary fields on the trade that cover every leg instead, such as `trade.min_leg_open_interest` ([ADR 0006](../adr/0006-per-leg-checks-use-trade-summary-fields.md)).

### Indicators

An indicator is a formula Chrysos owns that could reasonably be defined differently, or might change: forward factor, expected move, GEX, IV rank, P/E, the health score. Indicators come from the [analytics registry](analytics.md#indicator-registry). Each is versioned and declares the name and type of each argument in its `args_schema`. A rule passes values for them in the indicator operand's `args`, and each value is itself an operand.

What makes a value a field or an indicator is whose formula it is, not how cheap it is. P/E needs only fundamentals but is an indicator, because trailing or forward and which EPS are formula choices. A leg's `iv` needs a chain but is a field, because the provider supplies it as is.

An indicator whose output isn't a single value (`per_strike_series` or `term_curve`) declares named scalar outputs, such as GEX's `call_wall`, `put_wall` and `flip`, and a rule picks one with `output`.

Rules don't pin indicator versions. Evaluation always uses the current version, and stored results record the version they were computed with ([ADR 0003](../adr/0003-rules-dont-pin-indicator-versions.md)).

### Requires

`requires` lists the kinds of provider call a field or indicator needs, from a fixed set. Each maps to one market data [capability](market-data.md#providers):

| `requires` | Data | Capability (`Sources` field) | Screener stage |
| --- | --- | --- | --- |
| `quote` | Latest price and volume | `quotes` | 1 |
| `price_history` | Daily bars | `bars` | 1 |
| `earnings` | Earnings dates | `earnings` | 1 |
| `fundamentals` | Reported financials | `fundamentals` | 1 |
| `chain` | An option chain, one call per expiry | `chains` | 2 |
| (nothing) | Data Chrysos already holds: legs, positions, executions | none | 1, except slots |

The screener derives each rule's stage from these: a rule runs in stage 2 if anything in it requires `chain` or reads a slot, because slots are only picked in stage 2. Every other rule runs in stage 1. The stage is never stored on a rule. Outside the screener, `requires` tells a job what to fetch.

## Operands

An operand is a value a comparison reads. It is either a bare JSON literal or an object, and every object follows one convention:

- `kind` says what sort of value it is: `param`, `field`, `expiry`, `leg` or `indicator`.
- `id` always names the thing being read: a param name, a field id, a slot name or an indicator id.
- `args` passes operands into something from a registry (an indicator, or a [selector](playbooks.md#selectors)), checked against its `args_schema`. Each arg is itself an operand.
- A field read on one slot names the slot with a property named after the slot's kind: `"expiry": "front"` or `"leg": "back_call"`.

| Kind | JSON | Value comes from |
| --- | --- | --- |
| Literal | `0.2`, `true`, `"2026-12-18"` | The rule itself |
| `param` | `{ "kind": "param", "id": "ff_min" }` | The playbook version's params, or the block's default |
| `field` | `{ "kind": "field", "id": "ticker.price" }` | The field catalog, read from the data layer |
| `field` on an expiry slot | `{ "kind": "field", "id": "expiry.dte", "expiry": "front" }` | The same, for one expiry slot |
| `field` on a leg | `{ "kind": "field", "id": "leg.iv", "leg": "back_call" }` | The same, for one leg |
| `expiry` | `{ "kind": "expiry", "id": "front" }` | The subject's expiry slot, passed whole to an indicator or selector |
| `leg` | `{ "kind": "leg", "id": "front_call" }` | The subject's leg, passed whole to an indicator |
| `indicator` | `{ "kind": "indicator", "id": "forward_factor", "args": { … } }` | The analytics registry, computed from its resolved args |
| `indicator` with `output` | `{ "kind": "indicator", "id": "gex", "output": "call_wall" }` | One named scalar of a non-scalar indicator |

### Slots

Slots come from a playbook's [structure](playbooks.md#slots): expiry slots such as `front` and `back`, and legs such as `front_call`. A slot is always its own property, never part of a string, so a misspelt slot fails validation.

A rule names the least specific slot that holds what it needs ([ADR 0008](../adr/0008-expiry-slots-and-the-expiry-operand.md)):

- Facts about an expiry (its date, its DTE, forward factor between two expiries, earnings between them) name an expiry slot. A calendar and a double calendar share the `front` and `back` expiry slots, so one rule works on both.
- Facts about one leg (the short leg's delta, one leg's IV) name a leg.
- Facts about the whole trade (net debit, max loss) are `trade.*` fields and name no slot.

Who can use slots and params:

- Edge rules can use slots and the edge's own params.
- Add-on rules can use the add-on's own params, but slots only if the add-on declares its structures.
- A screener's [custom rules](screener.md#custom-rules) can use its playbook's slots, but no params: they use literals.
- Alerts use neither.

## Conditions

A condition is a tree. Each node is an object whose `op` names it. Operator names and argument order follow Drizzle ORM, in snake_case:

| Ops | JSON |
| --- | --- |
| `eq`, `ne`, `gt`, `gte`, `lt`, `lte` | `{ "op": "gt", "left": …, "right": … }` |
| `between`, `not_between` (inclusive) | `{ "op": "between", "operand": …, "min": …, "max": … }` |
| `in_array`, `not_in_array` | `{ "op": "in_array", "operand": …, "values": [ … ] }` |
| `is_null`, `is_not_null` | `{ "op": "is_null", "operand": … }` |
| `and`, `or` | `{ "op": "and", "conditions": [ … ] }` |
| `not` | `{ "op": "not", "condition": … }` |

Ops that compare two values name them `left` and `right`. Ops that test one value, against a range, a list or null, name it `operand`.

Either side of a comparison can be any operand, so a rule can compare front IV with back IV, or the price with the GEX call wall. Rules don't do arithmetic: any calculation is an indicator or a field instead ([ADR 0007](../adr/0007-rules-dont-do-arithmetic.md)).

For example, "no earnings between the legs", treating an unannounced earnings date as no earnings:

```json
{
  "op": "or",
  "conditions": [
    {
      "op": "is_null",
      "operand": { "kind": "field", "id": "ticker.next_earnings_date" }
    },
    {
      "op": "not_between",
      "operand": { "kind": "field", "id": "ticker.next_earnings_date" },
      "min": { "kind": "field", "id": "expiry.date", "expiry": "front" },
      "max": { "kind": "field", "id": "expiry.date", "expiry": "back" }
    }
  ]
}
```

## Rules and rule sets

A rule is a named condition with four properties:

```json
{
  "key": "ff_above_min",
  "label": "Forward factor above minimum",
  "enabled": true,
  "condition": {
    "op": "gt",
    "left": {
      "kind": "indicator",
      "id": "forward_factor",
      "args": {
        "front": { "kind": "expiry", "id": "front" },
        "back": { "kind": "expiry", "id": "back" }
      }
    },
    "right": { "kind": "param", "id": "ff_min" }
  }
}
```

- `key`: snake_case (`^[a-z][a-z0-9_]*$`), unique within its owner, and never renamed or reused once shipped; a rename counts as a removal plus an addition. A key states the fact that holds when the condition is true (`ff_above_min`, `profit_target_reached`), so it reads naturally however a feature uses the rule.
- `label`: shown in the UI.
- `enabled`: a disabled rule stays in place, in version history and diffs, but evaluation skips it ([ADR 0002](../adr/0002-rules-without-severity.md)). Users switch off their own alert rules and screener custom rules. A playbook's rules come from its blocks and can't be switched off per playbook, but a block can ship a rule disabled to park it without giving up its key.
- `condition`.

A management rule may also carry an `action` (see [management actions](#management-actions)). Nothing else is stored on a rule. The rule set it sits in says what it is for, its screener stage is derived, and there is no severity.

A rule set is the rules one owner keeps for one purpose: a block's entry, sizing and management rules, a screener's custom rules, an alert's rules. Rules only exist inside a rule set; there is no registry of standalone rules. A playbook has no rules of its own: its entry, sizing and management rules are those of the [blocks](playbooks.md#building-blocks) its version uses, and users can't edit, disable or add to them per playbook ([ADR 0009](../adr/0009-playbook-versions-point-at-immutable-block-versions.md)).

A block rule is identified by the [block version](playbooks.md#block-versions) it belongs to and its key. A rule violation or a management trigger's state stores both (`block_version_id` and `rule_key`), so it finds the exact rule that was broken or fired, even after newer block versions ship. Two blocks in one playbook can use the same key without clashing.

### Thresholds and params

A block rule names its thresholds as params (`{ "kind": "param", "id": "ff_min" }`) instead of writing the number in. The block declares the param once in its `params_schema`, with its type, unit, default and allowed range, and each playbook version holds the values its user set (`"ff_min": 0.25`). Every playbook on the same edge sets its own value, a change shows in the version diff as `ff_min: 0.2 → 0.25`, one value can feed several rules and selectors, and backtests can sweep it without touching any rule. See [params](playbooks.md#params).

### Management actions

A management rule can say what to do when it fires with an optional `action`, using the same `id` and `args` shape as a selector: `{ "id": "close" }`, or `{ "id": "roll", "args": { "expiry": "front" } }` to roll every leg on that expiry slot. Chrysos never places orders: the action is shown on the notification and pre-fills the trade log. `close` works on every structure; other actions only on structures that implement them. Without an `action`, the rule is a plain reminder. See [management actions](playbooks.md#management-actions).

## How features read results

A rule only states a fact: it comes out true, false or unknown. The feature decides what that means, in one of two ways:

- Requirements: the rule set is read together, and every enabled rule must be true, like one `and` over all of them. The screener keeps a ticker only if all pass. Soft enforcement records a violation for each rule that is false.
- Triggers: each rule is read on its own, and a true result makes Chrysos act. Management triggers and alerts raise one notification per rule that fires, with its own message, and none waits on the others. There is no overall verdict, because which rule fired matters: taking profit and exiting on DTE lead to different messages.

A trigger fires when it becomes true, can't fire again until it has been armed again (normally by a false result) and its cooldown has passed, and ignores unknown results ([ADR 0005](../adr/0005-triggers-fire-on-becoming-true.md)). The cooldown belongs to whatever raises the notification, never to the rule (see [alerts](notifications.md#triggers)).

## Unknown and null

A comparison whose value can't be found, such as after a failed chain fetch, is unknown, not false. All three market data [failures](market-data.md#failures) (unwired capability, provider failed, not recorded) give unknown, and so do the evaluator's own cases, such as a closed leg (see [why an operand is unknown](#why-an-operand-is-unknown)). The outcome itself doesn't say which; the [evaluated operands](#what-evaluate-returns) do. Results follow SQL's NULL rules:

| `and` | true | false | unknown |
| --- | --- | --- | --- |
| **true** | true | false | unknown |
| **false** | false | false | false |
| **unknown** | unknown | false | unknown |

| `or` | true | false | unknown |
| --- | --- | --- | --- |
| **true** | true | true | true |
| **false** | true | false | unknown |
| **unknown** | true | unknown | unknown |

`not` swaps true and false; unknown stays unknown.

Null is different: the value genuinely doesn't exist, such as an earnings date that hasn't been announced. Comparing null with anything gives unknown, as in SQL, but `is_null` and `is_not_null` test for it explicitly. A failed read stays unknown, even inside `is_null`.

What each feature does with unknown:

- Screener: the ticker doesn't pass.
- Soft enforcement: it isn't a violation. It is recorded as unevaluated, so it counts neither for nor against adherence.

  > Open: see [OQ-005](../open-questions.md#oq-005)

- Triggers: unknown never fires and doesn't count as false.

### Option prices outside option hours

Outside [option hours](scheduling-and-time.md#market-hours), the latest option prices are left over from the last session. Two features must not act on them, so they evaluate with `live_option_prices` off in the context, and every operand that needs an option price is unknown (`OptionPricesNotLive`):

- the [trigger check](notifications.md#the-trigger-check), outside option hours;
- a [stock screener](screener.md#when-screeners-run), outside the option screener window.

An operand needs an option price if it requires `chain`, or if it is a price-based field of an option leg, or of a trade or position that has one (`leg.mark`, `position.pnl`). `expiry.dte` and `position.days_held` don't, so an option position's "7 DTE" rule still works at any hour.

## Evaluation

A rule is evaluated against a subject, the thing it is about. `evaluate(condition, ctx)` walks the condition, reads each operand it needs from the subject and from [`MarketData`](market-data.md#the-marketdata-service), and returns the outcome together with the values it read.

### Subjects

There are three subjects, each a frozen dataclass that wraps the smaller one ([ADR 0015](../adr/0015-rules-are-evaluated-against-nested-subjects.md)):

```python
@dataclass(frozen=True)
class TickerSubject:
  symbol: str

  @property
  def ticker(self) -> "TickerSubject":
    return self  # a ticker is its own ticker


@dataclass(frozen=True)
class TradeSubject:
  ticker: TickerSubject
  structure: Structure
  legs: dict[str, TradeLeg]  # leg name -> its one open contract
  open_legs: tuple[TradeLeg, ...]  # every open leg, named or not
  quantity: int

  @property
  def trade(self) -> "TradeSubject":
    return self  # a trade is its own trade

  @property
  def is_clean(self) -> bool:
    """Each leg name holds one contract, in the structure's ratio."""

  def leg(self, name: str) -> TradeLeg:
    """The leg's one open contract, or raise SlotUnavailable."""


@dataclass(frozen=True)
class PositionSubject:
  trade: TradeSubject  # the legs open now
  executions: tuple[Execution, ...]

  @property
  def ticker(self) -> TickerSubject:
    return self.trade.ticker


Subject = TickerSubject | TradeSubject | PositionSubject
```

A `TradeLeg` is one contract with its `leg_key` (null for a leg outside the structure), its quantity and a price. `.ticker` works on every subject and `.trade` on trades and positions, so field code reads `subject.ticker.symbol` or `subject.trade.legs["back"]` without checking which subject it has. Each field group declares the `SubjectKind` it needs; a ticker rule can only read `ticker.*` fields, a trade rule also `expiry.*`, `leg.*` and `trade.*`, and a position rule all of them.

A subject holds only identity and facts Chrysos already has. Values that change, such as prices, IV and greeks, are read from `MarketData` when an operand needs them, never stored on the subject.

Each feature builds its subjects like this:

| Feature | Subject | Legs from | Leg prices |
| --- | --- | --- | --- |
| Screener stage 1 | `TickerSubject` per ticker in the universe | none | none |
| Screener stage 2 | `TradeSubject` per surviving ticker | the edge's selectors | mid |
| Soft enforcement | `TradeSubject` at each open or adjustment | the fill; at an adjustment, every leg open after it | fill prices |
| Management triggers | `PositionSubject` per open position | its open legs | fill prices; [marks](#trades-on-a-position) for `trade.*` |
| Alerts on a ticker or watchlist | `TickerSubject` per ticker in scope | none | none |
| Alerts on positions | `PositionSubject` per open position | its open legs | as for management triggers |

A position knows which contract fills which leg because each [ExecutionLeg](journal-and-trade-log.md#executionleg) records its `leg_key`, pre-filled by fast entry. Soft enforcement checks an adjustment against the trade as it stands after the fill, so scaling in five times can't stay under a size limit by checking only the added legs.

### The context

```python
@dataclass(frozen=True)
class EvalContext:
  subject: Subject  # what the rule is about
  params: dict[str, Value]  # resolved params (set values over defaults); {} otherwise
  data: MarketData  # cached quotes, chains, earnings, history
  live_option_prices: bool = True  # off: operands needing one are unknown
```

`params` holds the playbook version's values over each block's defaults, for block rules; custom rules and alerts get `{}`.

### What `evaluate` returns

```python
@dataclass(frozen=True)
class EvaluatedOperand:
  operand: Operand  # as written in the rule
  value: Value | None  # None: null, or unknown if error is set
  error: AppError | None  # why there is no value
  indicator_version: int | None  # indicators only
  oldest_quote_at: datetime | None  # oldest quote behind the value


@dataclass(frozen=True)
class Evaluation:
  outcome: Outcome  # TRUE, FALSE or UNKNOWN
  operands: tuple[EvaluatedOperand, ...]  # only those actually read, in order
```

`operands` lists every operand that was resolved, an indicator's args included, and leaves out those skipped when `and` or `or` stopped early. Features use them instead of reading the values again, which could give different answers from the ones that decided the outcome:

- Screener: a hit's `metrics` come from its indicator operands, and its `quoted_at` is the oldest `oldest_quote_at` across its rules. On AMZN, `ff_above_min` is TRUE with forward factor 0.34 (version 1, oldest quote 15:00:40Z) against `ff_min` 0.2.
- Soft enforcement: an entry at forward factor 0.15 is FALSE, and its [RuleViolation](journal-and-trade-log.md#ruleviolation) stores the operands. The condition isn't copied, since `block_version_id` and `rule_key` find it in an immutable block version.
- Management triggers and alerts: the notification's `payload` stores the operands, such as `expiry.dte` on `front` = 7 and `exit_front_dte` = 7. An alert's rules can be edited, so its notifications also copy the condition.
- A failed chain fetch gives UNKNOWN, with forward factor's `value` null and its `error` a `ProviderFailed` whose message reads "yfinance didn't respond", which the UI can show.

Operands are stored as a JSON list, never keyed by id, because one rule can read the same id twice, such as `expiry.date` on `front` and on `back`. A stored error is its `to_dict()`:

```json
[
  {
    "operand": { "kind": "field", "id": "expiry.date", "expiry": "front" },
    "value": "2026-12-18"
  },
  {
    "operand": { "kind": "field", "id": "expiry.date", "expiry": "back" },
    "value": null,
    "error": {
      "code": "slot_unavailable",
      "message": "back is closed",
      "details": { "slot": "back" }
    }
  }
]
```

### Order of reads

Evaluation reads values when it needs them, not before. A job first fetches in bulk what it knows it will need, so each value comes from one batched vendor call, then evaluates:

```python
# trigger_check, for one batch of subjects
await data.quotes(symbols)  # one batched call; evaluate reads these from the cache
for trigger, subject in pairs:
  ctx = EvalContext(subject, params_for(trigger), data, live_option_prices)
  evaluation = await evaluate(trigger.rule.condition, ctx)
```

- The bulk fetch only saves calls. It never changes a result, since `evaluate` would fetch anything missing itself.
- `and` and `or` evaluate their conditions one at a time, left to right, and stop as soon as the result is decided: `and` at the first FALSE, `or` at the first TRUE. A failing cheap check therefore means a chain is never fetched. An UNKNOWN doesn't stop either of them, because a later FALSE (for `and`) or TRUE (for `or`) can still decide the result.
- Failures don't repeat: `MarketData` caches a failed read for a short time (see [failures](market-data.md#failures)), so when a batch of 600 quotes fails, each rule finds the cached failure and is unknown without another vendor call.
- A long run reads fresher prices as it goes. Each value's `oldest_quote_at` says how old its inputs were.

### Resolving operands

Each operand kind is resolved in `app/modules/rules/evaluate.py`:

| Kind | Resolved to |
| --- | --- |
| Literal | Itself |
| `param` | `ctx.params[id]` |
| `field` | Its `@reads` function or the structure's `@computes` method (see [reading fields](#reading-fields)) |
| `expiry` | The date in that expiry slot of `ctx.subject.trade` |
| `leg` | That leg of `ctx.subject.trade` |
| `indicator` | Its args are resolved first, then the indicator computes from them (see [indicators](#evaluating-indicators)) |

#### Reading fields

Every field has one way to get its value. Most have a reader next to their declaration, which receives one thing taken from the subject and `MarketData`:

```python
# app/modules/rules/fields/leg.py
class LegFields(FieldGroup, prefix="leg", subject=SubjectKind.TRADE):
  iv = Field(
    Type.NUMBER,
    Unit.RATIO,
    requires={Requires.CHAIN},
    instruments={Instrument.OPTION},
    description="Provider's implied volatility",
  )

  @staticmethod
  def target(subject: Subject, op: FieldOperand) -> TradeLeg:
    return subject.trade.leg(op.leg)  # SlotUnavailable if not one contract

  @reads(iv)
  async def read_iv(leg: TradeLeg, data: MarketData) -> float | None:
    row = await data.option(leg.contract)  # from the cached chain
    return row.quote.iv  # None: the provider gave no IV
```

```python
# app/modules/rules/evaluate.py
async def resolve_field(op: FieldOperand, ctx: EvalContext) -> Value | None:
  field = CATALOG[op.id]
  if not ctx.live_option_prices and field.needs_option_price:
    raise OptionPricesNotLive(op.id)
  target = field.group.target(ctx.subject, op)
  return await field.reader(target, ctx.data)
```

- A group's `target()` picks what its readers receive: `subject.ticker` for `ticker.*`, the expiry slot's date for `expiry.*`, one `TradeLeg` for `leg.*`, `subject.trade` for `trade.*` and the position for `position.*`. A reader never sees the rule, the context or the rest of the subject, so it can be tested with one leg and a fake `MarketData`.
- `CATALOG` collects every field group once, at import. Startup fails if a field has neither a `@reads` function nor a structure that `@computes` it.
- Returning `None` means null. Raising a [market data failure](market-data.md#failures) or an evaluation error means unknown.
- `trade.*` fields a structure calculates, such as `max_loss` and `width`, are read through its [`@computes`](playbooks.md#maths-exposed-fields-and-actions) methods, which receive `subject.trade` and stay synchronous. The evaluator reads any prices they need first and passes a `Trade` with them filled in.

#### Evaluating indicators

An indicator's args are operands, resolved like any other before it computes. An `expiry` arg reaches the indicator as the slot's date and a `leg` arg as the `TradeLeg`, and the indicator always receives the subject's ticker.

- An arg that is unknown makes the indicator unknown (`ArgUnknown`, which keeps the arg's own error as its cause), and the indicator isn't computed.
- An arg that is null makes the result null, unless the indicator declares that arg nullable.
- A formula with no valid answer, such as negative forward variance, returns `None`, which is null.
- Too little [history](market-data.md#history), such as IV rank in its first weeks, is unknown (`InsufficientHistory`).
- An unexpected exception is logged as an error and makes that operand unknown (`IndicatorCrashed`). One bug can't stop a 600-ticker run, but the log has to be watched.

How args and outputs are declared is still open:

> Open: see [OQ-013](../open-questions.md#oq-013)

### Trades on a position

On a position, `trade.*` fields are valued at the open legs' current marks, so `trade.max_loss` is the risk from here. `position.*` fields cover the position's whole history:

- `position.net_cost`: the cash put in, less the credits taken since.
- `position.pnl`: realized plus unrealized P&L across every execution.
- `position.pnl_ratio`: `position.pnl` divided by the position's cost basis, the absolute net amount of every leg opened by `open` and `adjust` executions. Roll legs don't count, so a roll doesn't move a profit target, and rolling for a credit shows as profit. A credit trade's ratio is its profit as a share of the credit received. A cost basis of zero makes the ratio null.

For example, one AAPL 210 call calendar, multiplier 100, playbook "FF calendar" with `exit_front_dte` 7:

| Date | Event | Cash |
| --- | --- | --- |
| Nov 20 | Open: sell Dec 18 at 4.00, buy Jan 15 at 7.00 | −$300 (cost basis $300) |
| Dec 11 | `expiry.dte` on `front` is 7, so `front_expiry_near` fires with the action roll `front` | |
| Dec 11 | Roll: buy back Dec 18 at 1.50, sell Jan 8 at 2.50, all four legs with `leg_key` `front` | +$100 |

After the roll, with the front marked at 2.30 and the back at 5.80:

- `expiry.dte` on `front` is 28, so the trigger is armed again by its false result. It fires next on Jan 1.
- `trade.max_loss` = (5.80 − 2.30) × 100 = $350, what the calendar is worth now.
- `position.net_cost` = $300 − $100 = $200.
- `position.pnl` = +$150: realized +$250 on the Dec 18 leg, unrealized −$100 on the open legs (−$120 on the back, +$20 on the new front).
- `position.pnl_ratio` = 150 / 300 = 50%.

Marks are option prices, so a position's `trade.*` fields are unknown outside option hours. Its `expiry.dte` and `position.days_held` are not.

### Broken structures

A position's legs can stop matching its structure: a leg closed while others stay open, two contracts under one leg after a partial roll, a leg outside the structure such as a hedge, or legs out of their declared ratio. The position keeps its structure and playbook, and Chrysos never turns it into another structure ([ADR 0017](../adr/0017-broken-structures-never-reform.md)):

- Reading a leg or expiry slot that doesn't hold exactly one contract is unknown (`SlotUnavailable`, "front is closed" or "front holds two contracts").
- A `@computes` method runs on a broken structure only if it is marked `any_shape=True`. That suits maths that only sums legs, such as `trade.net_debit` and the greeks. Any other method is unknown (`BrokenStructure`).
- `trade.max_loss` falls back to leg by leg. If every open leg is long, max loss is what those legs are worth; if any short leg is open, it is unknown, because a short leg on its own can lose without limit.

```python
@computes("trade.net_debit", any_shape=True)  # sums legs, runs on any shape
def net_debit(self, trade: Trade) -> Decimal: ...

@computes("trade.width")  # clean shape only, otherwise unknown
def width(self, trade: Trade) -> Decimal: ...

# Structure base class: the evaluator reads trade.max_loss through this
def max_loss_any_shape(self, trade: Trade) -> Decimal | None:
  if trade.is_clean:
    return self.max_loss(trade)
  if all(leg.side is Side.BUY for leg in trade.open_legs):
    return trade.net_debit  # long legs lose at most what they are worth
  raise BrokenStructure("a short leg is open on a broken structure")
```

Soft enforcement records a `broken_structure` violation at a fill that leaves the structure broken, unless it is a close or expiry that leaves only long legs. Otherwise an adjustment that adds a short leg at a new strike would make the sizing rules unknown, and the riskiest fills would skip the sizing check. The UI marks a broken position and suggests closing the rest, or closing it and opening a new position under another playbook.

### Why an operand is unknown

Every unknown operand carries an error, from one base class shared across Chrysos. `app/common/errors.py` holds only the base, its registry and the `ErrorBody` shape; each area defines its own subclasses:

```python
class AppError(Exception):
  code: ClassVar[str]  # stable snake_case, such as "provider_failed"
  http_status: ClassVar[int] = 500

  def __init__(self, message: str, **details: JsonValue):
    super().__init__(message)
    self.message = message
    self.details = details

  def to_dict(self) -> ErrorBody:
    return {"code": self.code, "message": self.message, "details": self.details}

  @classmethod
  def from_dict(cls, body: ErrorBody) -> "AppError":
    return ERRORS[body["code"]](body["message"], **body["details"])  # registry by code
```

| Error | Area | Unknown because |
| --- | --- | --- |
| `CapabilityUnwired` | market data | No provider supplies the data |
| `ProviderFailed` | market data | A vendor call failed or timed out |
| `NotRecorded` | market data | A past date isn't in history |
| `NotListed` | market data | The contract isn't in the chain |
| `ArgUnknown` | evaluation | One of an indicator's args is unknown; keeps that arg's error |
| `SlotUnavailable` | evaluation | A leg or expiry slot doesn't hold exactly one contract |
| `BrokenStructure` | evaluation | Structure maths needs the declared shape |
| `InsufficientHistory` | evaluation | Too little history recorded yet |
| `OptionPricesNotLive` | evaluation | An option price is needed outside option hours |
| `IndicatorCrashed` | evaluation | Unexpected exception, logged with its traceback |

- The evaluator catches `MarketDataError` and `EvaluationError`, the two bases in the table, and turns them into an unknown operand. Any other exception raised while computing an indicator becomes `IndicatorCrashed`.
- Null is never an error: a value that doesn't exist is `None`.
- The same shape is used wherever an error leaves Chrysos's code: API responses return `{code, message, details}` with the subclass's `http_status`, and stored copies use `to_dict()`.

### Three-valued helpers

The three-valued helpers are `and_`, `or_` and `not_` in `app/modules/rules/outcome.py`. SQLModel exports SQLAlchemy's `and_`, `or_` and `not_` for building queries, and the standard library's `operator` module has its own, so these are always called through their module (`outcome.and_(...)`) and never imported by name.

## Validation

Screener custom rules and alert rules are checked when they are saved. Block rules are checked at startup and in tests, once for every structure the block applies to (see [block files](playbooks.md#checks)). Each error names its path in the rule, such as `entry_rules[0].condition.left.args.front`:

1. Every node has a known `op` or `kind` and the properties that go with it.
2. Every field exists in the catalog and is available on the rule set's subject. A `trade.*` field a structure calculates must be exposed by the structure.
3. Every indicator exists in the registry, its args match its `args_schema`, and it gives a scalar: a scalar indicator has no `output`, and any other names one of its declared scalars.
4. Every param is declared in the `params_schema` of the rule's own block. Custom rules and alerts can't use params.
5. Every slot exists on the structure: an `expiry` operand or an `expiry.*` field names one of its expiry slots, and a `leg` operand or a `leg.*` field names one of its legs. A leg field with `instruments` fits the leg's instrument. Add-on rules can't use slots unless the add-on declares its structures, and alerts can't use them at all. An alert can read `position.*` fields only if its scope is `positions`.
6. Each operator fits the types and units of its operands: no `gt` on a bool, no comparing a ratio with days, and `in_array` values match the type of its `operand`.
7. Only management rules carry an `action`. The structure supports it, and its args name real slots.

Validation also warns, without rejecting the rule, when anything in it requires a capability that is [unwired](market-data.md#wiring-sources), such as `earnings` while no provider supplies earnings: "this rule can never be evaluated: earnings is unwired". The rule still saves, and a block rule never stops startup, but it evaluates to unknown until a provider is wired.

Saved rules can't be broken by a change to an indicator's args, because args only change by addition ([ADR 0016](../adr/0016-indicator-args-only-change-by-addition.md)).

## Example: a screener run

Alice owns the public "FF calendar" playbook. Its current version, 42, uses the `forward_factor` edge and the `liquidity_baseline` add-on, which bring these entry rules:

| Block | Rule key | Condition | Stage |
| --- | --- | --- | --- |
| `liquidity_baseline` | `price_above_min` | `ticker.price` ≥ `min_price` (20) | 1 |
| `liquidity_baseline` | `volume_above_min` | `ticker.avg_volume_20d` ≥ `min_avg_volume` (1,000,000) | 1 |
| `forward_factor` | `no_earnings_between_expiries` | Next earnings date not between the two expiries | 2 (reads expiry slots) |
| `forward_factor` | `ff_above_min` | Forward factor > `ff_min` (0.2) | 2 (needs a chain) |

Bob has a private screener on her playbook with two custom rules: `price_below_300` (stage 1) and `ff_above_0_3`, forward factor above 0.3 (stage 2). A run of Bob's screener works like this:

1. The run's [job](scheduling-and-time.md#job) records `playbook_version_id = 42`.
2. Stage 1 evaluates the stage 1 rules for the whole universe: Alice's price and volume rules and Bob's price rule. 600 tickers become 80.
3. Stage 2 runs only on those 80. The edge's selectors pick legs for each one (for AMZN, say, front 2026-12-18 and back 2027-01-15, both 210 calls). The engine fetches just those chains and evaluates the stage 2 rules. AMZN's forward factor is 0.34, which passes both `> 0.2` and `> 0.3`; AAPL's 0.27 passes Alice's rule but not Bob's.
4. Each ticker that passes every rule becomes a hit in the screener's [latest results](screener.md#results), with its proposed legs, its indicator metrics and a rank. If AMZN hasn't been announced by this screener today, the run raises a notification for it.

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Rule
*(value object, stored as JSON)* One named condition inside a rule set. Block rule sets (`entry_rules`, `sizing_rules`, `management_rules`) live in block files and in [BlockVersion](playbooks.md#blockversion)`.content`; Screener holds `custom_rules`, and Alert holds `rules`.
- `key` (snake_case, unique within its owner, never renamed or reused)
- `label`
- `enabled`
- `condition` (a condition node; see [conditions](#conditions) and [operands](#operands))
- `action` (optional, management rules only: `{ id, args }`; see [management actions](#management-actions))

### Field
*(code)* A value rules can read, declared in a field group.
- `id` (`<prefix>.<name>`, such as `ticker.price`)
- `subject` (the `SubjectKind` its group needs: ticker, trade or position)
- `instruments` (leg fields only: stock, option)
- `type` (number, integer, bool, date, enum)
- `unit`
- `nullable`
- `requires` (quote, price_history, earnings, fundamentals, chain)
- `description`
- its reader (a `@reads` function, or a structure's `@computes` method for `trade.*` fields a structure calculates)

### EvaluatedOperand
*(value object, stored as JSON)* One operand read during an evaluation, as `evaluate` returns it (see [what evaluate returns](#what-evaluate-returns)). Stored as a list in [RuleViolation](journal-and-trade-log.md#ruleviolation)`.operands` and in a trigger notification's [payload](notifications.md#notification).
- `operand` (as written in the rule)
- `value` (null when null or unknown)
- `error` (optional; an `AppError` as `{code, message, details}`, set when unknown)
- `indicator_version` (optional; indicators only)
- `oldest_quote_at` (optional; the oldest quote behind the value)

## Related

- [Playbooks](playbooks.md), the main owner of rule sets
- [Analytics](analytics.md) for the indicators rules can call
- [Screener](screener.md) for stages and custom rules
- [Notifications](notifications.md) for alerts, triggers and cooldowns
- [Journal and trade log](journal-and-trade-log.md#soft-enforcement) for how violations are recorded
- ADRs [0002](../adr/0002-rules-without-severity.md) to [0009](../adr/0009-playbook-versions-point-at-immutable-block-versions.md) and [0015](../adr/0015-rules-are-evaluated-against-nested-subjects.md) to [0017](../adr/0017-broken-structures-never-reform.md) for the decisions behind this page
