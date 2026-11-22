# Roadmap

The rough outline and plan for Chrysos, split into phases.

## Phase 0 (MVP)

- Auth (two users, CLI-seeded, session login and logout)
- Data layer (rate limiter, cache, end-of-day chain snapshots)
  - At this point in time, we will use yfinance as the primary `MarketDataProvider` while we continue experimenting with MooMoo's OpenD and enable it in Phase 1.
- Analytics registry with the starter set (forward factor, term structure, expected move, GEX, etc.)
- Rule engine and playbooks (structures, edges, add-ons and presets as code, block versions, param values, management actions, versioning with version history, public playbooks)
- Journal and trade log (notes with ticker mentions and hashtags, plans, feelings, positions, executions, entry snapshots, soft enforcement, violations)
- Ticker page (chart with trade markers and GEX levels, analytics panels)
- Weekly review (with suggestions from self-analytics)

The data layer here should be done quick to prototype the entire system, but kept easily swappable behind the `MarketDataProvider` interface for flexibility.

## Phase 1

- Screeners (two-stage, nightly, calendar and vertical, hits listed in the app, shared chain fetch cache across screeners, one public screener per public playbook posting hits to Discord)
- News (configurable sources, ticker tagging, session digests read in the app, Discord alerts for high-importance public news, news markers on the ticker page)
- Preserve historical data
  - Once the integration of MooMoo's OpenD is ready, start storing data for future needs
- Backtesting
  - Run playbooks against historical data and sweep their named parameters (and swap edges or structures) to find the best configuration for each.
- Alerts and management triggers (public alert events to the shared Discord server; private ones are recorded and shown in the app)

## Future Plans

- In-app notifications for private alert events: management triggers, screener hits, digests, review and position reminders, users' own alerts and news on held tickers or private watchlists
- Per-user notification settings (which alert events each user receives and where). Not designed yet; Discord stays the group feed for public alert events.
- More ways for a trigger to fire: on every evaluation while true, at most once a day, or once only (see [ADR 0005](adr/0005-triggers-fire-on-becoming-true.md))
- Pre-trade checklist: questions a playbook asks before entry, answered in the trade plan (removed from the MVP, see [ADR 0009](adr/0009-playbook-versions-point-at-immutable-block-versions.md))
- Playbook extras, if the simple model falls short: one-click apply for suggestions, user rules (rules a playbook's owner adds without a deploy), following a public playbook with personal overrides, and an optional cooling-off period before structural edits apply
- Fundamentals indicators (P/E) and the health score, once a fundamentals source is confirmed
- Research files (a business summary per ticker, shown with the notes that mention it)
- Per-user setting to require a linked thesis before entering a trade
- Earnings analysis
- Models on the user's trades and on stored market history
- SEC filing parser that reads specific filing sections into structured data
- Automatic fill import from moomoo, with unplanned-trade detection
- Parsing pasted moomoo order confirmations for faster entry
- Sharing watchlists with specific users
- More indicators: IV rank and percentile once history exists, skew