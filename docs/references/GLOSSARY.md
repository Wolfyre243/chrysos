# Glossary

**Playbook version**: one saved state of a playbook: the version of each block it uses and the param values set on it. Positions record the version they were entered under and are managed under it until they close. See [playbooks](../concepts/playbooks.md#versions-and-changes).

**Public playbook**: a playbook its owner has shared with all users. Anyone can open positions on it; only the owner edits it. The positions entered under it stay private. See [playbooks](../concepts/playbooks.md#public-playbooks).

**Public screener**: the one screener a public playbook may have, run by the playbook's owner. Its hits are shared with every user and broadcast to channels. See [screener](../concepts/screener.md#public-and-private-screeners).

**Block update**: a playbook version written automatically when a deploy bumps the version of a structure, edge or add-on the playbook uses. One per playbook per deploy. Screeners pick it up on their next run; open positions stay on the version they were entered under.

**Orphaned param value**: a value set on a playbook for a param that a block update removed or renamed. Kept and flagged, never dropped silently. Avoid: *orphaned override* (there are no overrides).

**Block**: one of the parts a playbook is put together from: a structure, an edge or an add-on. Blocks are defined and versioned in code; users combine them but don't create them. See [playbooks](../concepts/playbooks.md#building-blocks).

**Block version**: one released version of a block. Recorded once when it is first deployed and never changed afterwards, so playbook versions entered under it keep reading it after newer versions ship.

**Structure**: the block that says what is traded: the legs, the expiries and strikes they share, and the maths of the whole trade (P&L, max loss, what a roll means). Calendar, vertical, iron condor and plain stock are structures.

**Broken structure**: an open position whose legs no longer match its structure: a leg closed while others stay open, two contracts under one leg, a leg outside the structure, or legs out of their declared ratio. The position keeps its structure and playbook. Rules that need the missing shape are unknown, and Chrysos never turns it into another structure by itself. Avoid: *reformed structure*.

**Edge**: the block that says why a trade is taken, meaning the mispricing or event being bet on, such as forward factor or earnings IV crush. It brings the selectors, the params and the rules. A playbook has exactly one.

**Add-on**: a block of rules that applies across edges, such as a liquidity baseline or a sizing limit. It never picks legs. Avoid: *plugin*, *extension*.

**Leg**: one instrument in a structure, bought or sold in a fixed ratio to the others. A stock leg is shares of the underlying; an option leg is a call or a put on one expiry slot and one strike slot. Avoid: *right* (say *option type*).

**Expiry slot**: a named expiration in a structure that one or more legs sit on, such as a calendar's `front` and `back`. Rules about expiries name the expiry slot rather than a leg, so the same rule works on every structure with those slots.

**Strike slot**: a named strike price in a structure that one or more legs share, such as a vertical's short and long strike.

**Selector**: how an edge picks the value of one slot when a trade is proposed, such as the expiry nearest 30 days out or the at-the-money strike. Fast entry, the screener and backtests all pick legs with the same selectors.

**Param**: a named setting a block declares, such as the minimum forward factor, whose value each playbook version sets. Rules and selectors read params instead of holding the number. Avoid: *argument* (what an indicator or selector takes).

**Note**: markdown text the trader writes, either a thesis or a journal note. Private to its author. See [journal and trade log](../concepts/journal-and-trade-log.md#notes). Avoid: *hunch*, *idea*, *research note*.

**Thesis**: a note holding a trade idea, written whenever it comes up (watching the news, on the go). Most never become positions. A thesis can be linked to any number of positions, for example when re-entering on the same idea; a position doesn't need one.

**Journal note**: a note about one position, written while the position is open.

**Cost basis**: what a position put in when it was opened and added to, whether paid as a debit or received as a credit. Rolls don't change it. A position's P&L ratio is its P&L divided by its cost basis. Avoid: *opening debit* (wrong for credit trades and scaled-in positions).

**Mention**: a cashtag (`$AAPL`) in a note's text that resolves to a ticker. Mentions link notes and tickers both ways. Only tickers can be mentioned. Avoid: *subject*.

**Feeling**: the trader's emotional state at a fill (opening, adjusting, rolling or closing), picked from a fixed list with an intensity, so it can be compared with results.

**Suggestion**: a finding from self-analytics or a model about a playbook, shown in the weekly review. It never changes the playbook; the user acts on it by hand. See [weekly review](../concepts/weekly-review.md#suggestions). Avoid: *change proposal* (removed, see [ADR 0001](../adr/0001-public-playbooks-without-change-proposals.md)).

**Comparison**: one value checked against another, such as forward factor above the playbook's minimum. The smallest part of a condition. See [rule engine](../concepts/rule-engine.md).

**Condition**: a true/false expression built from comparisons joined with *and*, *or* and *not*, which can be nested.

**Rule**: a named condition with one purpose, such as one of a playbook's entry, sizing or management rules, one of a screener's custom rules, or one of an alert's rules. Avoid: *criteria*, *filter*, *check*.

**Disabled rule**: a rule whose `enabled` flag is off. It stays in its rule set but is skipped during evaluation. Users switch off their own alert rules and screener custom rules; a playbook's rules come from its blocks and can't be switched off per playbook, though a block can ship a rule disabled to park it. See [ADR 0002](../adr/0002-rules-without-severity.md).

**Unknown result**: what a comparison gives when a value couldn't be found, such as after a failed chain fetch. It is neither true nor false, and differs from a value that doesn't exist, such as an earnings date that hasn't been announced. See [rule engine](../concepts/rule-engine.md).

**Rule set**: the rules one owner keeps for one purpose, such as a block's entry rules, a screener's custom rules or an alert's rules. A playbook's rules are those of its blocks. There are no standalone rules outside a rule set.

**Requirement**: a rule read together with the rest of its rule set, all of which must be true. The screener and soft enforcement read rules this way. The feature decides how a rule is read; the rule itself only states a fact.

**Trigger**: a rule read on its own, whose true result makes Chrysos act, such as a management rule raising a notification. Management triggers and alerts read rules this way.

**Management action**: what a management rule says to do when it fires, such as close the position or roll the front expiry. Shown on the notification and used to pre-fill the trade log; Chrysos never places the order. A management rule without one is a plain reminder.

**Custom rule**: a screener's own rule, added to its playbook's entry rules to narrow that screener's results. Never read by soft enforcement or management triggers. Avoid: *add-on*, *extra rule*, *filter*.

**Trade**: a structure's legs on one ticker, either proposed (by selectors, for the screener or fast entry) or filled. A trade has no history; what a user holds and journals over time is a position. "Trade log" and "trade plan" stay as the names of features. Avoid using *trade* for a position.

**Position**: one trade idea held from plan to close, with every execution made on it (open, adjust, roll, close). Its legs open now form a trade. See [journal and trade log](../concepts/journal-and-trade-log.md#trade-log).

**Subject**: what a rule is evaluated against: a ticker, a trade or a position. Each subject contains the smaller ones, so a rule about a ticker also works on a trade or a position on that ticker. See [rule engine](../concepts/rule-engine.md#subjects). Avoid: *target*, *entity*.

**Field**: a named value a rule can read about a ticker, a trade's legs or a position, such as price or days to expiry. Stored by Chrysos, supplied as is by a provider, or simple arithmetic with only one possible definition; anything with a formula of Chrysos's own is an indicator. See [rule engine](../concepts/rule-engine.md#fields).

**Indicator**: a value Chrysos calculates with its own versioned formula, such as forward factor or P/E. Any calculation a rule needs is an indicator. See [analytics](../concepts/analytics.md#indicator-registry).

**Alert**: a user's standing watch: a scope, a cooldown and rules each read as a trigger. When one of its triggers fires, it raises a notification. Avoid: *alert rule*.

**Notification**: one thing the user is told about, raised by an alert, a management trigger, high-importance news, a screener run, a digest or a reminder. Public or private. Avoid: *alert event*.

**Channel**: an optional outside service that public notifications are broadcast to, such as a Discord server. Each deployment chooses which channels it uses, if any. The in-app inbox isn't a channel. Avoid: *notifier*.

**Provider**: an outside service Chrysos reads market data from, such as moomoo, yfinance or the US Treasury. Every value it supplies is stored with the provider's name. See [market data](../concepts/market-data.md#providers). Avoid: *vendor* (the company behind it), *data source*, *feed* (news has feeds).

**Capability**: one kind of market data a provider can supply, such as option chains, quotes or daily bars. Each capability is served by one provider, with no fallback to another, so history never mixes providers within a capability. A capability no provider serves yet is *unwired*, and reads of it are unknown.

**Vendor call**: one request to a vendor's API. Answering one question, such as pricing an expiry's chain, can take several.

**Rate limit**: how many vendor calls a vendor allows in a period, or at once. Each provider declares its vendor's limits, and Chrysos slows itself down to stay within them. See [rate limiting](../concepts/rate-limiting.md). Avoid: *budget* (money or a monthly quota, where the answer is to stop rather than wait).

**Interactive call**: a vendor call someone is waiting for, such as one made to load a page. It may use a whole rate limit.

**Background call**: a vendor call made by a job or script. It leaves part of each rate limit free for interactive calls.

**Market date**: the US trading day a piece of market data belongs to. It runs from 21:00 the evening before to 20:00, in `America/New_York`. History is keyed by market date, not by the time it was fetched. Avoid: *trade date*.

**Regular hours**: the main US trading session, 09:30 to 16:00 `America/New_York`.

**Stock hours**: all the time US stocks trade, 23 hours a day and five days a week, overnight included.

**Option hours**: the time Chrysos treats option prices as live. The same as regular hours.

**Stale quote**: a price too old to be taken as current. Results computed from one are shown with a warning.

**History**: market data Chrysos records and never throws away, such as chain snapshots and daily bars. The source of truth for lookback indicators and backtests. Avoid: *cache* (cached data can be thrown away at any time).

**Chain snapshot**: the complete option chain of one ticker on one market date, captured shortly before the close. Part of history. Avoid: *chain fetch*.

**Chain fetch**: any other read of an option chain, such as a screener's fetch of one expiry or the ticker page loading a chain. Cached for a while, never part of history.

**Daily bar**: one trading day's open, high, low, close and volume for a stock, as traded, with no adjustment for splits or dividends. Part of history. Avoid: *price bar*, *candle*.

**Capture job**: a scheduled job that records history, such as the chain snapshot shortly before the close or the daily bars after it. Only capture jobs and hand-run imports write history; reading data never does.

**Job type**: a kind of background work Chrysos does, defined in code with its schedule, such as the chain snapshot, a screener run or the trigger check.

**Job**: one run of a job type, for one schedule slot. Every job is recorded, including failed and missed ones, so a gap is always visible. Avoid: *job run*, *task*.

**Corporate action**: an event that changes a stock's shares, price history or symbol, such as a dividend, a split or a rename. Adjusted prices are worked out from corporate actions rather than stored.

**Replay**: running Chrysos's normal logic as if it were a past date, for a backtest. During a replay only history recorded up to that moment is visible.
