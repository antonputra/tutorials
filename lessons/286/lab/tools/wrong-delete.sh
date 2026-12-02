#!/bin/bash
# The mistake: a DELETE with the wrong event number, typed on the first database. Then a look at the standby.
set -euo pipefail
cd "$(dirname "$0")/.."
q() { docker compose exec -T "$1" psql -U tickets -d tickets -At "${@:2}"; }
echo "before: paid orders for the theater show, on the first database: $(q db -c "SELECT count(*) FROM orders WHERE event_id = 2") and on the standby: $(q db-standby -c "SELECT count(*) FROM orders WHERE event_id = 2")"
before="$(q db -c "SELECT now()")"
echo "the moment just before the mistake: $before"
echo "$before" > "${1:-/dev/null}"
sleep 1
echo
echo "typed on the first database:  DELETE FROM orders WHERE event_id = 2;"
docker compose exec -T db psql -U tickets -d tickets -c "\timing on" -c "DELETE FROM orders WHERE event_id = 2" -c "SELECT now() AS deleted_at, replay_lag AS standby_replay_lag FROM pg_stat_replication" | grep -vE "^Timing|^\(|^$"
echo
echo "$(tools/now.sh) the standby, asked right after: $(q db-standby -c "SELECT count(*) || ' orders for the theater show, last change replayed at ' || pg_last_xact_replay_timestamp() FROM orders WHERE event_id = 2")"
echo "$(tools/now.sh) the first database: $(q db -c "SELECT count(*) FROM orders WHERE event_id = 2") orders for the theater show"
