# Data model

Index of the entities to model in the ERD. Each entity's attributes live on the concept page of the feature that owns it, in its "Data model" section. This page holds the conventions every table follows, the index of entities, and the relationships that cross pages.

## Conventions

- Every table has `created_at` / `updated_at` unless noted.
- All timestamps are `timestamptz`, stored in UTC (see [scheduling and time](../concepts/scheduling-and-time.md)).
- Tables are normalized to third normal form. Values that can be derived from other rows are computed in views rather than stored; any accepted break is documented on the entity's concept page.
- `→ Entity` marks a foreign key. Use the index below to find an entity on another page.
- *(code)* marks items defined in code, not stored as tables, but referenced by keys from tables.
- *(view)* marks a SQL view: computed on read from other tables, never stored.
- *(history, Parquet)* marks market history stored as Parquet files rather than Postgres tables (see [ADR 0010](../adr/0010-market-history-in-parquet.md)). History rows have no `created_at` / `updated_at`, are never updated, and no Postgres table points at them.
- Caches are not entities: they live in Redis and are listed in [market data](../concepts/market-data.md#caching).
- *(value object, stored as JSONB)* marks a shape stored inside another table's JSONB column, not as a table of its own. Some value objects also appear in block files, such as rules and params.
- When adding an entity, put it on the owning concept page, add it to the index, and add its foreign keys to the relationships diagram.

## Index

| Area                  | Page                                                              | Entities                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| --------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Users and access      | [users-and-access](../concepts/users-and-access.md#data-model)    | [User](../concepts/users-and-access.md#user), [AuthSession](../concepts/users-and-access.md#authsession)                                                                                                                                                                                                                                                                                                                                                                        |
| Market data           | [market-data](../concepts/market-data.md#data-model)              | [Ticker](../concepts/market-data.md#ticker), [ChainSnapshot](../concepts/market-data.md#chainsnapshot) *(history, Parquet)*, [DailyBar](../concepts/market-data.md#dailybar) *(history, Parquet)*, [CorporateAction](../concepts/market-data.md#corporateaction), [RateCurve](../concepts/market-data.md#ratecurve), [EarningsEvent](../concepts/market-data.md#earningsevent), [EarningsExpectation](../concepts/market-data.md#earningsexpectation), [FundamentalsSnapshot](../concepts/market-data.md#fundamentalssnapshot), [ProviderCallLog](../concepts/market-data.md#providercalllog) |
| Watchlists            | [watchlists](../concepts/watchlists.md#data-model)                | [Watchlist](../concepts/watchlists.md#watchlist), [WatchlistItem](../concepts/watchlists.md#watchlistitem)                                                                                                                                                                                                                                                                                                                                                                      |
| Analytics             | [analytics](../concepts/analytics.md#data-model)                  | [Indicator](../concepts/analytics.md#indicator) *(code)*                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Research              | [analytics](../concepts/analytics.md#data-model)                  | [TickerResearch](../concepts/analytics.md#tickerresearch)                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Playbooks             | [playbooks](../concepts/playbooks.md#data-model)                  | [Structure](../concepts/playbooks.md#structure) *(code)*, [Edge](../concepts/playbooks.md#edge) *(code)*, [Addon](../concepts/playbooks.md#addon) *(code)*, [PlaybookPreset](../concepts/playbooks.md#playbookpreset) *(code)*, [Param](../concepts/playbooks.md#param) *(value object)*, [Selector](../concepts/playbooks.md#selector) *(value object)*, [BlockVersion](../concepts/playbooks.md#blockversion), [Playbook](../concepts/playbooks.md#playbook), [PlaybookVersion](../concepts/playbooks.md#playbookversion), [PlaybookVersionAddon](../concepts/playbooks.md#playbookversionaddon) |
| Rules                 | [rule-engine](../concepts/rule-engine.md#data-model)              | [Rule](../concepts/rule-engine.md#rule) *(value object)*, [Field](../concepts/rule-engine.md#field) *(code)*                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Journal and trade log | [journal-and-trade-log](../concepts/journal-and-trade-log.md#data-model) | [Note](../concepts/journal-and-trade-log.md#note), [PositionNote](../concepts/journal-and-trade-log.md#positionnote), [NoteTicker](../concepts/journal-and-trade-log.md#noteticker), [NoteTag](../concepts/journal-and-trade-log.md#notetag), [TradePlan](../concepts/journal-and-trade-log.md#tradeplan), [Position](../concepts/journal-and-trade-log.md#position), [Execution](../concepts/journal-and-trade-log.md#execution), [ExecutionLeg](../concepts/journal-and-trade-log.md#executionleg), [TradeFeeling](../concepts/journal-and-trade-log.md#tradefeeling), [EntrySnapshot](../concepts/journal-and-trade-log.md#entrysnapshot), [RuleViolation](../concepts/journal-and-trade-log.md#ruleviolation), [position_summary](../concepts/journal-and-trade-log.md#position_summary) *(view)* |
| Weekly review         | [weekly-review](../concepts/weekly-review.md#data-model)          | [WeeklyReview](../concepts/weekly-review.md#weeklyreview), [TradeGrade](../concepts/weekly-review.md#tradegrade), [PlaybookSuggestion](../concepts/weekly-review.md#playbooksuggestion)                                                                                                                                                                                                                                                                                                                                            |
| Screeners             | [screener](../concepts/screener.md#data-model)                    | [Screener](../concepts/screener.md#screener-1), [ScreenerRun](../concepts/screener.md#screenerrun), [ScreenerResult](../concepts/screener.md#screenerresult)                                                                                                                                                                                                                                                                                                                     |
| News and digests      | [news-and-digests](../concepts/news-and-digests.md#data-model)    | [NewsSource](../concepts/news-and-digests.md#newssource), [NewsArticle](../concepts/news-and-digests.md#newsarticle), [ArticleTicker](../concepts/news-and-digests.md#articleticker), [Digest](../concepts/news-and-digests.md#digest), [DigestArticle](../concepts/news-and-digests.md#digestarticle), [LLMUsage](../concepts/news-and-digests.md#llmusage)                                                                                                                 |
| Alerts                | [alerts](../concepts/alerts.md#data-model)                        | [Alert](../concepts/alerts.md#alert), [TriggerState](../concepts/alerts.md#triggerstate), [AlertEvent](../concepts/alerts.md#alertevent), [NotificationDelivery](../concepts/alerts.md#notificationdelivery)                                                                                                                                                                                                                                                                                                                 |
| Scheduling            | [scheduling-and-time](../concepts/scheduling-and-time.md#data-model) | [JobRun](../concepts/scheduling-and-time.md#jobrun)                                                                                                                                                                                                                                                                                                                                                                                                                             |
| System                | this page                                                         | [AppSetting](#appsetting)                                                                                                                                                                                                                                                                                                                                                                                                                                                       |

## Relationships

Foreign keys between stored tables. Edges to `User` (every private table has `user_id`) and to `Ticker` (most market tables have `symbol`) are left out to keep the diagram readable.

```mermaid
erDiagram
  EarningsEvent ||--o{ EarningsExpectation : "captured for"
  Watchlist ||--o{ WatchlistItem : contains

  Playbook ||--o{ PlaybookVersion : "versioned as"
  BlockVersion ||--o{ PlaybookVersion : "structure of"
  BlockVersion ||--o{ PlaybookVersion : "edge of"
  PlaybookVersion ||--o{ PlaybookVersionAddon : uses
  BlockVersion ||--o{ PlaybookVersionAddon : "add-on in"

  Note ||--o{ NoteTicker : mentions
  Note ||--o{ NoteTag : "tagged with"
  Note ||--o{ PositionNote : "linked by"
  Position ||--o{ PositionNote : "linked by"

  PlaybookVersion ||--o{ Position : "entered under"
  ScreenerResult |o--o{ Position : originates
  Position ||--o| TradePlan : "planned by"
  Position ||--o{ Execution : has
  Execution ||--o{ ExecutionLeg : has
  Execution ||--o{ TradeFeeling : "felt at"
  Execution ||--o{ EntrySnapshot : "captured at"
  Execution ||--o{ RuleViolation : "detected at"
  BlockVersion |o--o{ RuleViolation : "rule from"

  WeeklyReview ||--o{ TradeGrade : grades
  Position ||--o{ TradeGrade : "graded in"
  WeeklyReview ||--o{ PlaybookSuggestion : shows
  Playbook ||--o{ PlaybookSuggestion : "suggested for"
  PlaybookVersion |o--o{ PlaybookSuggestion : "acted on in"

  Playbook ||--o{ Screener : "screened by"
  Screener ||--o{ ScreenerRun : runs
  PlaybookVersion ||--o{ ScreenerRun : "run with"
  ScreenerRun ||--o{ ScreenerResult : finds

  NewsSource ||--o{ NewsArticle : publishes
  NewsArticle ||--o{ ArticleTicker : "tagged with"
  Digest ||--o{ DigestArticle : includes
  NewsArticle ||--o{ DigestArticle : "included in"
  LLMUsage ||--o| Digest : "paid for"

  Alert |o--o{ TriggerState : "watched by"
  Position |o--o{ TriggerState : "watched by"
  BlockVersion |o--o{ TriggerState : "rule from"
  TriggerState |o--o{ AlertEvent : raises
  NewsArticle |o--o{ AlertEvent : about
  ScreenerRun |o--o| AlertEvent : batches
  AlertEvent |o--o{ NotificationDelivery : "delivered by"
  Digest |o--o{ NotificationDelivery : "delivered by"
```

## AppSetting

Global key/value settings. System-wide, so it has no owning concept page. Secrets such as the Discord webhook URL are environment variables, not settings (see [architecture.md](../architecture.md#notifications)).
- `key`
- `value` (JSONB)

Example keys: `llm_monthly_budget_usd`, `universe_refresh_schedule`, `management_trigger_cooldown`.
