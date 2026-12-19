# 0014: Providers own how they call their vendor

- Status: accepted
- Date: 2026-12-19

## Context

`ChainSource` used to have `contracts(symbol, expiry)`, which listed an expiry's contracts, and `chain(contracts)`, which priced them. `MarketData` called both, cached each for a different time and applied every provider's rate limits, while providers stayed stateless.

That split was moomoo's API showing through. moomoo lists contracts and prices them in two calls with different quotas, but yfinance returns a priced chain in one call, and would have had to download it twice to fit. Vendors also limit calls in different ways: most count calls over a period, while IBKR limits how many contracts can be watched at once. `MarketData` can't hold that knowledge for every vendor without changing each time one is added.

A full chain row also needs values that aren't about the option: the underlying's price, its dividend yield and the Treasury rate. moomoo's option snapshot has none of them, and the rate always comes from another provider, so no `ChainSource` can return a full row alone.

## Decision

- A capability asks a vendor-neutral question and the provider decides how to answer it. `ChainSource` is `expirations(symbol)` and `chain(symbol, expiry)`, which returns every contract of one expiry, priced. Batching, the number of calls and their order stay inside the provider.
- A provider declares its vendor's limits: `limits` names each limit, and `endpoints` maps every endpoint to the limits it counts against. The mapping is always written out, even when an endpoint has one limit of its own.
- The mechanism is shared. One `RateLimiter` in Redis offers the kinds of limit (`Window`, `TokenBucket`, `Concurrency`), and each provider picks the kinds that describe its vendor. `server`, `worker` and scripts spend from the same counts.
- Every vendor call goes through the provider's `ProviderGateway`, which waits for the limiter, runs the blocking SDK call in a thread, writes the `ProviderCallLog` row and turns errors into `ProviderFailed`. Provider code reaches it through the `@vendor_call(endpoint)` decorator. A class whose endpoints and limits don't match up fails when it is defined.
- Caching has two layers. `MarketData` caches vendor-neutral answers under Chrysos's own freshness rules. A provider caches only what helps it make fewer calls, such as moomoo's contract codes, under its own `p:{name}:` prefix.
- A provider returns only what its vendor supplies. `MarketData` builds the full `ChainRow` from `ChainSource`, `QuoteSource` and the recorded rate curve, so providers never know about each other. If the underlying's quote or the rate can't be read, those values are empty and the chain is still returned.
- `ProviderInfra` (Redis, the limiter and the call log) is built once per process at startup and passed to each provider. Nothing is global.
- Calls are interactive or background. Background calls leave a share of each limit free, so a screener can't make a page wait.
- Only market data providers work this way in Phase 0. News, LLM and channel adapters join them in Phase 1, when the code that builds the gateway moves out of `MarketDataProvider` into a base class for every adapter. Budgets, such as the LLM's monthly cap, stay separate. The details are in [OQ-012](../open-questions.md#oq-012).

[Market data](../concepts/market-data.md#providers) describes providers and the gateway, and [rate limiting](../concepts/rate-limiting.md) describes the limiter.

## Consequences

- Adding a vendor with a new API shape changes one provider class. A vendor with a new kind of limit also adds one kind to the limiter. `MarketData` and its callers don't change.
- A chain costs one more read, for the underlying's quote, which is usually cached.
- A partial chain can't be requested, because the interface only takes a whole expiry.
- Callers can't see what a read costs. Anything that plans around quotas, such as the screener, has to do less work rather than count calls.
- A provider is no longer stateless, but its state is in Redis and can be thrown away.
- Nothing stops provider code from using its SDK client outside a `@vendor_call` method. Review has to catch it.

## Considered options

- Keep the split in `ChainSource` and let `MarketData` batch, cache and limit: one place for all of it, but shaped by one vendor.
- Let each provider build its own limiter and log: the most freedom, but every provider would repeat the Redis code, and an in-memory limiter would let `server` and `worker` spend the quota twice.
- A token bucket as the only kind of limit: the usual choice, but a bucket set to a vendor's "N calls per T" lets through almost 2N calls in one period, and one set safely gives up about half the throughput. It stays available for vendors that use one.
- Let each provider fetch the rest of a chain row itself: moomoo could look up the underlying, but not the rate, and it would tie the chain to one provider's quotes.
- Put the shared cache on the gateway: fewer objects, but the gateway would then do two unrelated jobs.
- Call `self.gateway.call(endpoint, fn, ...)` directly: no decorator to learn, but the endpoint name is repeated at every call site and passing functions around is harder to follow.
- A queue that serves waiting calls in order of priority: fairer, but it has to track waiters and clean up after crashed ones, which is too much for a few users.
