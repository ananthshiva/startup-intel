#!/usr/bin/env bash
# Apply db/migrations/*.sql in order, once each. Needs SUPABASE_DB_URL.
set -euo pipefail
: "${SUPABASE_DB_URL:?SUPABASE_DB_URL is not set}"
cd "$(dirname "$0")"
PSQL=(psql "$SUPABASE_DB_URL" -v ON_ERROR_STOP=1 -q -X)
"${PSQL[@]}" -c "create table if not exists schema_migrations (name text primary key, applied_at timestamptz not null default now());"
for f in migrations/*.sql; do
  name=$(basename "$f")
  applied=$("${PSQL[@]}" -tA -c "select 1 from schema_migrations where name = '$name'")
  if [ "$applied" = "1" ]; then
    echo "skip   $name (already applied)"
    continue
  fi
  echo "apply  $name"
  "${PSQL[@]}" -1 -f "$f" -c "insert into schema_migrations(name) values ('$name')"
done
echo "Tables now in the database:"
"${PSQL[@]}" -tA -c "select table_name from information_schema.tables where table_schema='public' order by 1"
