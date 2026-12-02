#!/bin/bash
# restore-to.sh '<moment>': rebuild the database as it was at that moment, as a separate database (db-restore).
# It starts from the nightly backup and replays the change log up to the moment, and no further.
set -euo pipefail
cd "$(dirname "$0")/.."
moment="$1"
# The database copies a piece of its change log to the backups only when the piece is full. Close the current one now.
docker compose exec -T db psql -U tickets -d tickets -Atc "SELECT 'change log closed at ' || pg_switch_wal()"
sleep 3
docker compose --profile restore rm -sfv db-restore > /dev/null 2>&1 || true
RECOVER_TO="$moment" docker compose --profile restore up -d db-restore 2>&1 | grep -E "db-restore" | tail -1
for i in $(seq 1 60); do
  [ "$(docker compose exec -T db-restore psql -U tickets -d tickets -Atc 'SELECT NOT pg_is_in_recovery()' 2>/dev/null)" = t ] && break
  sleep 1
done
docker compose logs db-restore 2>&1 | grep -E "starting point-in-time recovery|recovery stopping before|last completed transaction|database system is ready" | sed -E 's/^db-restore-1 +\| //' | cut -c1-170
