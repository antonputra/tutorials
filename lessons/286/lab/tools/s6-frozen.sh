#!/bin/bash
# s6-frozen.sh <table> "<column and type>" <hold seconds> [lock_timeout] : stage 6's frozen sale, on stage 6's own
# copy of the app and the selling database (compose.data.yaml), while requests keep arriving.
#
#   at  0 s  the watch starts: one request every 0.2 s to each URL in S6_URLS (tools/s6-watch.py)
#   at  3 s  a "promoter-report" session opens a transaction, reads <table>, and stays open for <hold> seconds
#            (hold 0: no such session, nothing is in the way)
#   at  6 s  a "schema-change" session runs ALTER TABLE <table> ADD COLUMN <column and type>
#            (with SET lock_timeout first, when one is given)
#   at 10 s  who waits for whom, from PostgreSQL's own views
#   at 3+hold s  the report's transaction ends (COMMIT)
#   S6_DURING_AT=<s> S6_DURING='<command>': one more command at that second, its output shown after the snapshot
#   then     the watch's table, second by second, and the column is dropped again so the run can be repeated
set -uo pipefail
cd "$(dirname "$0")/.."
table="$1"; column="$2"; hold="$3"; timeout="${4:-}"
urls="${S6_URLS:-http://127.0.0.1:8090/events/3 http://127.0.0.1:8090/events/3/seats}"
watch="${S6_WATCH:-40}"
dc="docker compose -f compose.data.yaml"
tmp="$(mktemp -d)"
t0=$(python3 -c 'import time; print(time.time())')
at() { python3 -c "import time,sys; d=$t0+$1-time.time(); time.sleep(d if d>0 else 0)"; }
say() { echo "$(tools/now.sh)  $*"; }

name=$(echo "$column" | awk '{print $1}')
say "the table: $table; the change: ALTER TABLE $table ADD COLUMN $column; the report stays open ${hold} s; lock_timeout: ${timeout:-not set (the default, wait forever)}"
say "the watch starts: $urls, every 0.2 s, for $watch s"
python3 tools/s6-watch.py "$watch" $urls > "$tmp/watch.txt" 2>&1 &
wpid=$!

if [ "$hold" != "0" ]; then
  at 3
  say "promoter-report: BEGIN; SELECT count(*) FROM $table;  (and the transaction stays open)"
  ( echo "BEGIN;"; echo "SELECT count(*) AS rows_read FROM $table;"; sleep "$hold"; tools/now.sh > "$tmp/commit-at"; echo "COMMIT;" ) \
    | $dc exec -T -e PGAPPNAME=promoter-report s6-db psql -U tickets -d tickets -X -q > "$tmp/report.txt" 2>&1 &
  rpid=$!
fi

at 6
say "schema-change: ALTER TABLE $table ADD COLUMN $column;"
(
  if [ -n "$timeout" ]; then set_to="SET lock_timeout = '$timeout';"; else set_to=""; fi
  start=$(tools/now.sh)
  $dc exec -T -e PGAPPNAME=schema-change s6-db psql -U tickets -d tickets -X -v ON_ERROR_STOP=1 \
    -c "$set_to SELECT 1 AS ready" -c '\timing on' -c "ALTER TABLE $table ADD COLUMN $column" 2>&1 \
    | grep -vE '^ ready|^-------|^     1|^\(1 row\)|^$'
  echo "schema-change: started $start, ended $(tools/now.sh)"
) > "$tmp/alter.txt" 2>&1 &
apid=$!

if [ -n "${S6_DURING:-}" ]; then
  at "${S6_DURING_AT:-8}"
  say "and now: $S6_DURING"
  ( bash -c "$S6_DURING"; echo "($(tools/now.sh) that command ended)" ) > "$tmp/during.txt" 2>&1 &
  dpid=$!
fi

at 10
say "who waits for whom (pg_stat_activity, pg_blocking_pids):"
$dc exec -T s6-db psql -U tickets -d tickets -X -c "
SELECT pid, application_name AS who, state, coalesce(wait_event_type || ': ' || wait_event, '') AS waits_for,
       pg_blocking_pids(pid) AS blocked_by, round(extract(epoch FROM now() - query_start)::numeric, 1) AS for_s,
       left(regexp_replace(query, '\s+', ' ', 'g'), 70) AS statement
FROM pg_stat_activity
WHERE datname = 'tickets' AND pid <> pg_backend_pid() AND backend_type = 'client backend'
ORDER BY query_start;"
say "the locks on $table (pg_locks):"
$dc exec -T s6-db psql -U tickets -d tickets -X -c "
SELECT l.pid, a.application_name AS who, l.mode, l.granted, count(*) OVER (PARTITION BY l.mode, l.granted) AS same
FROM pg_locks l JOIN pg_stat_activity a USING (pid)
WHERE l.relation = '$table'::regclass ORDER BY l.granted DESC, a.query_start;"

if [ "$hold" != "0" ]; then
  wait $rpid
  echo "$(cat "$tmp/commit-at")  promoter-report: COMMIT (sent at this time; the session's own output follows)"
  cat "$tmp/report.txt"
fi
wait $apid
cat "$tmp/alter.txt"
if [ -n "${S6_DURING:-}" ]; then wait $dpid; echo "the output of: $S6_DURING"; cat "$tmp/during.txt"; fi
wait $wpid
echo
say "what the site did, second by second:"
cat "$tmp/watch.txt"
echo
say "put back for the next run: ALTER TABLE $table DROP COLUMN IF EXISTS $name"
$dc exec -T s6-db psql -U tickets -d tickets -X -q -c "ALTER TABLE $table DROP COLUMN IF EXISTS $name" 2>&1
rm -rf "$tmp"
