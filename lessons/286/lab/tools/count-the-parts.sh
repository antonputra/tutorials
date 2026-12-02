#!/bin/bash
# count-the-parts.sh <setup|all-on|all-off|alone|shards|stop>: chapter 25, which parts a purchase needs, on the
# purchase's whole path: the load balancer, the app's copies and three workers in the cluster, PgBouncer, the four
# shards, the queue, the event log with its two readers; beside them the cache, the first database with its
# standby and backups, and the monitoring. The rule: a part counts when a purchase fails without it.
#
# A purchase is the first count's (tools/three-of-nine.sh): a free seat of the test event (event 9, which lives on
# shard 1) goes into the cart, then Pay. Every try has a new buyer (a new email address) and a new seat, and waits
# up to 60 seconds for each answer. After each try the buyer is followed: the order's row on its shard, the card
# company's charge, the ticket email, and the sale in the event log.
#   setup    the step's switches (steps/25-the-count.env), the pooler with the shards, the cluster, every part up
#   all-on   five purchases with every part running
#   all-off  everything that can be off, off at once; five purchases; then all of it on again
#   alone [part...]  each part of the path off alone (or only the parts named): one purchase, the part back, one purchase
#   buy <event> <seats> <n>  n purchases, nothing switched
#   errors   the errors each copy of the app wrote in the last 15 minutes, counted
#   shards   the three other shards off, then event 9's own shard off
#   stop     everything stopped, not deleted
set -uo pipefail
cd "$(dirname "$0")/.."
URL=http://127.0.0.1:8080
NODES="tickets-control-plane tickets-worker tickets-worker2 tickets-worker3"

now() { tools/now.sh; }
k() { tools/k "$@"; }
utc() { date -u '+%Y-%m-%dT%H:%M:%SZ'; }
running() { docker compose ps --status running --format '{{.Service}}' | sort | tr '\n' ' '; }
shard_of() { echo "shard$(( $1 % 4 ))"; }
up_state() { docker inspect -f '{{.State.Status}}' "$1" 2> /dev/null || echo "no such container"; }

# pay <event> <seats>: one purchase by a new buyer. Sets BUYER, EVENT, SINCE and ORDER (empty when Pay failed).
pay() {
  local ev="${1:-9}" max="${2:-1000}" jar seat out code secs cart body answer
  jar="$(mktemp)"; EVENT="$ev"; ORDER=""; SINCE="$(utc)"
  BUYER="count-$(date +%H%M%S)-$RANDOM@example.com"
  for try in 1 2 3 4 5 6 7 8; do
    seat=$(( (RANDOM * 32768 + RANDOM) % max + 1 ))
    cart="{\"seat\": $seat}"
    out="$(curl -s -m 60 -o "$jar.body" -w '%{http_code} %{time_total}' -b "$jar" -c "$jar" \
      -H 'Content-Type: application/json' -d "$cart" "$URL/events/$ev/hold")"
    code="${out%% *}"; secs="${out#* }"
    [ "$code" = 409 ] && continue
    if [ "$code" != 200 ]; then
      echo "   $(now) $BUYER, event $ev, seat $seat: the cart answered HTTP $code after $secs s: $(head -c 160 "$jar.body" 2> /dev/null)"
      rm -f "$jar" "$jar.body"; return
    fi
    body="{\"email\": \"$BUYER\"}"
    out="$(curl -s -m 60 -o "$jar.body" -w '%{http_code} %{time_total}' -b "$jar" -c "$jar" \
      -H 'Content-Type: application/json' -d "$body" "$URL/checkout")"
    code="${out%% *}"; secs="${out#* }"
    answer="$(head -c 200 "$jar.body" 2> /dev/null)"
    echo "   $(now) $BUYER, event $ev, seat $seat: the cart HTTP 200; Pay answered HTTP $code after $secs s: ${answer:-(nothing)}"
    [ "$code" = 200 ] && ORDER="$(echo "$answer" | sed -E 's/.*"order":([0-9]+).*/\1/')"
    rm -f "$jar" "$jar.body"; return
  done
  echo "   $(now) $BUYER: eight seats in a row were taken"; rm -f "$jar" "$jar.body"
}

