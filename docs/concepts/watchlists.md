# Watchlists

Public or private ticker groups. They decide which tickers get [chain snapshots](market-data.md#capture-jobs), GEX and news coverage, and are separate from the screener universe (daily bars cover both). Removing a ticker stops new captures; its history is kept. When a ticker changes symbol, its watchlist items move to the new symbol (see [symbol changes](market-data.md#symbol-changes)).

## Data Model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### Watchlist
- `id`
- `owner_id` → User
- `name`
- `description`
- `visibility` (public, private)

### WatchlistItem
- `watchlist_id` → Watchlist
- `symbol` → Ticker
- `sort_order`
- `note`
- `added_at`