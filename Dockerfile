FROM node:22-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/angular.json frontend/tsconfig.json ./
COPY frontend/src ./src
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.11.30@sha256:93b61e21202b1dab861092748e46bbd6e0e41dd84f59b9174efd2353186e1b47 AS uv

FROM python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc AS python-base
WORKDIR /opt/contactflow
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PYTHON_DOWNLOADS=never

FROM python-base AS test
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked
COPY backend ./backend
COPY tests ./tests
COPY tools ./tools
COPY compose.yaml ./
COPY frontend/src/i18n.ts frontend/src/main.ts ./frontend/src/
RUN uv run --locked python -m pytest -q \
    && uv run --locked ruff check backend tests tools \
    && uv run --locked bandit -q -r backend tools

FROM python-base AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

FROM python-base AS runtime
# Exception (expiry: the next bump of the python-base digest above, or
# 2027-01-31, whichever comes first): pinned upgrades over the base image for
# HIGH findings. busybox and ssl_client (CVE-2026-124747), SQLite
# (CVE-2026-119586; Python's sqlite3 module links this library). Alpine keeps
# only the latest revision of a package, so a pin that disappears breaks the
# build: then bump the digest and drop the pins it makes unnecessary.
RUN apk add --no-cache busybox=1.38.0-r13 busybox-binsh=1.38.0-r13 \
    ssl_client=1.38.0-r13 sqlite-libs=3.54.1-r1
COPY --from=dependencies /opt/contactflow/.venv ./.venv
COPY backend ./backend
COPY --from=frontend /build/dist/contactflow/browser ./web
RUN install -d -m 0700 -o 10001 -g 10001 /var/lib/contactflow /var/lib/contactflow-keys
USER 10001:10001
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/health', timeout=2).close()"]
CMD ["sh", "-c", "umask 077; exec .venv/bin/uvicorn backend.app:production_app --factory --host 0.0.0.0 --port 8080 --no-access-log --no-proxy-headers"]