# follow <buyer> <event> <since> [seconds]: what the purchase left behind, waiting up to [seconds] for the ticket.
follow() {
  local who="$1" ev="$2" since="$3" wait="${4:-20}" shard row id sent="" i end from rec
  shard="$(shard_of "$ev")"
  if [ "$(up_state "tickets-$shard-1")" != running ]; then
    echo "      the order: $shard is off, not asked"; id=""
  else
    row="$(docker compose exec -T "$shard" psql -U tickets -d tickets -X -At -F ' ' \
      -c "SELECT id, status, coalesce(charge_id, '-') FROM orders WHERE email = '$who' ORDER BY id DESC LIMIT 1")"
    id="${row%% *}"
    echo "      the order on $shard: ${row:-none} (id, status, charge)"
  fi
  if [ -n "$id" ]; then
    echo "      the card company: $(docker compose logs --no-log-prefix --since "$since" payments 2>&1 | grep -E "order=$id " | head -1 || true)"
    for i in $(seq 1 "$wait"); do
      sent="$(docker compose logs --no-log-prefix --since "$since" mail 2>&1 | grep "sent ticket order=$id to=$who" | head -1)"
      [ -n "$sent" ] && break; sleep 1
    done
    echo "      the ticket email: ${sent:-none within $wait s}"
  fi
  if [ "$(up_state tickets-log-1)" != running ]; then echo "      the event log: off, not asked"; return; fi
  end="$(docker compose exec -T log /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic sales 2> /dev/null | awk -F: '{print $3}')"
  [ -n "$end" ] || { echo "      the event log: no topic 'sales'"; return; }
  from=$(( end > 40 ? end - 40 : 0 ))
  rec="$(docker compose exec -T log /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 \
    --topic sales --partition 0 --offset "$from" --max-messages $(( end - from )) --timeout-ms 8000 \
    --property print.offset=true 2> /dev/null | grep "\"email\": \"$who\"" | head -1)"
  echo "      the event log ('sales' ends at record $end): ${rec:-no record for this buyer}"
}

try_one() { pay "$@"; follow "$BUYER" "$EVENT" "$SINCE"; }
five() { local i; for i in 1 2 3 4 5; do try_one 9 1000; done; }
wait_healthy() {   # wait_healthy <container>: until its health check says so, or 80 s
  local i; for i in $(seq 1 40); do
    [ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$1")" = healthy ] && return
    [ "$(docker inspect -f '{{if .State.Health}}x{{else}}{{.State.Status}}{{end}}' "$1")" = running ] && return
    sleep 2
  done
}
cluster_api() { local i; for i in $(seq 1 60); do k get nodes > /dev/null 2>&1 && return; sleep 3; done; }

state() {
  echo "running on Compose: $(running)"
  echo "the cluster's machines: $(for n in $NODES; do printf '%s %s; ' "$n" "$(up_state "$n")"; done)"
  if [ "$(up_state tickets-control-plane)" = running ]; then
    k get pods -A --no-headers -o custom-columns='NS:.metadata.namespace,NAME:.metadata.name,PHASE:.status.phase,NODE:.spec.nodeName' 2> /dev/null \
      | awk '$1 == "default" || $1 == "monitoring" || $2 ~ /^coredns/ {print "   pod " $2 " " $3 " on " $4}'
  else
    echo "   (the deciding machine is off: kubectl cannot ask)"
  fi
}

