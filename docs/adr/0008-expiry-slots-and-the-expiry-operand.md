# 0008: Expiry slots and the expiry operand

- Status: accepted
- Date: 2026-11-22

## Context

An edge lists several structures and its rules are checked against each one. Rules named legs: forward factor read the `front` and `back` legs, and "no earnings between the legs" read `leg.expiry` on both. That works on a calendar, but a double calendar has no single `front` leg, only `front_call` and `front_put`, so the same edge needed a second copy of each rule per structure. These rules don't depend on a leg at all: they depend only on the expiries the legs sit on.

## Decision

- Structures declare slots that legs point at: expiry slots (`front`, `back`, or `expiry` when there is one), strike slots (ending in `_strike`) and option-type slots. Selectors fill slots, not legs.
- A new operand kind, `expiry` (`{ "kind": "expiry", "id": "front" }`), passes an expiry slot whole to an indicator or selector, and a new field group, `expiry.*` (`expiry.date`, `expiry.dte`), is read on an expiry slot (`{ "kind": "field", "id": "expiry.dte", "expiry": "front" }`). `leg.expiry` and `leg.dte` are removed.
- A rule names the least specific slot that holds what it needs: an expiry slot for facts about expiries, a leg for facts about one leg, and `trade.*` fields for the whole trade.
- Structures follow one slot naming convention, checked by a test, so rules line up across structures.
- Legs are `StockLeg` or `OptionLeg`. Option-only leg fields declare `instruments`. `right` is renamed `option_type`.

## Consequences

- One forward-factor rule works on calendar, double calendar and diagonal, because they share the `front` and `back` expiry slots.
- Rolling an expiry slot rolls every leg on it, so a double calendar's front roll moves both front legs.
- The rule format gains one operand kind and one field group, and validation checks that every slot a rule names exists on each structure the block applies to.

## Considered options

- Keep naming legs, with one selector and rule set per structure in each edge: no new operand, but rules are copied per structure and drift apart.
- Put dates on the legs only and let rules name any leg on the expiry: works, but the rule still depends on which legs a structure happens to have.
