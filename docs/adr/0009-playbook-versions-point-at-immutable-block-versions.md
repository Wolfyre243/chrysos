# 0009: Playbook versions point at immutable block versions and hold only param values

- Status: accepted
- Date: 2026-11-22

## Context

A playbook is put together from blocks defined in code: one structure, one edge and any add-ons. Positions must keep reading the rules and selectors of the playbook version they were entered under, even after a deploy ships a newer block version. Code only holds the latest version of each block, so every playbook version stored a resolved copy of its blocks' rules, selectors and params, plus the user's overrides (disabled rules, edited rules, extra user rules and checklist items) so block updates could be re-applied on top of them. Fifty playbooks on one edge held fifty copies of it, and violations pointed at rules by ref strings such as `edge:forward_factor/ff_above_min`.

## Decision

- Each released block version is recorded once in a `BlockVersion` row, written at startup and never changed once a playbook version points at it. A row whose content changed without a version bump fails startup.
- A playbook version holds foreign keys to the block versions of its structure, edge and add-ons (the add-ons through `PlaybookVersionAddon`), and `params`, holding only the values the user set. Nothing is copied from the blocks, and the diff between versions is computed, not stored.
- There are no overrides and no user rules. A playbook's rules are exactly its blocks' rules; params are the only thing a playbook tunes. A user who wants different rules picks other add-ons or builds another playbook. The pre-trade checklist is removed until after Phase 1.
- Rule violations and trigger states point at a block rule with `block_version_id` and `rule_key`.
- Block updates apply automatically as one `block_update` version per playbook. Startup refuses a new block version that would break playbooks on it: an edge dropping a structure, or a param changing type or unit under the same name.

## Consequences

- Each block version is stored once, and old positions keep reading the exact rules they were entered under.
- Block updates always apply cleanly. The only leftover is an orphaned param value when a param is removed, which is kept and flagged.
- Lost: per-playbook tweaks to rules. With a small group and mostly shared playbooks, building another playbook is enough. User rules and following a public playbook with personal overrides are deferred to later.

## Considered options

- A resolved copy of every rule in each playbook version, with overrides: what the docs had before. Copies every block into every version, and block updates must be merged with edited rules.
- Every block version kept as its own file in the repo: no copies, but the repo keeps growing, and old Python structure classes would have to be kept too.
- A `BlockRule` table with one row per block rule, so violations get a real foreign key to the rule: adds a table and startup work for an integrity check the code already guarantees, since violations are written by the code that just evaluated that rule.