case "${1:-}" in
  setup)
    echo "== the step's switches"
    cp steps/25-the-count.env .env && grep -vE '^#' .env
    echo; echo "== the pooler, with the four shards in its list of databases"
    docker compose build -q pooler && grep -E '^(tickets|shard[0-9]) *=' pooler/pgbouncer.ini
    echo; echo "== the databases, started as they are (not recreated: they hold stage 4's data)"
    docker start tickets-db-1 tickets-db-standby-1 tickets-shard0-1 tickets-shard1-1 tickets-shard2-1 tickets-shard3-1 > /dev/null
    for d in db db-standby shard0 shard1 shard2 shard3; do wait_healthy "tickets-$d-1"; done
    for d in db shard0 shard1 shard2 shard3; do
      echo "   $d: machine $(docker inspect -f '{{.HostConfig.NanoCpus}}' "tickets-$d-1" | awk '{printf "%.2f CPU", $1 / 1e9}'); $(docker compose exec -T "$d" psql -U tickets -d tickets -X -At -c "SELECT 'seats of event 9: ' || count(*) FILTER (WHERE event_id = 9) || ', free ' || count(*) FILTER (WHERE event_id = 9 AND status = 'free') || '; orders ' || (SELECT count(*) FROM orders) FROM seats")"
    done
    echo; echo "== the other parts (made again where their settings changed: none of them keeps data that matters here)"
    docker compose up -d --no-deps lb pooler cache queue log payments mail report fraud db-numbers cache-numbers dashboard jaeger 2>&1 | grep -vE '^ *$' | sed 's/^/   /'
    for s in queue log; do wait_healthy "tickets-$s-1"; done
    echo; echo "== the cluster"
    docker start $NODES > /dev/null; cluster_api
    k apply -f k8s/config-25-the-count.yaml
    k -n kube-system get deployment coredns -o jsonpath='{.spec.template.spec.affinity}' | grep -q DoesNotExist \
      || k -n kube-system patch deployment coredns --patch-file k8s/names-on-the-working-machines.json
    k -n monitoring scale deployment prometheus --replicas=1 > /dev/null
    k rollout restart deployment tickets worker > /dev/null
    k rollout status deployment tickets --timeout=180s; k rollout status deployment worker --timeout=180s
    k -n kube-system rollout status deployment coredns --timeout=120s
    sleep 10
    echo; echo "== what runs"
    state
    echo; echo "== the copies' settings for the databases"
    k get configmap tickets-config -o jsonpath='{.data.DATABASE_URL}{"\n"}{.data.SHARD_URLS}{"\n"}'
    echo; echo "== every address the app's code can call (app/tickets/config.py), and its libraries (app/requirements.txt)"
    grep -E '^[A-Z_]+_(URL|URLS|SERVERS) *=' app/tickets/config.py
    grep -vE '^#' app/requirements.txt | tr '\n' ' '; echo
    echo "   a client for MongoDB, Neo4j, Qdrant, ClickHouse, Spark, Flink, Airflow or a language model in the app's code: $(grep -rliE 'pymongo|motor|neo4j|qdrant|clickhouse|pyspark|flink|airflow|langchain|ollama' app/tickets app/requirements.txt | tr '\n' ' ' || true)(none if empty)"
    echo; echo "== memory"
    docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | sort
    docker system info --format 'the Docker VM: {{.NCPU}} CPUs, {{.MemTotal}} bytes'
    ;;
  all-on)
    echo "== every part is running"; state
    echo; echo "five purchases:"; five
    ;;
  all-off)
    echo "== everything that can be off is switched off at once: the cache; the first database (it no longer has seats or"
    echo "   orders), with its standby (also the read replica) and its backups; the cluster's deciding machine; the monitoring"
    echo "   (Prometheus, the dashboard, the tracing tool, the two exporters); the event log's two readers"
    k -n monitoring scale deployment prometheus --replicas=0 > /dev/null 2>&1
    docker stop tickets-cache-1 tickets-db-standby-1 tickets-db-1 tickets-dashboard-1 tickets-jaeger-1 \
      tickets-db-numbers-1 tickets-cache-numbers-1 tickets-report-1 tickets-fraud-1 > /dev/null
    docker stop tickets-control-plane > /dev/null
    sleep 5
    state
    echo; echo "five purchases:"; five
    echo; echo "== all of it on again"
    docker start tickets-control-plane > /dev/null
    docker start tickets-db-1 > /dev/null; wait_healthy tickets-db-1
    docker start tickets-cache-1 tickets-db-standby-1 tickets-dashboard-1 tickets-jaeger-1 tickets-db-numbers-1 \
      tickets-cache-numbers-1 tickets-report-1 tickets-fraud-1 > /dev/null
    cluster_api; k -n monitoring scale deployment prometheus --replicas=1 > /dev/null
    k -n kube-system rollout status deployment coredns --timeout=120s > /dev/null; sleep 20
    state
    echo "one purchase:"; try_one 9 1000
    ;;
  alone)
    shift; for part in ${@:-lb pooler queue workers log payments mail}; do
      case "$part" in
        lb) name="the load balancer";; pooler) name="the pooler (PgBouncer)";; queue) name="the queue";;
        workers) name="the three workers";; log) name="the event log";;
        payments) name="the card company (a stand-in for an outside company)";;
        mail) name="the email company (a stand-in for an outside company)";;
      esac
      echo; echo "== only $name is switched off"
      if [ "$part" = workers ]; then
        k scale deployment worker --replicas=0 > /dev/null; sleep 8
        echo "   workers running: $(k get pods -l app=worker --no-headers 2> /dev/null | wc -l | tr -d ' ')"
      else
        docker stop "tickets-$part-1" > /dev/null; sleep 3
        echo "   $part: $(up_state "tickets-$part-1")"
      fi
      echo "   one purchase:"; pay 9 1000; first="$BUYER"; first_since="$SINCE"; follow "$BUYER" 9 "$SINCE" 20
      if [ "$part" = workers ]; then
        k scale deployment worker --replicas=3 > /dev/null; k rollout status deployment worker --timeout=120s > /dev/null
      else
        docker start "tickets-$part-1" > /dev/null; wait_healthy "tickets-$part-1"
      fi
      sleep 10
      echo "   $(now) $name is back. The same buyer again:"; follow "$first" 9 "$first_since" 30
      echo "   one purchase:"; try_one 9 1000
    done
    ;;
  shards)
    echo "== event 9 lives on $(shard_of 9), event 4 on $(shard_of 4). The three other shards are switched off"
    docker stop tickets-shard0-1 tickets-shard2-1 tickets-shard3-1 > /dev/null; sleep 3
    echo "   $(for s in 0 1 2 3; do printf 'shard%s %s; ' "$s" "$(up_state "tickets-shard$s-1")"; done)"
    echo "   a purchase for event 9:"; try_one 9 1000
    echo "   a purchase for event 4:"; try_one 4 60000
    echo; echo "== all four on, then only $(shard_of 9) is switched off"
    docker start tickets-shard0-1 tickets-shard2-1 tickets-shard3-1 > /dev/null
    for s in 0 2 3; do wait_healthy "tickets-shard$s-1"; done; sleep 5
    docker stop tickets-shard1-1 > /dev/null; sleep 3
    echo "   $(for s in 0 1 2 3; do printf 'shard%s %s; ' "$s" "$(up_state "tickets-shard$s-1")"; done)"
    echo "   a purchase for event 9:"; pay 9 1000; first="$BUYER"; first_since="$SINCE"; follow "$BUYER" 9 "$SINCE" 5
    echo "   a purchase for event 4:"; try_one 4 60000
    echo; echo "== $(shard_of 9) is switched on again"
    docker start tickets-shard1-1 > /dev/null; wait_healthy tickets-shard1-1; sleep 10
    echo "   the buyer who tried while it was off:"; follow "$first" 9 "$first_since" 5
    echo "   a purchase for event 9:"; try_one 9 1000
    ;;
  buy)   # buy <event> <seats> <tries>: purchases only, nothing switched
    for i in $(seq 1 "${4:-1}"); do try_one "${2:-9}" "${3:-1000}"; done ;;
  errors)
    for p in $(k get pods -l app=tickets -o name 2> /dev/null); do
      echo "== $p"
      k logs "$p" --since=15m 2> /dev/null | grep -E "OperationalError|failed to resolve|AMQPConnectionError|NodeNotReadyError|PoolTimeout" \
        | sed -E 's/0x[0-9a-f]+/0x…/g' | sort | uniq -c | sort -rn
    done ;;
  stop)
    k -n monitoring scale deployment prometheus --replicas=1 > /dev/null 2>&1
    docker compose stop 2>&1 | tail -1
    docker stop $NODES > /dev/null
    echo "stopped: $(docker ps --format '{{.Names}}' | grep -E '^tickets-' | tr '\n' ' ')(none running if empty)"
    ;;
  *) sed -n '2,16p' "$0"; exit 2 ;;
esac
