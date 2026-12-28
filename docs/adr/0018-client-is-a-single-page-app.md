# 0018: The client is a single-page app, not rendered on the server

- Status: accepted
- Date: 2026-12-29

## Context

The client uses React Router in framework mode, which renders pages on a Node server unless told otherwise. Server rendering mainly buys search ranking and a first paint that already has content.

Chrysos is private and sits behind a login, so search engines never see it. Its pages show live data, so a page rendered on the server would be out of date almost at once. FastAPI already serves the data and will hold the login sessions, so a Node server would sit between it and the browser, forwarding session cookies.

## Decision

- The client is built with `ssr: false` in `react-router.config.ts`, which produces static files. No Node process runs in production.
- The browser calls the API directly, under `/api` on the same origin.
- RTK Query is the only way the client fetches server data. Route loaders are not used for it.

## Consequences

- Deployment is a static file server that also proxies `/api`. It must send unknown paths to `index.html`, or opening a link to an inner page fails.
- Session cookies go straight between the browser and FastAPI, with no cross-origin rules.
- The first visit shows nothing useful until the JavaScript has loaded and the API has answered.
- React Router still renders the root route once, during the build, to make `index.html`. Code that runs in that render can't use browser APIs such as `window`.
- Nothing in the client can run on a server per request, so React Router's server loaders and actions aren't available to pages.

## Considered options

- Server rendering with React Router's Node server: one more process to run and secure, and session cookies to forward, for benefits a private app with live data doesn't get.
- React Router as a plain library, without framework mode: also a single-page app, but it gives up typed routes and automatic code splitting. Framework mode keeps them, and can turn server rendering on later.
