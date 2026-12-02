#!/bin/bash
# The dashboard, as text: the same questions its panels ask Prometheus, answered once.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
cd "$here/.."
docker compose -f compose.yaml -f compose.kube.yaml --profile tools run --rm -T kube bash -c '
ask() { curl -fsS -G http://tickets-control-plane:30090/api/v1/query --data-urlencode "query=$1" 2>/dev/null; echo; }
ask "histogram_quantile(0.95, sum by (le, route) (rate(tickets_request_seconds_bucket[30s])))"
ask "sum by (route) (rate(tickets_requests_total[30s]))"
ask "sum(rate(tickets_sold_total[30s]))"
ask "sum(rate(tickets_requests_total{status=~\"5..\"}[30s]))"
ask "count(up{job=\"app\"} == 1)"
ask "sum(rate(pg_stat_database_tup_returned{datname=\"tickets\"}[30s])) + sum(rate(pg_stat_database_tup_fetched{datname=\"tickets\"}[30s]))"
ask "sum(pg_stat_activity_count{datname=\"tickets\", state=\"active\"})"
ask "sum(rate(redis_keyspace_hits_total[30s]))"
ask "sum(rabbitmq_queue_messages_ready)"
' 2>/dev/null | python3 "$here/dashboard-numbers.py"
