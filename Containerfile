# swepub-redux (the Swepub harvest/convert/dedup/merge pipeline) with the DuckDB CLI, for harvesting into a /data volume.
#
#   podman build -t swepub-redux -f Containerfile --build-arg GIT_SHA=$(git rev-parse HEAD) .
#   podman run --rm -v swepub-redux-data:/data swepub-redux swepub-test       # offline smoke test with the mock OAI-PMH server
#   podman run --rm -v swepub-redux-data:/data swepub-redux \
#       python -m pipeline.harvest --update -e PROD --skip-unpaywall --skip-autoclassifier -d /data/swepub.sqlite3 kmh nai
#
# Always pass -d: its default (swepub.sqlite3) overrides the SWEPUB_DB variable, so without it the database is written
# inside the container. The stylesheets are applied while a record is harvested (--rebuild does not reapply them).
#
# Query the result with the DuckDB CLI in the image (tables: original, converted, cluster, finalized). The `data` columns are
# declared TEXT but hold bytes, so set sqlite_all_varchar=true to read them (then data->>'$.field' works):
#   podman run --rm -v swepub-redux-data:/data swepub-redux duckdb -c "set sqlite_all_varchar=true; attach '/data/swepub.sqlite3' as sw (type sqlite, read_only); select count(*) from sw.finalized"
#
# Published as ghcr.io/<owner>/swepub-redux by .github/workflows/container.yml (tags: latest, sha-<short>).

FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# DuckDB CLI with the sqlite extension preinstalled, to query the pipeline database
ARG DUCKDB_VER=v2.0.1
RUN curl -fsSL -o /tmp/cli.tgz "https://github.com/duckdb/duckdb/releases/download/${DUCKDB_VER}/duckdb-cli-linux-amd64.tar.gz" \
 && tar xzf /tmp/cli.tgz -C /usr/local/bin duckdb && rm /tmp/cli.tgz \
 && duckdb -c "install sqlite; load sqlite;"

WORKDIR /app
# Dependencies first (cached while pyproject.toml and uv.lock are unchanged). .python-version pins an exact patch release
# (3.14.5) that the base image may not have, so ask for any 3.14.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python 3.14

COPY . .
ARG GIT_SHA=unknown
RUN echo "${GIT_SHA}" > /app/.built-from

# Data volume; the pipeline writes its caches to ../cache relative to the code, so point that at the volume.
RUN mkdir -p /data/cache && rm -rf /app/cache && ln -s /data/cache /app/cache
VOLUME /data

# SWEPUB_SKIP_REMOTE: no DOAB / Unpaywall / ISSN lookups (the Unpaywall mirror is not public). No Annif in this image.
ENV SWEPUB_DB=/data/swepub.sqlite3 \
    SWEPUB_SKIP_REMOTE=1 \
    PATH=/app/.venv/bin:$PATH

# Offline smoke test: the repo's mock OAI-PMH server serves tests/test_data; harvest a few test sources into /data/test.sqlite3
RUN printf '%s\n' \
    '#!/bin/sh' \
    'set -eu' \
    'cd /app' \
    'export SWEPUB_SOURCE_FILE=/app/tests/sources_test.json SWEPUB_DB=/data/test.sqlite3' \
    'python -m tests.mock_api >/tmp/mock_api.log 2>&1 &' \
    'mock=$!' \
    'trap "kill $mock 2>/dev/null || true" EXIT' \
    'sleep 3' \
    'python -m pipeline.harvest --force-new --skip-unpaywall --skip-autoclassifier -d "$SWEPUB_DB" diva_kth dedup dedup_merge' \
    "python -c \"import sqlite3; con = sqlite3.connect('/data/test.sqlite3'); [print(t, con.execute('select count(*) from ' + t).fetchone()[0]) for t in ('original', 'converted', 'cluster', 'finalized')]\"" \
    > /usr/local/bin/swepub-test \
 && chmod +x /usr/local/bin/swepub-test

CMD ["python", "-m", "pipeline.harvest", "-h"]
