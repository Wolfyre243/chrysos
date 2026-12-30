# Runs as the server, the worker or the migrations. compose.yaml has a command
# for each.

FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.13.18-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv/server
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev

FROM python:3.13.18-slim-trixie
RUN useradd --system --no-create-home chrysos
WORKDIR /srv/server
ENV PATH=/srv/server/.venv/bin:$PATH
COPY --from=build /srv/server/.venv .venv
COPY . .
USER chrysos
