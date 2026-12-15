#!/usr/bin/env bash
# Run ScholarFlow fully locally: private Postgres+pgvector, API, and the built web app on http://localhost:8000
# Offline by design: no LLM, no network calls for document analysis (extractive/heuristic mode).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PGDATA="$ROOT/.data/pg"; PGPORT=5433; DB=scholarflow
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
# Use the Postgres major version that has pgvector installed
for PFX in /opt/homebrew /usr/local; do
  for v in 18 17 16; do
    if [ -f "$PFX/share/postgresql@$v/extension/vector.control" ] && [ -d "$PFX/opt/postgresql@$v/bin" ]; then
      export PATH="$PFX/opt/postgresql@$v/bin:$PATH"; PGV=$v; break 2
    fi
  done
done
[ -n "${PGV:-}" ] || { echo "No Postgres with pgvector found. Install: brew install postgresql@17 pgvector"; exit 1; }
for bin in pg_ctl initdb psql uv npm; do
  command -v "$bin" >/dev/null || { echo "Missing '$bin'. Install: brew install postgresql@17 pgvector uv node"; exit 1; }
done

mkdir -p "$ROOT/.data"
if [ ! -f "$PGDATA/PG_VERSION" ]; then
  echo "▸ Creating local database cluster in .data/pg"
  initdb -D "$PGDATA" -U postgres --auth=trust -E UTF8 >/dev/null
fi
if ! pg_ctl -D "$PGDATA" status >/dev/null 2>&1; then
  echo "▸ Starting Postgres on port $PGPORT"
  pg_ctl -D "$PGDATA" -o "-p $PGPORT -c listen_addresses=127.0.0.1" -l "$ROOT/.data/pg.log" -w start >/dev/null
  STARTED_PG=1
fi
psql -h 127.0.0.1 -p $PGPORT -U postgres -tc "select 1 from pg_database where datname='$DB'" | grep -q 1 \
  || psql -h 127.0.0.1 -p $PGPORT -U postgres -qc "create database $DB"
psql -h 127.0.0.1 -p $PGPORT -U postgres -d $DB -qc "create extension if not exists vector" \
  || { echo "pgvector is not installed for this Postgres: brew install pgvector"; exit 1; }

export DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:$PGPORT/$DB"
# Force offline analysis regardless of any .env file
export LLM_PROVIDER=heuristic EMBEDDING_PROVIDER=hashing EMBEDDING_DIM=384
export AUTH_MODE=local TASK_MODE=inline STORAGE_BACKEND=local DEMO_MODE=true ENV=dev
export STORAGE_DIR="$ROOT/.data/uploads"
export JWT_SECRET="${JWT_SECRET:-$(cat "$ROOT/.data/jwt_secret" 2>/dev/null || (openssl rand -hex 32 | tee "$ROOT/.data/jwt_secret"))}"

cd "$ROOT/apps/api"
echo "▸ Installing/updating backend deps"; uv sync -q
echo "▸ Applying migrations";            uv run -q alembic upgrade head
if [ ! -f "$ROOT/apps/web/dist/index.html" ] || [ -n "$(find "$ROOT/apps/web/src" -newer "$ROOT/apps/web/dist/index.html" -print -quit)" ]; then
  echo "▸ Building web app"; (cd "$ROOT/apps/web" && npm install --silent && npm run -s build)
fi

cleanup() { [ "${STARTED_PG:-0}" = 1 ] && pg_ctl -D "$PGDATA" -m fast stop >/dev/null 2>&1 || true; }
trap cleanup EXIT
echo; echo "✔ ScholarFlow running at http://localhost:8000   (Ctrl-C to stop)"; echo
( sleep 3; open "http://localhost:8000" 2>/dev/null || true ) &
uv run uvicorn scholarflow.main:app --host 127.0.0.1 --port 8000 --log-level warning
