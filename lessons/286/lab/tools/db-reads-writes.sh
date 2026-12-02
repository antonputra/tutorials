#!/bin/bash
# db-reads-writes.sh [service]: of the time a database spent on statements since its count was set to zero, how
# much went to statements that only read (SELECT) and how much to statements that write (INSERT, UPDATE, DELETE),
# with the seat map, the biggest read, on a line of its own.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T "${1:-db}" psql -U tickets -d tickets -X -At -c "
SELECT format('  %s: %s s in %s statements (%s%%)', kind, round(sum(ms)::numeric / 1000, 1), sum(calls),
              round((100 * sum(ms) / sum(sum(ms)) OVER ())::numeric, 0))
FROM (SELECT CASE WHEN query ILIKE 'SELECT string_agg%' THEN '1 the seat map (a read)'
                  WHEN query ILIKE 'SELECT%' THEN '2 the other reads'
                  ELSE '3 the writes' END AS kind, total_exec_time AS ms, calls
      FROM pg_stat_statements s JOIN pg_database d ON d.oid = s.dbid
      WHERE d.datname = 'tickets' AND query NOT LIKE '%pg_stat%'
        AND (query ILIKE 'SELECT%' OR query ILIKE 'UPDATE%' OR query ILIKE 'INSERT%' OR query ILIKE 'DELETE%')) t
GROUP BY kind ORDER BY kind" | sed -E 's/^  [123] /  /'
