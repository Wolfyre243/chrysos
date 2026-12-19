# Rate limiting

How Chrysos stays within the limits that outside services put on its calls. It slows itself down before a service has to refuse it, and never tries to get around a limit.

The work is split in two:

- The limiter is shared. One `RateLimiter` keeps its counts in Redis, so `server`, `worker` and scripts spend from the same quota.
- The limits belong to each provider. A provider picks the [kinds of limit](#kinds-of-limit) that describe its vendor and says which endpoint counts against which.

A provider never calls the limiter itself. Its [gateway](market-data.md#the-gateway) does that before every vendor call. See [ADR 0014](../adr/0014-providers-own-how-they-call-their-vendor.md) for why.

## Kinds of limit

| Kind                         | What it allows                                       | Use it when the vendor                                    |
| ---------------------------- | ---------------------------------------------------- | --------------------------------------------------------- |
| `Window(max, per)`           | At most `max` calls in any stretch of `per`          | Says "N calls per T". Most do, and it is the default choice |
| `TokenBucket(capacity, per)` | A burst of `capacity`, refilled evenly over `per`    | Says it uses a token bucket, or gives a rate and a burst size |
| `Concurrency(max, lease)`    | At most `max` calls in progress at once              | Limits open requests or connections instead of counting calls |

### Window

A sliding-window log. Each call that is let through is recorded with its time, and a call is allowed when fewer than `max` were recorded in the last `per`.

This matches moomoo's own rule, which is that the first and the (n+1)th call must be more than 30 seconds apart ([moomoo's Q&A](https://openapi.moomoo.com/moomoo-api-doc/en/qa/quote.html)). Storing every call is cheap here, because the largest limits are around 120 calls.

### Token bucket

A bucket holds up to `capacity` tokens and each call takes one. Tokens come back at `capacity / per`.

Don't use it for a vendor that says "N calls per T". A full bucket lets N calls through at once and then refills while the same period is still running, so almost 2N calls can land in one period. With 10 calls per 30 seconds, 19 get through.

### Concurrency

Each call in progress holds a slot and gives it back when it ends. A slot also expires after `lease`, so a process that crashes can't hold one forever. `lease` must be longer than the slowest call.

A slot lasts for one call. Holding one for longer, such as for a live price subscription, isn't designed yet.

### Adding a kind

A kind is a frozen dataclass plus a branch in the limiter's Lua script. The gateway and existing providers don't change.

## Declaring limits

```python
class MoomooProvider(MarketDataProvider, ChainSource, QuoteSource):
  name = "moomoo"
  limits = {
    "expirations": Window(60, per=timedelta(seconds=30)),
    "option_chain": Window(10, per=timedelta(seconds=30)),
    "snapshot": Window(60, per=timedelta(seconds=30)),
  }
  endpoints = {
    "expirations": ["expirations"],
    "option_chain": ["option_chain"],
    "option_snapshot": ["snapshot"],
    "quote_snapshot": ["snapshot"],
  }
```

- `limits` names each limit. `endpoints` lists the limits each endpoint counts against, and is always written out, even when an endpoint has one limit of its own. Reading the two together shows everything a provider may spend.
- Endpoints that share a quota name the same limit. Here option prices and stock quotes both use moomoo's snapshot call, so they share its 60 calls.
- An endpoint can name several limits, such as one per endpoint and one for the whole account. The call needs room in all of them and counts against all of them, or it counts against none.
- A vendor that publishes no limits, such as yfinance, still gets one. It is a guess on the polite side.

A mismatch stops the process when the class is defined: an endpoint that isn't in `endpoints`, a limit that isn't in `limits`, or a limit nothing uses.

## Claiming a call

```python
decision = await limiter.claim(owner, limits, priority)
```

`claim` checks every limit and, if they all have room, records the call in the same step. It is named for that: asking twice counts twice.

```python
@dataclass(frozen=True)
class Decision:
  allowed: bool
  retry_after: timedelta  # zero when allowed
  claim_id: str  # hands back a Concurrency slot

  def __bool__(self) -> bool:
    return self.allowed
```

- The check and the record are one Lua script, so two processes can't both take the last call.
- Times come from the Redis server's clock, so the processes can't disagree about them.
- `retry_after` is exact for `Window` and `TokenBucket`. For `Concurrency` nobody knows when a call will end, so it is a short interval to look again.
- The limiter never waits. Waiting is the gateway's job.

## Waiting and priority

Every call is interactive or background:

| Priority      | Used by                                                                  | Share of each limit | When there is no room |
| ------------- | ------------------------------------------------------------------------ | ------------------- | --------------------- |
| `INTERACTIVE` | `server` routes, including the ticker page and the journal's entry snapshot | All of it           | Waits up to 5 seconds, then fails with `ProviderFailed`. Fails at once if `retry_after` is already longer than that |
| `BACKGROUND`  | Jobs and scripts, including screeners, capture jobs and the [trigger check](notifications.md#the-trigger-check) | 80%                 | Waits as long as the job's own timeout allows |

The share that background calls leave free is the limit's `reserve`, 0.2 by default. With moomoo's 60 snapshots per 30 seconds, jobs use at most 48. A screener that needs 150 snapshots takes about 90 seconds instead of 60, and a page opened in the middle of it still loads at once.

- Interactive calls can use the whole limit, so the reserve is only idle when nobody is using the app.
- A limit that only jobs use sets `reserve=0`.
- Background calls always get at least one call per limit, however small it is.
- The 5 seconds cover waiting for the limiter, not the vendor's own response time.

Priority is a `ContextVar` that the gateway reads, so it isn't passed through `MarketData`, indicators and rules. The default is `BACKGROUND`, and `server` sets `INTERACTIVE` for every request.

## Penalties

A vendor can refuse a call the limiter allowed: another app is using the same account, a guessed limit was too high, or the vendor changed it. The provider recognises its vendor's refusal and raises `VendorRateLimited(retry_after)`, with `None` when the vendor doesn't say how long to wait. The gateway then:

1. blocks every limit the endpoint counts against, since a refusal rarely says which one was hit. The block lasts `retry_after`, or one `per` without it (one second for `Concurrency`);
2. logs the call with the status `rate_limited`;
3. raises `ProviderFailed`.

Other calls wait out the block like any full limit.

A `rate_limited` row in [ProviderCallLog](market-data.md#providercalllog) means a declared limit is wrong or shared with something outside Chrysos, so it is worth looking into.

### No margin for network delay

The limiter counts a call when it lets it through, and the vendor counts it when it arrives. If one call is slow to arrive and a later one is fast, the vendor can see them closer together than Chrysos did and refuse the later one.

Chrysos accepts this for now and relies on penalties. If `rate_limited` rows appear on a limit that nothing else uses, the fix to try first is a margin: treat every window as one second longer than `per`. For moomoo that costs about 3% of throughput.

## State in Redis

| Key                                | Holds                                                        |
| ---------------------------------- | ------------------------------------------------------------ |
| `rl:{provider}:{limit}`            | `Window`: the time of each recorded call. `TokenBucket`: the tokens left and when they were counted. `Concurrency`: each slot in use and when its lease ends |
| `rl:{provider}:{limit}:blocked_until` | When a penalty ends                                       |

- None of these keys expire. Redis only evicts keys that do (see [caching](market-data.md#caching)), so it can't drop a count to make room for a cached chain. There are two keys per limit at most, and old entries are removed on each claim.
- A Redis restart empties the counts, so the vendor may see up to twice a limit once. A penalty covers that case.

## What the limiter doesn't cover

- Budgets. The monthly [LLM budget](news-and-digests.md#llm-budget) and moomoo's quota of historical symbols per 30 days are spent over weeks, so the right answer is to refuse, not to wait. Each is checked by the feature that spends it.
- Requests to Chrysos itself. It has a few known users and isn't exposed publicly.

Only market data providers use the limiter in Phase 0. News, LLM and channel calls join them in Phase 1 ([ADR 0014](../adr/0014-providers-own-how-they-call-their-vendor.md)).

> Open: see [OQ-012](../open-questions.md#oq-012)

## Testing

Tests run the real Lua script on [`fakeredis`](https://fakeredis.readthedocs.io/) (with its `lua` extra), built by `ProviderInfra.in_memory()`. A limiter that allowed everything would hide the bug that matters most, a job that spends more than its quota. Tests use windows of a fraction of a second.

## Data model

None. Counts live in Redis, and calls are recorded in [ProviderCallLog](market-data.md#providercalllog).

## Related

- [Market data](market-data.md#providers) for providers, the gateway and caching
- [Screener](screener.md#pipeline) for how it needs fewer calls in the first place
- [ADR 0014](../adr/0014-providers-own-how-they-call-their-vendor.md) for why providers own their limits
