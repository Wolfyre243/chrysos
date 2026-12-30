# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

Chrysos is mostly design docs plus the start of a backend and a client. `server/` holds a FastAPI app with settings, logging, error handling, Postgres and Redis connections, Alembic migrations (no tables yet), health routes (`GET /api/health` and `/api/health/ready`) and an arq worker with one example job, `ping`, with tests and CI. `compose.yaml` runs Postgres, Redis, the migrations, the server, the worker and the client, whose image serves the built files with Caddy and proxies `/api` to the server. `client/` holds the client's shell: a single-page app (ADR 0018) with light and dark themes, a Redux store, an error screen, a not-found page and a home page that shows whether the server, Postgres and Redis are reachable. It can be installed, opens offline through a service worker, and asks before reloading into a new version. The design is the source of truth for what gets built:

- `docs/README.md`: index of all docs
- `docs/concepts/`: what Chrysos does and how each part works (playbooks, rule engine, screener, journal, news, alerts, review, …), each ending with a "Data model" section listing the entities it owns; start with the "Overview" section of the root `README.md`
- `docs/guides/`: short how-to tutorials for housekeeping tasks
- `docs/references/`: lookup material, including `data-model.md` (table conventions, index of entities and their relationships) and `GLOSSARY.md`
- `docs/architecture.md`: stack, deployment and external dependencies (adapters, providers, news feeds)
- `docs/roadmap.md`: phase scope (Phase 0 MVP, Phase 1, later)
- `docs/diagrams/*.drawio`: design diagrams
- `spec/`: what to build next, one file per piece of work (see [Specs](#specs))

The docs cross-reference each other. When a change touches behaviour, the data model and the architecture, update all affected docs so they stay consistent (e.g. a new entity goes in the "Data model" section of the concept page that owns it and in the index and relationships diagram in `references/data-model.md`, and any new adapter or provider should appear in `architecture.md`). Add new docs to `docs/README.md`. Check `roadmap.md` before building something, so Phase 1 or later work isn't pulled into the MVP.

Prototype calculators and indicators are built first in the sibling repo `chrysos-lab` (Python, uv, yfinance), as plain typed modules kept apart from data fetching and UI, before they move into Chrysos as analytics plugins.

## Commands

Postgres and Redis, run from anywhere in the repo:

```bash
docker compose up -d --wait postgres redis
```

The whole stack in containers, built from `server/Dockerfile` and `client/Dockerfile`, at http://localhost:8080. Stop the native worker first, since both take jobs from the same queue:

```bash
docker compose up -d --build --wait
```

Backend, run from `server/` (Python via uv):

```bash
uv sync                # install Python 3.13 and deps, including the dev group
uv run alembic upgrade head  # apply migrations; the server never does
uv run alembic revision --autogenerate -m "add ticker"  # after a model change
uv run alembic check   # fail if a model changed without a migration
uv run fastapi dev --port 5175  # dev server with reload, API docs at /api/docs
uv run python -m app.modules.jobs.worker  # worker; stop it with Ctrl+C
uv run python -m app.modules.jobs.worker --check  # exits with 0 if a running worker is healthy
uv run watchfiles --sigint-timeout 10 app.modules.jobs.worker.start app  # worker with reload; on Windows a reload kills the job in progress, which reruns later
uv run ruff format .   # format
uv run ruff check .    # lint
uv run pyright         # type check
uv run pytest          # all tests; needs Postgres and Redis up
```

Client, run from `client/` (TypeScript via pnpm):

```bash
pnpm install           # install deps
pnpm dev               # dev server with reload, on port 5173; proxies /api to port 5175
pnpm typecheck         # generate route types, then type check
pnpm test              # all tests
pnpm build             # static files in build/client
pnpm exec prettier --write .  # format
```

CI (`.github/workflows/ci.yml`) runs the backend checks and builds the images on every pull request and on pushes to `main`. Settings come from `.env` at the repo root; copy `.env.example` and fill in the blanks. Containers get only the variables that `x-server` in `compose.yaml` names, so add new ones there too.

Code style is set in `server/ruff.toml` and `client/.prettierrc`: 80-column lines, 2-space indents and double quotes, except single quotes in JSX attributes.

`server/.claude/skills/fastapi` (and its `.agents/skills` twin) is a symlink into `.venv`, managed by Library Skills, so it is broken until `uv sync` has run. Repair managed skill links with `uvx library-skills --claude` rather than editing them by hand.

## Server layout

All server and worker code is in `server/app/`; [spec 01](spec/01-foundations.md#repository-layout) has the full tree.

- `modules/<feature>/`: a feature's own routes, service, models and schemas, whichever it needs. Copy `modules/health/`. Routes and job handlers stay thin and call the service. Mount a feature's routes in `router.py`, which puts everything under `/api`.
- `common/`, `config/`, `db/` and `lib/`: shared code. `modules` may import these; they never import `modules`. One module uses another through its service.
- Code used by one module stays in it until a second one needs it.
- Tables subclass `Table` (`db/base.py`) in their module's `models.py`, which Alembic finds by itself. Every migration must run in both directions.
- Only `modules/jobs/queue.py` and `worker.py` may import arq, which Ruff enforces. Other code queues work with `enqueue` from `queue.py`.
- Routes take `SessionDep` and `RedisDep`. Services commit; a session that ends without a commit is rolled back.
- `tests/` mirrors `app/`. Tests send HTTP requests to the app with its lifespan running, through the `client` fixture, which rolls back Postgres and flushes Redis afterwards. They use real Postgres and Redis, in databases of their own (`TEST_DATABASE_URL`, `TEST_REDIS_URL`). Worker tests queue a job with `enqueue`, call `run_worker(settings, burst=True)`, which returns once the queue is empty, and check the result; the `redis` fixture flushes the queue afterwards, and anything a job commits to Postgres is the test's to delete. Use `running(app)` from `tests/serving.py`, which undoes nothing, for a test that runs without one of them. Use `serve(app)` from `tests/serving.py` only to check logs; the one test of startup logs runs uvicorn as a subprocess.

## Client layout

All client code is in `client/src/`, imported as `@/`.

- `features/<feature>/`: a feature's `components/`, `state/` and `<feature>.dto.ts` (request and response types). Copy `features/health/`. Route modules in `app/routes/` stay thin and render feature components.
- RTK Query is the only way to fetch server data; never use route loaders for it. `state/api-slice.ts` holds the one `createApi` call. Each feature adds its endpoints with `apiSlice.injectEndpoints` in `state/<feature>-api-slice.ts` and exports the hooks from there.
- Hooks and response types are written by hand, never generated. When a server response changes, update the matching `<feature>.dto.ts` in the same change.
- The service worker is generated by the `buildEnd` hook in `react-router.config.ts`, so only `pnpm build` has one. It must never cache or answer `/api`, and a new version must never reload the page unless the user accepts (`features/app-update/`).
- Read a failed request with `getErrorBody` (`lib/api-error.ts`), which returns the server's `{code, message, details}`, or `null` if the server was never reached.

## What Chrysos is

A self-hosted personal command center for stocks and options trading, for a small number of users created from a CLI script. It records trades and never places orders. Everything revolves around playbooks: one strategy definition drives the screener, soft enforcement, management alerts and the weekly review.

## Planned stack

- Frontend: TypeScript (pnpm), React Router (framework mode, `ssr: false`), shadcn/ui, Redux Toolkit with RTK Query, TradingView `lightweight-charts`.
- Backend: Python (uv), FastAPI, SQLModel, Alembic migrations, PostgreSQL. Redis for disposable state only: cache, rate limiter, latest screener results and the arq job queue. Market history (chain snapshots, daily bars) as Parquet files queried with DuckDB.
- Docker Compose services: `postgres`, `redis`, `server`, `worker`, `client`, `opend`. During development OpenD runs natively on Windows.
- Market data: moomoo OpenAPI via OpenD long term; Phase 0 uses yfinance as the `MarketDataProvider` while OpenD is evaluated. LLM is OpenAI. Notifications are Postgres rows read by the in-app inbox; optional channels (Discord first) also broadcast the public ones, fire-and-forget.

## Core design ideas (read before designing or implementing anything)

- **Adapters for every external dependency**: `MarketDataProvider`, `BrokerProvider` (read-only, interface only), `NewsSource`, `LLMProvider`, `Channel`. Providers must stay swappable. Market data capabilities are wired to providers in the typed `Sources` dataclass in `providers.py` (code, never config; `None` means unwired). Capabilities ask vendor-neutral questions; each provider owns how it calls its vendor (batching, limits, its own `p:{name}:` cache) and makes every vendor call through a `@vendor_call` method and its gateway (ADR 0014). Connection details and secrets come from `.env` through one `SystemSettings` class, read only at startup (`docs/concepts/system-settings.md`). Reads fail with `CapabilityUnwired`, `ProviderFailed` or `NotRecorded`, all unknown to the rule engine.
- **Analytics registry**: every indicator is a code plugin declaring `id`, `version`, `requires`, `args_schema`, `output_type` (scalar/per_strike_series/term_curve, with named scalars for rules when not scalar). Registering one makes it available on the ticker page, in entry snapshots and in rules with no other changes. Any formula Chrysos owns is an indicator; a provider-supplied value is a field. Bump `version` whenever a formula changes; rules never pin it, and stored values are only compared within one version. Indicators have no scope, and their args only change by addition: renaming, removing or retyping one ships as a new id (ADR 0016).
- **One rule engine**: one JSON rule format and one evaluator serve the screener, soft enforcement, management triggers and alerts. A rule is `key`, `label`, `enabled` and a `condition`: a tree of Drizzle-style `op` nodes (`gt`, `between`, `in_array`, `is_null`, `and`/`or`/`not`, …) over operands that are bare literals or `kind` objects (`param`, `field`, `leg`, `indicator`). Rules are written and stored as JSON only, live only in rule sets, and stay comparisons (any calculation is an indicator). Results are true, false or unknown, with SQL NULL logic; the feature reads a rule set as requirements (all must pass) or as triggers (each fires on its own). Rules are evaluated against a subject (`TickerSubject`, `TradeSubject` or `PositionSubject`, each wrapping the smaller one); "trade" means only a structure's legs on one ticker, and what a user holds over time is a position. `evaluate` reads values lazily through `MarketData`, after one batched `quotes(symbols)` call, and returns the outcome plus the operands it read; every unknown operand carries an `AppError`. A position whose legs stop matching its structure is broken, never reformed (ADR 0017). `docs/concepts/rule-engine.md` and ADRs 0002 to 0008 and 0015 to 0017 are the source of truth.
- **Errors**: every error Chrysos raises subclasses `AppError` (`app/common/errors.py`), with a stable snake_case `code`, a message, `details` and an `http_status`. API responses and stored copies use its `{code, message, details}` shape; each area defines its own subclasses.
- **Composable playbooks**: a playbook is one _structure_ (what is traded: slots, legs, P&L maths, rolls, e.g. calendar, vertical, iron condor), exactly one _edge_ (why: rules, selectors and params, e.g. `forward_factor`, `earnings_iv_crush`), any number of _add-ons_ (cross-cutting rule packs such as liquidity or sizing) and its param values. Nothing else: no rule overrides, user rules or checklist. Structures are Python classes (`@computes` methods build `exposes`, `@action` methods build `actions`); edges, add-ons and presets are JSON files with a generated JSON Schema, checked at startup and by a lock-file test. Only the edge picks legs, with one `{id, args}` selector per slot; add-ons only add rules. Structures declare expiry, strike and option-type slots that legs point at, and rules name the least specific slot they need (`{ "kind": "expiry", "id": "front" }`) and read params (`{ "kind": "param", "id": "ff_min" }`) instead of hardcoding DTEs and thresholds. Param names are unique across all blocks. See `docs/concepts/playbooks.md` and ADR 0008.
- **Playbook versioning**: each released block version is one immutable `BlockVersion` row written at startup. A `PlaybookVersion` points at the block versions of its structure, edge and add-ons and holds only the param values the user set; nothing is copied from blocks and the diff is computed. Every save applies immediately as one version; an unreferenced latest version is amended in place; the current version is the highest `number`. Block updates from deploys auto-apply as one `block_update` version per playbook, screeners always run the current version, and startup refuses updates that would break a playbook. There are no change proposals: self-analytics and model findings are `PlaybookSuggestion`s the user acts on by hand. Each position records the version it was entered under (and is managed under it until close). Violations and trigger states point at a rule by `block_version_id` + `rule_key`. See ADRs 0001 and 0009.
- **Soft enforcement**: rule violations are always recorded; the per-user toggle only controls UI warnings.
- **Record data before it is needed**: entry snapshots from the first trade (Phase 0); end-of-day chain snapshots and daily bars from the start of Phase 1, once OpenD is integrated. They feed IV rank, backtesting and self-analytics.
- **Zero budget**: respect provider quotas with a shared rate limiter (spread work out, never evade limits; `docs/concepts/rate-limiting.md`); the screener is two-stage (cheap filter on the whole universe, chain fetches only for survivors). LLM spend is capped near USD 5/month with a budget guard; the LLM never reads raw articles, only headline + lead, and summaries are cached and shared across users.
- **Notifications**: a `Notification` is one thing a user is told about, raised by alerts, management triggers, screeners, news, digests and reminders. An `Alert` is a user's standing watch and one source of notifications. One `trigger_check` job evaluates alerts and management rules. ADR 0005 says when triggers fire and re-arm.
- **Jobs**: background work is job types in code plus one `Job` row per run in Postgres. One dispatcher (arq's only cron job) creates due jobs and handles catch-up, retries and lost jobs. Import arq only in `app/modules/jobs/worker.py` and `app/modules/jobs/queue.py`; handlers must be safe to run twice; nothing private goes in a `Job`. See `docs/concepts/scheduling-and-time.md` and ADR 0013.
- **Screeners**: every 15 minutes inside their window, latest results only in Redis (ADR 0012), with a warning on stale quotes.
- **Time**: store UTC; market-session logic runs in `America/New_York`; user schedules use each user's timezone. Stocks trade 23/5 and options only in regular hours; every session time is a constant in `app/common/market_hours.py`. A market date starts at 21:00 ET the evening before.
- **Data ownership**: notes, journals, positions, reviews and suggestions, research files, alerts, private notifications and digests are private per user; watchlists and playbooks are public or private (a public playbook is edited only by its owner, and trades on it stay private); a screener follows its playbook's visibility, with at most one public screener per public playbook; market data, chain snapshots, news, summaries and public notifications are shared. Never send anything private to a channel.

## Agent skills

### Specs

Specs are Markdown files in `spec/`, never GitHub issues, each written on its own `spec/<NN>-<slug>` branch from `main`. Read `docs/agents/specs.md` before writing one, turning one into tickets or implementing one.

### Issue tracker

Issues and tickets live in GitHub Issues for Wolfyre243/chrysos (gh CLI). Every issue gets an Effort (Fibonacci points, 1 point = 1 human hour) and a Priority when it is created. See `docs/agents/issue-tracker.md`.

### Triage labels

Default five-role vocabulary: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `docs/references/GLOSSARY.md` plus `docs/adr/`. See `docs/agents/domain.md`.

### Open questions

Open questions live inside `docs/open-questions.md`. See `docs/agents/questions.md` on how to manage them.
