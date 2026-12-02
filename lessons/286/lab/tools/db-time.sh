#!/bin/bash
# db-time.sh [service] [rows]: what a database spent its time on since its count was last set to zero, by its own
# count of every statement (pg_stat_statements): how often, how long in all, the share, and how long each time.
#   tools/db-time.sh db 6        tools/db-time.sh shard2
set -euo pipefail
cd "$(dirname "$0")/.."
service="${1:-db}"; rows="${2:-6}"
docker compose exec -T "$service" psql -U tickets -d tickets -X -c "
SELECT calls,
       round(total_exec_time::numeric / 1000, 1) AS seconds,
       round((100 * total_exec_time / sum(total_exec_time) OVER ())::numeric, 1) AS percent,
       round(mean_exec_time::numeric, 2) AS ms_each,
       left(regexp_replace(query, '\s+', ' ', 'g'), 78) AS statement
FROM pg_stat_statements s JOIN pg_database d ON d.oid = s.dbid
WHERE d.datname = 'tickets' AND query NOT LIKE '%pg_stat%' AND query NOT LIKE 'SET %' AND query NOT LIKE 'SHOW %'
ORDER BY total_exec_time DESC LIMIT $rows" | grep -vE '^\('
docker compose exec -T "$service" psql -U tickets -d tickets -X -Atc "
SELECT 'all statements together: ' || round(sum(total_exec_time)::numeric / 1000, 1) || ' seconds of the database''s time, in ' || sum(calls) || ' statements'
FROM pg_stat_statements s JOIN pg_database d ON d.oid = s.dbid WHERE d.datname = 'tickets' AND query NOT LIKE '%pg_stat%'"
