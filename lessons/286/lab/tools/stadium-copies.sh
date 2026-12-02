#!/bin/bash
# stadium-copies.sh <file for the k6 summary>: the public sale of the stadium's first night, the last 15,000 of
# 60,000 seats, watched from the database's side. 18,000 buyers arrive at RATE a second (300); the crowd tool
# keeps at most WAITING of them waiting (600) and drops the rest; nobody only looks (VIEWS, 0).
# Three times while it runs: how many connections the database holds and how many it has refused, what the
# pooler holds when there is one, and each machine's CPU.
#   MORE_COPIES=20 MORE_AT=15   15 seconds into the sale, ask Kubernetes for 20 copies (kubectl scale)
set -uo pipefail
cd "$(dirname "$0")/.."
out="$1"
rate="${RATE:-300}"; views="${VIEWS:-0}"; waiting="${WAITING:-600}"
more="${MORE_COPIES:-}"; more_at="${MORE_AT:-15}"
start="$(date +%Y-%m-%dT%H:%M:%S)"
q() { docker compose exec -T db psql -U tickets -d tickets -X -At -c "$1" 2>&1 | tail -n 1; }
pooler_runs() { docker compose ps --status running --services 2> /dev/null | grep -qx pooler; }
look() {
  echo "--- $(tools/now.sh), about $1 seconds into the sale; copies that say they are ready: $(tools/k get deployment tickets -o jsonpath='{.status.readyReplicas}' 2> /dev/null)"
  echo "the database: $(q "SELECT count(*) || ' connections of the ' || current_setting('max_connections') || ' it allows: ' || count(*) FILTER (WHERE state = 'active') || ' working, ' || count(*) FILTER (WHERE state LIKE 'idle in%') || ' inside a transaction, ' || count(*) FILTER (WHERE state = 'idle') || ' idle' FROM pg_stat_activity WHERE datname = 'tickets' AND backend_type = 'client backend' AND pid <> pg_backend_pid()")"
  echo "connections it has refused since the sale began: $(docker compose logs db --since "$start" 2>&1 | grep -c 'FATAL: ')"
  if pooler_runs; then
    docker compose exec -T pooler psql -h 127.0.0.1 -p 6432 -U tickets pgbouncer -X -At -F ' ' -c 'SHOW POOLS' 2>&1 \
      | awk '$1 == "tickets" {print "the pooler: " $3 + $4 " connections from the copies, " $4 " of them waiting; " $7 + $10 + $11 " connections to the database, " $7 " of them working; the longest wait now " $14 " s"}'
  fi
  docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}' | grep -E 'tickets-(db|pooler|lb|cache)-1|tickets-worker' | sort | awk '{printf "%s %s;  ", $1, $2} END {print ""}'
}
crowd="-e EVENT=4 -e BUYERS=18000 -e RATE=$rate -e WAITING=$waiting -e VIEWS=$views -e WATCH=120"
echo "the crowd: docker compose run --rm -T $crowd crowd run --quiet --no-color --log-output=none /load/sale.js"
echo "the cluster: $(tools/k get deployment tickets -o jsonpath='{.status.readyReplicas} copies' 2> /dev/null), each may hold up to $(tools/k get configmap tickets-config -o jsonpath='{.data.DB_POOL}' 2> /dev/null) connections, to $(tools/k get configmap tickets-config -o jsonpath='{.data.DATABASE_URL}' 2> /dev/null)"
look 0
# shellcheck disable=SC2086
docker compose run --rm -T $crowd crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
if [ -n "$more" ]; then
  sleep "$more_at"
  echo "--- $(tools/now.sh), $more_at seconds into the sale, someone asks for more copies:  kubectl scale deployment/tickets --replicas=$more"
  tools/k scale deployment/tickets --replicas="$more" 2> /dev/null
  sleep $(( 26 - more_at > 0 ? 26 - more_at : 1 ))
  look 30
  for at in 60 90; do sleep 26; look "$at"; done
else
  for at in 30 60 90; do
    sleep 26
    look "$at"
  done
fi
wait
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
echo "what the database wrote when it refused a connection (the first of $(docker compose logs db --since "$start" 2>&1 | grep -c 'FATAL: ') such lines):"
docker compose logs db --since "$start" 2>&1 | grep -m 1 'FATAL: ' | sed -E 's/^db-1 +\| /  /'
