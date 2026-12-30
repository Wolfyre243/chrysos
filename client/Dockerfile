# Builds the client's static files, then serves them with Caddy, which also
# proxies /api to the server. See Caddyfile.

FROM node:24.24.0-trixie-slim AS build
RUN npm install --global pnpm@11.17.0
WORKDIR /srv/client
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/pnpm-store \
  pnpm install --frozen-lockfile --store-dir /pnpm-store
COPY . .
RUN pnpm build

FROM caddy:2.11.9-alpine
RUN adduser -S -D -H chrysos
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /srv/client/build/client /srv/client
USER chrysos
