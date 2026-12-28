# Chrysos docs

Design documentation for Chrysos. Start with the [overview](../README.md#overview) in the root README.

## Concepts

How Chrysos works and why.

- [Users and access](concepts/users-and-access.md): CLI-created users, sessions, what is private, public or shared
- [Playbooks](concepts/playbooks.md): structures, edges, add-ons, presets, parameters, versioning and public playbooks
- [Rule engine](concepts/rule-engine.md): fields, indicators, operands, conditions, rules and rule sets, and how features read results
- [Market data](concepts/market-data.md): the `MarketData` service and clock, providers and their gateway, capabilities and their wiring in `Sources`, read failures, caching, history (chain snapshots and daily bars), reference data and corporate actions
- [Rate limiting](concepts/rate-limiting.md): kinds of limit, how providers declare them, waiting, priority and penalties
- [System settings](concepts/system-settings.md): `SystemSettings` and `.env`, the variable list, and how each process builds its services at startup
- [Watchlists](concepts/watchlists.md): public or private ticker groups that decide snapshot and news coverage
- [Backtesting](concepts/backtesting.md): replaying history through the live logic (early concept, Phase 2)
- [Analytics](concepts/analytics.md): indicator registry, fundamentals, health score, research files, earnings analysis, ticker page
- [Screener](concepts/screener.md): when screeners run, the two-stage pipeline, results, stale quotes and custom rules
- [Journal and trade log](concepts/journal-and-trade-log.md): notes (theses and journal notes, with ticker mentions), plans, feelings, positions, entry snapshots, soft enforcement
- [News and digests](concepts/news-and-digests.md): sources, ingestion, session digests and the LLM budget
- [Notifications](concepts/notifications.md): what raises notifications, who sees them, channels, and alerts with their titles, triggers, cooldowns and the trigger check
- [Weekly review](concepts/weekly-review.md): process grading, self-analytics and later models
- [Scheduling and time](concepts/scheduling-and-time.md): timezones, market hours, job types, the dispatcher and job records

## Guides

Short how-to tutorials for housekeeping tasks. None yet.

## References

Lookup material.

- [Glossary](references/GLOSSARY.md): domain terms
- [Data model](references/data-model.md): table conventions, index of entities and cross-page relationships (each concept page holds its own entities)

## Decisions

Architecture decision records: why the design is the way it is.

- [0001: Public playbooks, without change proposals or forks](adr/0001-public-playbooks-without-change-proposals.md)
- [0002: Rules have no severity; users disable them instead](adr/0002-rules-without-severity.md)
- [0003: Rules don't pin indicator versions](adr/0003-rules-dont-pin-indicator-versions.md)
- [0004: Rules are written and stored as JSON only](adr/0004-rules-are-json-only.md)
- [0005: Triggers fire when they become true, with a cooldown](adr/0005-triggers-fire-on-becoming-true.md)
- [0006: Per-leg checks use summary fields on the trade](adr/0006-per-leg-checks-use-trade-summary-fields.md)
- [0007: Rules don't do arithmetic](adr/0007-rules-dont-do-arithmetic.md)
- [0008: Expiry slots and the expiry operand](adr/0008-expiry-slots-and-the-expiry-operand.md)
- [0009: Playbook versions point at immutable block versions and hold only param values](adr/0009-playbook-versions-point-at-immutable-block-versions.md)
- [0010: Market history is stored in Parquet files, not Postgres](adr/0010-market-history-in-parquet.md)
- [0011: Providers are live-only; "as of" comes from the `MarketData` clock and history](adr/0011-providers-are-live-only.md)
- [0012: Screener results live only in Redis](adr/0012-screener-results-live-only-in-redis.md)
- [0013: One dispatcher, with jobs recorded in Postgres and arq as a replaceable queue](adr/0013-one-dispatcher-with-jobs-in-postgres.md)
- [0014: Providers own how they call their vendor](adr/0014-providers-own-how-they-call-their-vendor.md)
- [0015: Rules are evaluated against nested subjects](adr/0015-rules-are-evaluated-against-nested-subjects.md)
- [0016: Indicator args only change by addition, and indicators have no scope](adr/0016-indicator-args-only-change-by-addition.md)
- [0017: Broken structures never reform](adr/0017-broken-structures-never-reform.md)
- [0018: The client is a single-page app, not rendered on the server](adr/0018-client-is-a-single-page-app.md)

## Other

- [Architecture](architecture.md): stack, deployment and external dependencies
- [Roadmap](roadmap.md): phase scope (Phase 0 MVP, Phase 1, future plans)
- [Diagrams](diagrams/): draw.io design diagrams
- [Agents](agents/): conventions for coding agents (specs, issue tracker, triage labels, domain docs, open questions)
- [Specs](../spec/): one file per piece of work, written and reviewed before it is built (see [how specs work](agents/specs.md))
