# 01: Foundations

- Status: ready-for-agent
- Date: 2026-12-25
- Roadmap: groundwork for [Phase 0](../docs/roadmap.md#phase-0-mvp)

## Problem Statement

Chrysos has a detailed design and almost no code: one FastAPI file with a single route. Before any feature can be built, someone has to decide where code goes, how the server reaches Postgres and Redis, how migrations and background jobs run, how the client talks to the API, and how any of it is tested. If each feature settles these for itself, the first few will disagree and later ones will have no clear example to copy.

## Solution

Set up the monorepo once, with a server, a worker, a client, a database with migrations, and a Docker Compose stack that runs them together. Each part does almost nothing, but does it the way every later feature will. A developer can clone the repo, follow the README, and see a page in the browser that reports whether the server, Postgres and Redis are reachable. CI runs the same server checks as the developer's machine.

No trading feature is included. The page and the worker's one job exist to prove the wiring.

## User Stories

### Getting started

1. As a developer, I want to get from a fresh clone to a running app by following a short README section, so that setup needs no guesswork.
2. As a developer, I want one `.env.example` listing every variable, so that I know what to fill in.
3. As a developer, I want non-secret settings to have working defaults, so that I only fill in secrets.
4. As a developer, I want startup to fail with a message naming the missing setting, so that I don't debug a connection error instead.
5. As a developer on Windows, I want the server, worker and client to run natively with reload while Postgres and Redis run in Docker, so that edits show up quickly.
6. As a developer, I want line endings and editor settings fixed by the repo, so that Windows and Linux checkouts produce the same files.

### Server

7. As a developer, I want all server code in one package with a stated layout, so that I know where a new feature goes.
8. As a developer, I want each feature to own its routes, service and models, so that related code stays together.
9. As a developer, I want settings read once at startup and passed in, so that tests can build services with plain values.
10. As a developer, I want a database session supplied to routes as a dependency, so that every route handles sessions the same way.
11. As an operator, I want a liveness route that touches nothing else, so that a database outage doesn't get the server restarted.
12. As an operator, I want a readiness route that checks Postgres and Redis, so that I can see which one is down.
13. As a client developer, I want every error in one shape, so that the client handles errors in one place.
14. As an operator, I want unexpected errors logged in full but returned without internals, so that responses leak nothing.
15. As an operator, I want server and worker logs in one format, so that I can read them side by side.

### Database and migrations

16. As a developer, I want migrations generated from the models, so that I don't write routine schema changes by hand.
17. As a developer, I want constraints named by a fixed convention, so that later migrations can refer to them.
18. As a developer, I want a check that fails when a model changed without a migration, so that the omission is caught before merge.
19. As a developer, I want every migration to be reversible, so that I can switch branches without rebuilding my database.
20. As an operator, I want migrations applied before the server and worker start, so that neither runs against an old schema.

### Worker

21. As a developer, I want the worker to share the server's package, settings and database code, so that a job can call the same service as a route.
22. As a developer, I want one small example job, so that I can see how a job is enqueued, run and tested.
23. As a developer, I want arq confined to two modules by a lint rule, so that it stays replaceable as ADR 0013 requires.
24. As an operator, I want the worker to report its own health, so that a stuck worker is visible.
25. As an operator, I want the worker to finish or give back its current job when stopped, so that a deploy loses no work.

### Client

26. As a user, I want to open Chrysos in a browser and see whether it is working, so that I know a problem is on the server's side.
27. As a user, I want to install Chrysos on my phone or desktop, so that it opens like an app.
28. As a user, I want the app to say it can't reach the server when I am offline, so that I never mistake old data for current data.
29. As a user, I want to be asked before a new version reloads the page, so that I don't lose a note I am writing.
30. As a user, I want light and dark themes that follow my system, so that the app is comfortable to read.
31. As a client developer, I want typed API hooks written the same way in every feature, so that a new page has a clear example to copy.
32. As a client developer, I want each feature to keep its response types in one file, so that there is one place to change when the server's response changes.
33. As a client developer, I want the dev server to proxy API calls, so that development and production use the same relative URLs.

### Deployment

34. As an operator, I want the whole stack to start with one Compose command, so that self-hosting is simple.
35. As an operator, I want services to start in dependency order, so that the first boot succeeds without retries by hand.
36. As an operator, I want Postgres data to survive recreating the containers, so that an upgrade loses nothing.
37. As an operator, I want ports bound to the local machine only, so that nothing is exposed publicly.
38. As an operator, I want the client and API on one origin, so that session cookies work without cross-origin rules.

### Working in the repo

39. As a developer, I want type checking for both languages, and formatting and linting for the server, so that reviews are about behaviour.
40. As a developer, I want the server's CI to run the same commands I run locally, so that a local pass means a CI pass.
41. As a coding agent, I want the commands, layout and conventions in `CLAUDE.md`, so that I follow them without rediscovering them.

## Implementation Decisions

### Repository layout

The spec format normally avoids paths. The layout is what this spec decides, so it is given here.

```text
spec/                  specs, one file each
docs/
server/
  app/                 all server and worker code
    main.py            FastAPI app and lifespan
    router.py          mounts every module's routes under /api
    common/            Chrysos's own shared code: AppError, logging
    config/            SystemSettings
    db/                engine, session, table base
    lib/               thin wrappers around outside libraries: Redis client
    modules/           one folder per feature
      health/          the example feature: routes and service
      jobs/            queue.py, worker.py
  migrations/          Alembic revisions
  scripts/             one-off scripts, when there are any
  tests/               mirrors app/
  alembic.ini
  Dockerfile
  pyproject.toml
  uv.lock
client/
  src/
    app/               root, route list and route modules
    components/        shared UI, with shadcn/ui in ui/
    features/          one folder per feature: components, API slice, types
    state/             store and the root API slice
compose.yaml
.env.example
```

- A feature is a folder in `modules` holding its own routes, service, models and schemas, whichever it needs. Routes and job handlers stay thin and call the service.
- Imports point one way: `modules` may import `common`, `config`, `db` and `lib`, and those never import `modules`. One module uses another through its service, never its routes.
- Code used by a single module stays in that module. It moves to `common` or `lib` when a second one needs it.
- This replaces the paths in the docs, which mix `server/jobs/`, `chrysos/errors.py` and `server/chrysos/playbooks/`. Features move under `app/modules/` (`rules`, `playbooks`, `jobs`), and shared code such as `errors.py` and `market_hours.py` under `app/common/`.
- The two halves keep their own tools (uv, pnpm). There is no root-level build tool or task runner.

### Server

- Python 3.13. The current floor of 3.10 is past end of life, and current SQLModel and pydantic-settings need 3.11 or later.
- Routes, services and jobs are async. The database driver is asyncpg, for the app and Alembic alike. Async psycopg was ruled out because it doesn't work with the default event loop on Windows, where development happens.
- `SystemSettings` follows [system settings](../docs/concepts/system-settings.md). This spec adds only `DATABASE_URL`, `REDIS_URL` and a log level. Each later variable arrives with the code that uses it.
- The lifespan builds the engine and Redis client, puts them on `app.state`, and closes them on shutdown. `MarketData`, `Sources` and `ProviderInfra` are not built here.
- `AppError` follows the [rule engine doc](../docs/concepts/rule-engine.md#why-an-operand-is-unknown). Handlers turn every failure into `{code, message, details}`: `AppError` with its own status, request validation as `validation_failed` (422), errors the framework raises with their own status (`not_found` for an unknown route, `method_not_allowed`, otherwise `http_error`), and anything else as `internal_error` (500) with the traceback only in the log.
- Logs are plain text lines on stdout in one format for server, worker and libraries. Secrets are never logged.

### API

- Every route sits under `/api`. There is no version prefix, since the only client ships with the server.

| Route | Success | Failure |
| --- | --- | --- |
| `GET /api/health` | 200 `{"status": "ok"}`, touching no dependency | none |
| `GET /api/health/ready` | 200 `{"status": "ok"}` when Postgres and Redis both answer | 503 `not_ready`, with `details` marking each dependency `ok` or `failed` |

- Each dependency check has a short timeout, so readiness answers even when one hangs. `details` never carries connection strings or driver messages.
- The current `GET /` healthcheck is removed.

### Database and migrations

- The table base sets a constraint naming convention and supplies `created_at` and `updated_at` as `timestamptz` in UTC, matching the [table conventions](../docs/references/data-model.md#conventions).
- Alembic's environment imports every `models.py` under `modules`, found by pattern, so autogenerate can't miss a new feature's tables.
- The first revision is empty. It proves the pipeline; the first real tables come with the feature that owns them.
- Migrations are applied by an explicit command, never by the server on startup, because the server and worker would race. In Compose, a one-shot `migrate` service runs it.

### Worker

- The worker runs from the server's package and image with a different command.
- arq is pinned to 0.28 and imported only in the two modules named in [ADR 0013](../docs/adr/0013-one-dispatcher-with-jobs-in-postgres.md), enforced by a Ruff banned-import rule. arq 0.28 requires a `redis` client below version 6, so the whole server uses that version.
- The worker builds its services at startup the way the server does, and has one job, `ping`, which checks Postgres and returns `pong`.
- `ping` is the only arq function outside the job type registry. It is removed when the dispatcher spec adds the first real job type.
- No cron job is registered. ADR 0013 allows exactly one, the dispatcher.
- arq keeps results only for `ping`, so a test can read them. The `keep_result=0` rule applies to real job types.
- Health uses arq's built-in health check.

### Client

- React Router in framework mode with `ssr: false`: a single-page app built to static files. Chrysos is private, sits behind a login and shows live data, so server rendering brings neither search ranking nor a useful first paint, and would add a Node process that forwards session cookies.
- RTK Query is the only way the client fetches server data. Route loaders are not used for it, so there is one cache and one place for errors. Redux slices hold client-only state.
- API hooks are written by hand. There is one root API slice, and each feature adds its endpoints to it with `injectEndpoints` in `state/<feature>-api-slice.ts`, with the request and response types in `<feature>.dto.ts`. Nothing checks those types against the server, so a change to a response updates both sides in the same pull request. Generating the hooks from the OpenAPI schema was ruled out: it adds a command, a committed generated file and a CI check to keep up.
- shadcn/ui on Tailwind CSS, with light and dark themes following the system.
- TypeScript in strict mode.
- The home page shows the readiness result: working, a named dependency down, or server unreachable. A root error boundary and a not-found page complete the shell.

### PWA

- The app has a manifest and icons and can be installed.
- The service worker caches only the app's own static files. It never caches or answers `/api`, since stale quotes and private data must not be served from a cache.
- A new version waits until the user accepts a prompt to reload.
- Browsers allow service workers only over HTTPS or on `localhost`. Installing from another device through Tailscale therefore needs HTTPS, which `tailscale serve` can provide. The README says so.

### Docker Compose

| Service | Role | Starts after |
| --- | --- | --- |
| `postgres` | Data in a named volume | |
| `redis` | No persistence, with a memory cap | |
| `migrate` | Applies migrations, then exits | `postgres` healthy |
| `server` | FastAPI | `migrate` succeeded, `redis` healthy |
| `worker` | arq | `migrate` succeeded, `redis` healthy |
| `client` | Caddy, serving the static files and proxying `/api` to `server` | `server` healthy |

- One Compose file. Daily development starts only `postgres` and `redis` from it and runs the rest natively.
- `client` is the entry point. `postgres` and `redis` also publish ports for native development. All published ports bind to `127.0.0.1`.
- Compose reads the same `.env` but sets the database and Redis hosts itself, since containers reach them by service name. The Postgres password is a separate variable that only Compose reads.
- Images are multi-stage, run as a non-root user and install from the lock files. Image versions are pinned, and CI uses the same Postgres and Redis versions.
- Caddy sends unknown paths to `index.html`, except under `/api`, and tells browsers to revalidate `index.html` and the service worker.
- `opend` and the history folder mount are left out until Phase 1 needs them.

### Checks and CI

- Server: Ruff (format and lint), Pyright, pytest, and Alembic's check for a missing migration.
- Client: type check and build, run locally.
- GitHub Actions runs the server checks on every pull request and on pushes to `main`, and builds the images without publishing them.

### Docs to update

`CLAUDE.md` (repository state, commands), the root `README.md` (getting started), `docs/architecture.md` (deployment, client mode, Caddy, `migrate`), `docs/concepts/system-settings.md` (new variables, Compose overrides), and the code paths in `CLAUDE.md`, `scheduling-and-time.md`, `rule-engine.md` and `playbooks.md`. The single-page app decision gets an ADR.

## Testing Decisions

A good test here goes in where a real caller does and checks what that caller can observe. It doesn't check which functions ran, and it doesn't mock Postgres or Redis. A refactor that keeps behaviour should break no test.

There are two seams:

1. **Server: HTTP.** Tests send requests to the app, with its lifespan running, against real Postgres and Redis.
2. **Worker: the queue.** Tests enqueue a job through the queue module, run the worker until the queue is empty, and check the result.

What is covered:

- Liveness succeeds, including when Postgres and Redis are unreachable.
- Readiness succeeds when both answer, and returns 503 naming the right one when either doesn't.
- Validation errors, unknown routes and unexpected exceptions all have the shared error shape, and an unexpected exception's message isn't in the response. Test-only routes provide the failures.
- `ping` goes through the queue and returns `pong`.
- Migrations run from an empty database to the latest and back, there is one head, and the models match.

Test setup, which later features reuse:

- Tests use their own database and Redis database number, never the development ones, and refuse to start if pointed at those.
- The schema is built by running the migrations, so every test run exercises them.
- Each HTTP test's writes are rolled back. Worker tests commit for real, so they clean up after themselves.

The client has no automated tests yet, only type check and build. The home page, installing the app, the update prompt and the full Compose stack are checked by hand using the list below. Client tests are to be decided in the first spec that gives the client real behaviour.

There is no prior art: these are the repo's first tests.

### Manual checks

- From a fresh clone, following only the README, the full stack starts and the home page reports that everything works.
- Stopping `redis` makes the home page name it. Stopping `server` makes the page say the server is unreachable.
- The app installs from Chrome. When offline it opens, and says it can't reach the server.
- After a rebuild, an open tab offers to reload and doesn't reload by itself.
- Recreating the containers keeps the Postgres data.

## Out of Scope

- Users, login and sessions
- The dispatcher, the `Job` table, job types, schedules, retries and catch-up (next spec for the worker)
- Any domain table, `MarketData`, providers, the gateway, the rate limiter and caching
- The history store and DuckDB, OpenD, LLM, news and Discord
- The rule engine, playbooks, analytics and charts, including `lightweight-charts`
- Client tests, browser end-to-end tests, and a CI run of the full Compose stack
- Formatting and linting the client, and running its type check and build in CI
- Publishing images, automatic deployment, backups and monitoring

## Further Notes

### Suggested order of work

A starting point for `/to-tickets`:

| # | Slice | Blocked by |
| --- | --- | --- |
| 1 | Server package, settings, logging, error shape and liveness route, with tests, repo-wide editor and Git settings, and server CI | |
| 2 | Compose `postgres` and `redis`, database session, Alembic with the empty revision, readiness route | 1 |
| 3 | Worker with `ping`, its test, and the arq import rule | 2 |
| 4 | Client with theme, store, API hooks and the home page | 2 |
| 5 | PWA: manifest, service worker, update prompt | 4 |
| 6 | Images for server, worker and client, and the full Compose stack | 3, 5 |
| 7 | README, `CLAUDE.md`, remaining docs and the ADR, then the manual checks | 6 |

### Risks

- **PWA plugin.** No source was found confirming that `vite-plugin-pwa` works with React Router 8 in framework mode, and its Remix integration targets the older Remix packages. Slice 5 should start by proving a service worker is generated with the right file list. The fallback is generating it with Workbox after the build.
- **arq on Windows.** The worker runs natively in development, so slice 3 should confirm it starts and stops cleanly there. The fallback is running it in Compose.
- **arq holds back `redis`.** The client library stays below version 6 for as long as arq is used.
