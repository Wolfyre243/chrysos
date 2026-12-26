# Playbooks

A playbook is one strategy written as rules. Each part is read by a different layer:

- Entry rules: conditions a trade must meet, such as FF > 0.2 or no earnings between expirations. The screener screens with them, and each new trade is checked against them.
- Sizing rules: limits such as the maximum share of the account per trade. Every entry is checked against them, and sizing over time is charted to show trading habits.
- Management rules: when to take profit, roll or close, such as +25% or 7 DTE before the front expiry. Management triggers check open positions against them and raise notifications, which can carry a [management action](#management-actions).
- Leg selection: the trade's structure and how its expiries and strikes are picked, used to pre-fill entry and to tell the screener which part of the chain to fetch.

All of these rules use the shared format described in [rule-engine.md](rule-engine.md). A pre-trade checklist is planned for after Phase 1 (see the [roadmap](../roadmap.md)).

## Building blocks

A playbook is not one fixed template. It is put together from blocks defined in code, because what a trade is and why it is taken are separate choices:

- Structure: what is traded. Calendar, vertical, diagonal, iron condor, straddle, covered call, plain stock. A structure knows its slots and legs, its P&L and max-loss maths, and what a roll means.
- Edge: why the trade is taken, meaning the mispricing or event being bet on. Forward factor (term-structure mispricing) and earnings IV crush are the first two. An edge brings the entry, sizing and management rules, the selectors that pick each slot, and the params its rules and selectors read. It lists the structures it works with.
- Add-on: a small rule pack that applies across edges, such as a liquidity baseline (open interest, bid-ask width) or a 2% risk sizing rule.

Blocks are defined and versioned in code. Users choose and combine them; they don't define new ones in the UI.

A playbook is one structure, exactly one edge, any number of add-ons, and the param values set on it. Nothing else: there are no per-playbook rule edits, disabled block rules or extra rules ([ADR 0009](../adr/0009-playbook-versions-point-at-immutable-block-versions.md)). A user who wants different rules picks other add-ons or builds another playbook. Only the edge picks the legs; add-ons only add rules, so blocks never compete over leg selection.

The same structure can carry different edges, and the same edge can sit on different structures:

| Playbook           | Structure       | Edge                |
| ------------------ | --------------- | ------------------- |
| FF calendar        | calendar        | `forward_factor`    |
| IV crush calendar  | calendar        | `earnings_iv_crush` |
| IV crush condor    | iron condor     | `earnings_iv_crush` |
| FF double calendar | double calendar | `forward_factor`    |

[Presets](#presets) are ready-made combinations that users start from.

## Structures

A structure is a Python class, because it owns maths. It declares its slots and legs, and implements the calculations for the whole trade.

### Slots

A slot is a named choice the edge's selectors fill when a trade is proposed. Legs point at slots instead of holding dates and strikes, so several legs can share one choice:

- Expiry slots (`expiries`): the expirations legs sit on. A calendar has `front` and `back`; a vertical has one, `expiry`.
- Strike slots (`strikes`): the strike prices legs share. A calendar's two legs share `strike`; a vertical has `short_strike` and `long_strike`.
- Option-type slots (`option_types`): call or put, when the edge chooses it. A calendar can be traded with calls or puts, so it has an `option_type` slot. A double calendar fixes each leg's type instead and has none.

Rules name the least specific slot that holds what they need ([ADR 0008](../adr/0008-expiry-slots-and-the-expiry-operand.md)). Forward factor depends only on the two expiries, so its rule names the `front` and `back` expiry slots rather than legs. A calendar and a double calendar both have those expiry slots, so one rule works on both, although their legs differ (`front` and `back` against `front_call`, `back_call`, `front_put` and `back_put`). Facts about one leg, such as the short leg's delta, name a leg; facts about the whole trade, such as max loss, are `trade.*` fields.

### Legs

A leg is one instrument in the structure, bought or sold in a fixed ratio to the others. Legs share an abstract base, and `instrument` tells the two kinds apart when legs are parsed:

```python
class Leg(BaseModel, ABC):
  side: Side  # buy or sell
  ratio: int = 1  # units per unit of the structure


class StockLeg(Leg):
  instrument: Literal[Instrument.STOCK] = Instrument.STOCK


class OptionLeg(Leg):
  instrument: Literal[Instrument.OPTION] = Instrument.OPTION
  expiry: str  # expiry slot
  strike: str  # strike slot
  option_type: OptionType | str  # fixed call or put, or an option-type slot


AnyLeg = Annotated[StockLeg | OptionLeg, Field(discriminator="instrument")]
```

A stock leg has no expiry or strike. A structure can be all stock (`stock`) or mixed (`covered_call`). Leg fields that only make sense for options, such as `leg.strike` and `leg.iv`, declare `instruments={Instrument.OPTION}`, so a rule reading `leg.iv` on a stock leg fails validation. `Instrument` is the same enum on legs and on fields.

### Examples

```python
class Calendar(Structure):
  key = "calendar"
  version = 1
  expiries = ["front", "back"]
  strikes = ["strike"]
  option_types = ["option_type"]  # the edge picks call or put
  legs = {
    "front": OptionLeg(
      side=Side.SELL, expiry="front", strike="strike",
      option_type="option_type",
    ),
    "back": OptionLeg(
      side=Side.BUY, expiry="back", strike="strike",
      option_type="option_type",
    ),
  }

  @computes("trade.max_loss")
  def max_loss(self, trade: Trade) -> Decimal:
    return trade.net_debit  # a long calendar loses at most its cost


class DoubleCalendar(Structure):
  key = "double_calendar"
  version = 1
  expiries = ["front", "back"]  # the same expiry slots as Calendar
  strikes = ["call_strike", "put_strike"]
  legs = {
    "front_call": OptionLeg(
      side=Side.SELL, expiry="front", strike="call_strike",
      option_type=OptionType.CALL,
    ),
    "back_call": OptionLeg(
      side=Side.BUY, expiry="back", strike="call_strike",
      option_type=OptionType.CALL,
    ),
    "front_put": OptionLeg(
      side=Side.SELL, expiry="front", strike="put_strike",
      option_type=OptionType.PUT,
    ),
    "back_put": OptionLeg(
      side=Side.BUY, expiry="back", strike="put_strike",
      option_type=OptionType.PUT,
    ),
  }


class CoveredCall(Structure):
  key = "covered_call"
  version = 1
  expiries = ["expiry"]
  strikes = ["strike"]
  legs = {
    "shares": StockLeg(side=Side.BUY, ratio=100),
    "call": OptionLeg(
      side=Side.SELL, expiry="expiry", strike="strike",
      option_type=OptionType.CALL,
    ),
  }
```

### Maths, exposed fields and actions

A structure owns the mechanics of the whole trade. The base class gives shared defaults, and each structure overrides what differs:

```python
class Structure(ABC):
  key: ClassVar[str]
  version: ClassVar[int]
  expiries: ClassVar[list[str]] = []
  strikes: ClassVar[list[str]] = []
  option_types: ClassVar[list[str]] = []
  legs: ClassVar[dict[str, AnyLeg]]
  exposes: ClassVar[frozenset[str]]  # collected from @computes
  actions: ClassVar[frozenset[str]]  # collected from @action, plus close

  def build(self, picks: SlotPicks, quantity: int) -> list[TradeLeg]:
    """Turn the selectors' picks into concrete legs."""
    return [leg.resolve(picks, quantity) for leg in self.legs.values()]

  @computes("trade.net_debit")
  def net_debit(self, trade: Trade) -> Decimal:
    return -sum(leg.net_amount for leg in trade.legs)

  def greeks(self, trade: Trade) -> Greeks:
    """Sum of leg greeks x ratio x side x multiplier."""

  @abstractmethod
  @computes("trade.max_loss")
  def max_loss(self, trade: Trade) -> Decimal | None: ...


class Vertical(Structure):
  key = "vertical"
  version = 1
  expiries = ["expiry"]
  strikes = ["short_strike", "long_strike"]

  @computes("trade.width")
  def width(self, trade: Trade) -> Decimal:
    return abs(trade.strike("short_strike") - trade.strike("long_strike"))

  @computes("trade.max_loss")
  def max_loss(self, trade: Trade) -> Decimal:
    if trade.net_debit > 0:  # debit spread
      return trade.net_debit
    width = self.width(trade) * trade.multiplier * trade.quantity
    return width + trade.net_debit
```

- `build` turns the selectors' picks into concrete legs.
- Methods marked `@computes("trade.<field>")` calculate fields of the whole trade, such as net debit, max loss and width.
- `greeks` adds up the legs.
- Methods marked `@action("<id>")` say what a lifecycle action means for a position (see [management actions](#management-actions)).

`exposes` and `actions` are never typed by hand. `Structure.__init_subclass__` collects every `@computes` method, inherited ones included, into `exposes`, and every `@action` method into `actions`, which always includes `close`. They can't drift from the implementation:

- The [field catalog](rule-engine.md#fields) declares each `trade.*` field once, with its type, unit and description. `@computes` only says which structures can supply it. At startup, every id in `exposes` must exist in the catalog.
- A rule that reads a field a structure doesn't expose fails validation. An add-on rule `trade.width ≤ 5` with no declared structures fails at startup with `addon:narrow_wings/entry_rules[0].condition.left: field 'trade.width' not exposed by structure 'calendar'`, and passes once the add-on declares `structures: ["vertical", "iron_condor"]`.
- A field's description must hold for every structure that computes it. An iron condor's `trade.width` is its widest wing, which still matches "widest distance between a short strike and its long strike". A structure that can't match the catalog's meaning doesn't expose the field.

The maths always run the current code, also for positions entered under an older structure version, so a fix to max loss reaches every position.

### Slot naming

Structures share one vocabulary, so rules that apply across structures line up. A test checks that every shipped structure follows it:

- Expiry slots: `front` and `back` when there are two, `expiry` when there is one.
- Strike slots: named by role and ending in `_strike`: `strike`, `short_strike`, `long_strike`, `call_strike`, `put_strike`, `short_call_strike`, and so on.
- Option-type slots: `option_type`.
- Legs: named for what they are: `front`, `back`, `short_call`, `long_put`, `front_call`, `shares`.

A leg and an expiry slot can share a name, such as a calendar's `front` leg on its `front` expiry, because an operand's `kind` tells them apart.

## Edges

Why the trade is taken. An edge is a JSON file (see [block files](#block-files)) with these properties:

| Property           | Meaning                                                                                 |
| ------------------ | --------------------------------------------------------------------------------------- |
| `key`, `name`      | Identifier and display name (`forward_factor`, `earnings_iv_crush`, …)                  |
| `version`          | Bumped whenever anything in the file changes                                            |
| `structures`       | Keys of the structures the edge works with. A new version keeps every key the last one listed |
| `params_schema`    | The params its rules and selectors read (see [params](#params))                         |
| `selectors`        | One selector per slot, across every listed structure (see [selectors](#selectors))      |
| `entry_rules`      | Rules a trade must meet to enter                                                        |
| `sizing_rules`     | Limits on the size of an entry                                                          |
| `management_rules` | Triggers checked against open positions, optionally with an `action`                    |

The `forward_factor` edge, shortened to one rule per rule set:

```json
{
  "$schema": "../schemas/edge.schema.json",
  "key": "forward_factor",
  "version": 1,
  "name": "Forward factor",
  "structures": ["calendar", "double_calendar"],
  "params_schema": {
    "ff_min": {
      "type": "number",
      "unit": "ratio",
      "default": 0.2,
      "min": 0,
      "max": 2,
      "description": "Lowest forward factor to enter at"
    },
    "front_dte": {
      "type": "integer",
      "unit": "days",
      "default": 30,
      "min": 7,
      "max": 90,
      "description": "Target days to the front expiry"
    },
    "back_dte": {
      "type": "integer",
      "unit": "days",
      "default": 60,
      "min": 14,
      "max": 180,
      "description": "Target days to the back expiry"
    },
    "exit_front_dte": {
      "type": "integer",
      "unit": "days",
      "default": 7,
      "min": 0,
      "max": 30,
      "description": "Roll once the front expiry is this close"
    }
  },
  "selectors": {
    "front": {
      "id": "nearest_dte",
      "args": { "dte": { "kind": "param", "id": "front_dte" } }
    },
    "back": {
      "id": "nearest_dte",
      "args": { "dte": { "kind": "param", "id": "back_dte" } }
    },
    "strike": {
      "id": "atm",
      "args": { "expiry": { "kind": "expiry", "id": "front" } }
    },
    "option_type": "call",
    "call_strike": {
      "id": "delta",
      "args": {
        "expiry": { "kind": "expiry", "id": "front" },
        "option_type": "call",
        "delta": 0.35
      }
    },
    "put_strike": {
      "id": "delta",
      "args": {
        "expiry": { "kind": "expiry", "id": "front" },
        "option_type": "put",
        "delta": -0.35
      }
    }
  },
  "entry_rules": [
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
  ],
  "sizing_rules": [],
  "management_rules": [
    {
      "key": "front_expiry_near",
      "label": "Roll the front leg before it expires",
      "enabled": true,
      "condition": {
        "op": "lte",
        "left": { "kind": "field", "id": "expiry.dte", "expiry": "front" },
        "right": { "kind": "param", "id": "exit_front_dte" }
      },
      "action": { "id": "roll", "args": { "expiry": "front" } }
    }
  ]
}
```

The edge's rules are checked once for every structure it lists, so `ff_above_min` is checked against both calendar and double calendar. Had it named legs (`{ "kind": "leg", "id": "front" }`), it would pass for calendar and fail with `entry_rules[0].condition.left.args.front: leg 'front' is not on structure 'double_calendar'`.

### Selectors

A selector says how one slot is picked when a trade is proposed. Fast entry, the screener and backtests all pick legs with the same selectors.

A selector is `{ "id": …, "args": { … } }`. It is the indicator operand's shape without `kind`, because it only ever appears in the `selectors` map, keyed by the slot it fills. Like indicators, selector kinds come from a registry in code, and each declares the name, type and unit of its args in an `args_schema`:

| Selector      | Fills         | Args                                      | Picks                                                  |
| ------------- | ------------- | ----------------------------------------- | ------------------------------------------------------ |
| `nearest_dte` | expiry slot   | `dte`                                     | The expiry nearest that many days out                  |
| `first_after` | expiry slot   | `date`                                    | The first expiry after a date, such as the next earnings date |
| `next_after`  | expiry slot   | `expiry`, `min_gap`                       | The first expiry at least `min_gap` days after another expiry slot |
| `atm`         | strike slot   | `expiry`                                  | The strike nearest the underlying's price on that expiry |
| `delta`       | strike slot   | `expiry`, `option_type`, `delta`          | The strike whose delta is nearest the target           |
| `pct_otm`     | strike slot   | `expiry`, `option_type`, `pct`            | The strike that far out of the money                   |
| `expected_move` | strike slot | `expiry`, `option_type`, `multiple`       | The strike that many expected moves away               |

Each arg is an operand, as in rules: a literal, a param (`{ "kind": "param", "id": "front_dte" }`), a field (`{ "kind": "field", "id": "ticker.next_earnings_date" }`) or an expiry slot (`{ "kind": "expiry", "id": "front" }`).

The `selectors` map is flat and covers every structure the edge lists. Validation runs once for each listed structure:

- Every expiry, strike and option-type slot of the structure has a selector.
- A key that no listed structure uses is an error, which catches typos.
- Args match the selector's `args_schema`, and a param arg must be declared in the edge's own `params_schema`.
- A selector that reads another slot is resolved after it, as `back` resolves after `front` when it uses `next_after`. A loop between slots fails validation.
- An option-type slot takes a literal (`"call"`, `"put"`) or an `enum` param of those values, never a selector.

`earnings_iv_crush` on a calendar, for example, picks `front` with `first_after` the next earnings date and `back` with `next_after` the front expiry and a `min_gap` of 21 days.

### Management actions

A management rule can carry an optional `action`: what the playbook says to do when it fires. It uses the same `id` and `args` shape as a selector:

- `{ "id": "close" }` closes every open leg. Every structure supports it.
- `{ "id": "roll", "args": { "expiry": "front" } }` closes every open leg on that expiry slot and reopens it on a later expiry. On a double calendar, rolling `front` rolls both front legs, because both sit on the `front` expiry slot. Only structures with an `@action("roll")` method support it.

Chrysos never places orders, so an action is still a reminder. It adds two things:

- The notification shows the action, such as "Roll front expiry". Opening it pre-fills the trade log: the legs to close and, for a roll, new legs picked by the edge's selectors. The user corrects the prices to the real fills and saves.
- The weekly review can compare what the user did with what the playbook said.

A management rule without an `action` is a plain reminder: the notification only says the rule fired. `action` is allowed only on management rules. Validation checks that every structure the block applies to supports the action and that its args name real slots, so an add-on can only use `close` unless it declares its structures ([ADR 0006](../adr/0006-per-leg-checks-use-trade-summary-fields.md)).

## Add-ons

Small rule packs that apply across edges (`liquidity_baseline`, `risk_2pct`). An add-on is a JSON file with `key`, `version`, `name`, `params_schema`, `entry_rules`, `sizing_rules` and `management_rules`, and optionally `structures`. With no `structures`, it applies to every structure, so its rules can't name slots, read fields only some structures expose, or use actions other than `close`; per-leg checks read summary fields on the trade instead ([ADR 0006](../adr/0006-per-leg-checks-use-trade-summary-fields.md)). Add-ons never set selectors.

## Presets

A preset is a named starting combination, such as "FF calendar" = calendar + `forward_factor` + `liquidity_baseline` + `risk_2pct`, with optional param values on top of the blocks' defaults. Presets are JSON files with `key`, `name`, `structure`, `edge`, `addons` and `params`.

Creating a playbook from a preset copies the preset's blocks and param values into the playbook's first version. After that the playbook doesn't follow the preset: `Playbook.preset_key` only records where it came from. Presets aren't versioned, since nothing else points at them. Users can also put together their own combination from any compatible structure, edge and add-ons.

## Params

Thresholds are named params, not numbers written into rules: a rule says FF > `ff_min`, and the playbook sets `ff_min` to 0.25. One value can feed several rules and selectors, a change shows in the version diff as `ff_min: 0.2 → 0.25`, and backtests sweep params when looking for a playbook's best configuration.

Params live at two levels:

- **The block declares them** in its `params_schema`. This is code, and it is the same for every playbook on that block.
- **The playbook version holds values** in `params`: a flat map of param name to value, holding only the values the user has set.

### `params_schema`

`params_schema` maps each param name to its declaration. Names are snake_case, unique across every block in the repo (a test fails on a clash, so the flat map of values can never collide), and never renamed or reused once shipped. A param whose type or unit changes ships under a new name, as rule keys do.

| Attribute     | Required                 | Meaning                                                                                                     |
| ------------- | ------------------------ | ----------------------------------------------------------------------------------------------------------- |
| `type`        | yes                      | `number`, `integer`, `bool` or `enum`, the same vocabulary as [fields](rule-engine.md#fields)               |
| `unit`        | for `number` and `integer` | `ratio`, `days` or `usd`, with the fields' conventions: ratios are fractions (`0.25` is 25%), durations are whole calendar days |
| `values`      | for `enum`               | The allowed values, such as `["call", "put"]`                                                               |
| `default`     | yes                      | The value used when a playbook sets none. Must fit the declaration                                          |
| `min`, `max`  | no, `number` and `integer` only | Inclusive bounds. The editor refuses values outside them, and backtests sweep between them           |
| `description` | yes                      | Shown in the playbook editor next to the input                                                              |

What the declaration buys:

- Rules are type- and unit-checked against it: comparing `{ "kind": "param", "id": "ff_min" }` with `expiry.dte` fails validation, because a ratio isn't days.
- The playbook editor builds its form from it.
- A block's rules and selectors can only use params its own `params_schema` declares, so every block validates on its own.

Structures declare no params.

### Values on a playbook version

`PlaybookVersion.params` holds only the values the user has set. The value a rule reads is the playbook's value if it has one, otherwise the default from the block version the playbook version points at. The "FF calendar" preset uses `forward_factor` and `liquidity_baseline`:

```jsonc
// forward_factor params_schema (code)
"ff_min":    { "type": "number", "unit": "ratio", "default": 0.2, "min": 0, "max": 2, … }
"front_dte": { "type": "integer", "unit": "days", "default": 30, "min": 7, "max": 90, … }

// liquidity_baseline params_schema (code)
"min_price": { "type": "number", "unit": "usd", "default": 20, "min": 0, "max": 1000, … }

// Alice's PlaybookVersion.params (database)
{ "ff_min": 0.25 }

// what her rules read
{ "ff_min": 0.25, "front_dte": 30, "min_price": 20 }
```

Alice raised `ff_min` and left the rest at their defaults, so a new default for `front_dte` in a later edge version reaches her playbook. Saving `"ff_min": 5` fails because the max is 2, and saving `"ff_max": 3` fails because no block the version uses declares `ff_max`. "Reset to default" removes the key.

If a block update removes a param the playbook has a value for, the value becomes an orphaned param value: it is kept in `params` and flagged on the playbook page and in the weekly review, never dropped silently, and no rule reads it.

## Block files

Structures are Python classes. Edges, add-ons and presets have no behaviour, only params, selectors and rules, so they are JSON files: exactly the form rules are stored and exported in ([ADR 0004](../adr/0004-rules-are-json-only.md)), so a block rule can be copied into a screener's custom rules as is.

```
server/app/modules/playbooks/
  structures/      calendar.py, vertical.py, …
  selectors/       the selector registry
  blocks/
    edges/         forward_factor.json, earnings_iv_crush.json
    addons/        liquidity_baseline.json, risk_2pct.json
    presets/       ff_calendar.json
  schemas/         edge.schema.json, addon.schema.json, preset.schema.json
  blocks.lock      content hash of every block version
```

Each JSON file is parsed by a Pydantic model (`Edge`, `Addon`, `PlaybookPreset`). The files in `schemas/` are generated from those models with `model_json_schema()`, and each block file names its schema in `$schema`, so the editor autocompletes properties and flags typos inside the JSON.

### Checks

Every block is checked at startup, and the app refuses to boot on any error. Each error names the block and the path, such as `edge:forward_factor/selectors.back.args.dte`:

1. Every file parses against its model.
2. Every id in a structure's `exposes` exists in the field catalog.
3. Every edge is checked against every structure it lists: its selectors (see [selectors](#selectors)) and every rule ([rule validation](rule-engine.md#validation)), including actions.
4. Every add-on's rules are checked against every structure it applies to.
5. Every preset names an existing structure, a compatible edge and existing add-ons, and its param values fit the blocks' declarations.
6. Each block's content is compared with its recorded [block versions](#block-versions) (below).

Tests run the same checks in CI, plus:

- The lock-file test: `blocks.lock` records a content hash for every block key and version. The test fails if a block's content changed while its version didn't, so a forgotten bump is caught before a deploy. For a structure, the hash covers its shape (slots, legs, `exposes`, `actions`).
- Param names are unique across every block.
- Every shipped structure follows the [slot naming](#slot-naming) convention.
- Every valid combination of structure, edge and add-ons resolves, picks legs from a fixture chain, and evaluates its rules.

### Block versions

A block file only holds the latest version of its block, but positions entered under an older version must keep reading that version's rules and selectors. Each released block version is therefore recorded once in the database as a `BlockVersion` row, which never changes afterwards:

- At startup, each block is compared with its rows. If no row exists for its kind, key and version, one is written with the block's content and its hash.
- If a row exists for the same version but the hash differs, startup fails: "`forward_factor` v2 changed without a version bump". The lock-file test catches this earlier; the startup check is the backstop.
- A row that no playbook version points at yet may be replaced, so trying out a block in development doesn't force a bump each time.
- A new version of a block can't break playbooks already on it. Startup fails if a new edge version drops a structure the previous version listed (ship a new edge key instead), or if a param keeps its name but changes type or unit (ship it under a new name). A structure that drops or renames a slot an edge uses is already caught by check 3.
- For an edge or add-on, the row holds the whole file. For a structure, it holds the shape (slots, legs, `exposes`, `actions`), dumped from the class; its maths always run the current code.

| id | kind  | key                | version | content                                               |
| -- | ----- | ------------------ | ------- | ----------------------------------------------------- |
| 3  | structure | calendar       | 1       | slots, legs, `exposes`, `actions`                     |
| 7  | edge  | forward_factor     | 1       | params_schema, selectors, rules (`ff_min` default 0.2) |
| 9  | edge  | forward_factor     | 2       | the same, with `ff_min` default 0.25                  |
| 8  | addon | liquidity_baseline | 1       | params_schema, rules                                  |

A position entered under a playbook version that points at row 7 keeps reading v1. Fifty playbooks on v2 all point at row 9, stored once. Rule violations and trigger states point at the block version and the rule key, so they find the exact rule that was broken or fired.

## Versions and changes

Every save applies immediately. A save can change the structure, the edge, the add-ons and the param values; the playbook's name and visibility aren't versioned.

- One save is one version. The editor keeps unsaved edits as a draft, and saving writes a single new version covering everything that changed, with an optional note. A save that changes nothing creates no version.
- A version points at one block version for its structure, one for its edge and one for each add-on, and holds the param values the user set. Nothing is copied from the blocks.
- If the latest version isn't referenced yet (no position points at it), saving amends it in place instead of adding another version, so a burst of tweaks doesn't pile up versions. Once anything references a version, it is frozen.
- The current version is the one with the highest number. There is no revert; to go back, the user sets the old values again and saves.
- Each position records the version it was entered under and is always managed under it. Its management rules and alerts keep using the rules it was entered with, so editing a playbook never rewrites the rules of a trade in progress. New entries and screener runs use the current version.

Every playbook has a read-only version history: number, date, source, note, what changed, and how many of the user's positions were entered under each version. What changed isn't stored. It is computed by comparing a version with the one before it: blocks added, removed or moved to another version, and resolved param values that differ. For a block that moved to another version, comparing the two block version rows shows which rules, selectors and defaults changed.

Findings from self-analytics and models don't change playbooks. They appear as [suggestions](weekly-review.md#playbooksuggestion) in the weekly review, and the user makes any change by hand.

### Block updates

When a deploy bumps a block, the deploy is the decision:

- Each playbook whose current version uses an older version of a bumped block gets one `block_update` version, pointing at the new block versions and keeping its param values. One version covers every block bumped in that deploy, and the weekly review lists it under what changed that week.
- Because playbooks hold only blocks and param values, an update always applies cleanly. The only leftover is an orphaned param value when a param is removed (see [values](#values-on-a-playbook-version)), and updates that would break a playbook are refused at startup (see [block versions](#block-versions)).
- Screeners have no version of their own: each run uses its playbook's current version and records it on the run's job, so a screener picks up the update on its next run.
- Open positions stay on the version they were entered under.

## Public playbooks

A playbook is private by default. Its owner can make it public, like a [watchlist](watchlists.md), so a small group doesn't have to build the same strategy several times.

- Any user can choose a public playbook when planning a trade. Their positions, journals, stats and self-analytics stay private to them.
- Only the owner edits a public playbook. Edits and block updates apply to everyone using it, while each open position stays on the version it was entered under.
- A user who wants different settings creates their own playbook, usually from the same [preset](#presets). There is no fork or follow link between playbooks.
- Once another user has a position on a public playbook, it can't be made private or deleted, so their positions always point at something they can see. The owner archives it instead (`is_active = false`): no new entries and no screener, but existing references still resolve. A public playbook nobody else has used can be switched back to private or deleted freely.
- A public playbook can have one public screener, whose hits are broadcast to the deployment's [channels](notifications.md#channels) (see [screener](screener.md#public-and-private-screeners)).

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Structure
*(code, Python class)* What is traded: the slots, the legs and the maths of the whole trade.
- `key` (calendar, vertical, diagonal, double_calendar, iron_condor, iron_fly, straddle, covered_call, stock, …)
- `version` (bumped whenever its shape changes: slots, legs, `exposes` or `actions`)
- `name`
- `expiries`, `strikes`, `option_types` (slot names)
- `legs` (leg name → `StockLeg` or `OptionLeg`)
- `exposes` (collected from `@computes` methods)
- `actions` (collected from `@action` methods, plus `close`)

### Edge
*(code, JSON file)* Why the trade is taken.
- `key` (forward_factor, earnings_iv_crush, …)
- `version` (bumped whenever the file changes)
- `name`
- `structures` (compatible structure keys; a new version keeps every key the previous one listed)
- `params_schema` (param name → [Param](#param))
- `selectors` (slot name → [Selector](#selector), or a literal or enum param for an option-type slot)
- `entry_rules`, `sizing_rules`, `management_rules` ([rules](rule-engine.md#rule); management rules may carry an `action`)

### Addon
*(code, JSON file)* Cross-cutting rule pack. Adds rules only; never sets selectors.
- `key` (liquidity_baseline, risk_2pct, …)
- `version`
- `name`
- `structures` (optional; applies to all when empty)
- `params_schema`
- `entry_rules`, `sizing_rules`, `management_rules`

### PlaybookPreset
*(code, JSON file)* A named starting combination, such as "FF calendar". Not versioned; copied into a playbook's first version.
- `key`
- `name`
- `structure` (structure key)
- `edge` (edge key; must list the structure)
- `addons` (add-on keys)
- `params` (optional values on top of the blocks' defaults)

### Param
*(value object, in a block's `params_schema`)* The declaration of one param; see [`params_schema`](#params_schema).
- `type` (number, integer, bool, enum)
- `unit` (ratio, days, usd; for number and integer)
- `values` (for enum)
- `default`
- `min`, `max` (optional; number and integer only)
- `description`

### Selector
*(value object, in an edge's `selectors`)* How one slot is picked; see [selectors](#selectors).
- `id` (a selector from the registry, such as `nearest_dte`)
- `args` (arg name → operand, checked against the selector's `args_schema`)

### BlockVersion
One released version of a block, written at startup the first time it is deployed and never changed once a playbook version points at it. See [block versions](#block-versions).
- `id`
- `kind` (structure, edge, addon)
- `key`
- `version`
- `content` (JSONB: the whole file for an edge or add-on; the shape for a structure)
- `content_hash`
- `created_at`

Unique on (`kind`, `key`, `version`).

### Playbook
A user's playbook. Identity only: what it is made of lives on its versions, and its current version is the one with the highest `number`.
- `id`
- `user_id` → User (owner; the only user who can edit it)
- `name`
- `visibility` (public, private; can't return to private once another user has a position on it)
- `preset_key` (nullable; the preset it was created from, as a label only)
- `is_active` (false when archived: no new entries or screener runs)

### PlaybookVersion
One saved state of a playbook. Frozen once a position references it; until then a later save amends it in place.
- `id`
- `playbook_id` → Playbook
- `number`
- `structure_version_id` → BlockVersion (kind structure)
- `edge_version_id` → BlockVersion (kind edge; the edge must list the structure's key)
- `params` (JSONB: only the values the user set, param name → value)
- `source` (initial, user, block_update)
- `note` (optional, why the change was made)
- `created_at`

Unique on (`playbook_id`, `number`). The app checks that each block version has the right kind.

### PlaybookVersionAddon
The add-ons a playbook version uses. Primary key (`playbook_version_id`, `addon_version_id`). The app checks that each row points at an add-on block version and that no add-on appears twice.
- `playbook_version_id` → PlaybookVersion
- `addon_version_id` → BlockVersion (kind addon)

## Related

- [Rule engine](rule-engine.md) for the rule format, fields, operands and slots
- [Screener](screener.md), [journal and trade log](journal-and-trade-log.md) and [weekly review](weekly-review.md), which all read playbooks
- [Notifications](notifications.md) for management triggers and the notifications they raise
- [Users and access](users-and-access.md) for what public playbooks share and what stays private
- [PlaybookSuggestion](weekly-review.md#playbooksuggestion), findings about a playbook shown in the weekly review
- [ADR 0001](../adr/0001-public-playbooks-without-change-proposals.md) for why there are no change proposals or forks
- [ADR 0008](../adr/0008-expiry-slots-and-the-expiry-operand.md) for expiry slots
- [ADR 0009](../adr/0009-playbook-versions-point-at-immutable-block-versions.md) for why playbook versions hold only block versions and param values
