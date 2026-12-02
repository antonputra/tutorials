#!/bin/bash
# s7-queue-down-sale.sh <event> <buyers> <rate> <down at, s> <down for, s> <k6 summary file> [name=card ...]
#
# Stage 7's incident on today's path (stage7b): the app puts each ticket on the queue as a job (TICKETS=queue) and
# the worker emails it with a key (IDEMPOTENT_MAIL=on). Some seconds into the sale, the queue's machine is stopped
# (docker compose stop ag-queue), and started again <down for> seconds after the stop was asked for.
# Nothing else is touched: the app and the worker are left to come back by themselves, or not.
# The crowd is the lab's own load/sale.js (k6). The staged buyers (name=card) start when the queue goes down.
# After the crowd: the queue's own counts, a purchase on the pipeline's test event (event 9) to see whether the app
# takes purchases again, and what the app and the worker wrote in their logs.
set -uo pipefail
cd "$(dirname "$0")/.."
event="$1"; buyers="$2"; rate="$3"; down_at="$4"; down_for="$5"; out="$6"; shift 6
A="docker compose -f compose.agents.yaml"

queue_state() {
  # (860 printed "no answer" twice while the queue was down; fixed after it)
  $A exec -T ag-queue rabbitmqctl -q list_queues name messages messages_unacknowledged consumers 2> /dev/null \
    | awk '$1 == "tickets" {printf "up, tickets queue: %s waiting, %s with a worker, %s workers reading", $2, $3, $4; f=1}
           END {if (!f) printf "no answer"}' || true
}

look() {
  local mail pay paid
  mail="$(tools/s7-standin.sh ag-mail GET /stats | python3 -c 'import sys,json; d=json.load(sys.stdin); print(str(d["emails"]) + " ticket emails")')"
  pay="$(tools/s7-standin.sh ag-payments GET /stats | python3 -c 'import sys,json; d=json.load(sys.stdin); print(str(d["charges"]) + " charges")')"
  paid="$($A exec -T ag-db psql -U tickets -d tickets -Atc "SELECT count(*) FROM orders WHERE status = 'paid'")"
  echo "--- $(tools/now.sh), $1 s in: queue $(queue_state); email company $mail; card company $pay; paid orders $paid"
}

echo "$(tools/now.sh) reset: every seat free, no orders, no jobs waiting, the stand-ins count from zero"
$A exec -T ag-db psql -U tickets -d tickets -q -f /lab-db/reset.sql
$A exec -T ag-queue rabbitmqctl -q purge_queue tickets > /dev/null 2>&1 || true
tools/s7-standin.sh ag-payments POST /reset > /dev/null
tools/s7-standin.sh ag-payments POST /refunds/reset > /dev/null
tools/s7-standin.sh ag-mail POST /reset > /dev/null
echo "on the app: TICKETS=$($A exec -T ag-app printenv TICKETS); on the worker: IDEMPOTENT_MAIL=$($A exec -T ag-worker printenv IDEMPOTENT_MAIL)"
echo "event $event; $buyers buyers at $rate a second; the queue's machine down from $down_at s for $down_for s"
echo "the sale starts at $(date -u +%Y-%m-%dT%H:%M:%SZ) UTC"

$A run --rm -T -e EVENT="$event" -e BUYERS="$buyers" -e RATE="$rate" \
  ag-crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
crowd=$!
started=$(python3 -c 'import time; print(time.time())')
sleep "$down_at"; look "$down_at"
echo "$(tools/now.sh) the queue's machine is stopped: docker compose stop ag-queue"
stop_asked=$(python3 -c 'import time; print(time.time())')
$A stop ag-queue 2>&1 | sed 's/^/    /'
echo "$(tools/now.sh) stopped"
if [ $# -gt 0 ]; then
  echo "$(tools/now.sh) the staged buyers start:"
  tools/s7-desk.sh python -m desk.staged "$event" "$@" &
  staged=$!
fi
while :; do
  left=$(python3 -c "import time; print(round($stop_asked + $down_for - time.time(), 2))")
  python3 -c "import sys; sys.exit(0 if $left > 0 else 1)" || break
  python3 -c "import time; time.sleep(min(5, $left))"
  t=$(python3 -c "import time; print(round(time.time() - $started))")
  look "$t"
done
echo "$(tools/now.sh) the queue's machine is started again: docker compose start ag-queue"
$A start ag-queue 2>&1 | sed 's/^/    /'
until $A exec -T ag-queue rabbitmq-diagnostics -q check_port_connectivity > /dev/null 2>&1; do sleep 0.5; done
echo "$(tools/now.sh) the queue takes connections again"
t=$(python3 -c "import time; print(round(time.time() - $started))")
look "$t"
while kill -0 "$crowd" 2> /dev/null; do sleep 5; t=$(python3 -c "import time; print(round(time.time() - $started))"); look "$t"; done
[ -n "${staged:-}" ] && wait "$staged"
wait "$crowd"
look "end"
echo "$(tools/now.sh) 30 s more, for the worker to take what waits"
sleep 30
look "end + 30"
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
echo
echo "== after the queue came back: does the app take a purchase again? One buyer on the pipeline's test event (9):"
tools/s7-desk.sh python -m desk.staged 9 after-queue=card_after_queue
order="$($A exec -T ag-db psql -U tickets -d tickets -Atc "SELECT max(id) FROM orders WHERE email = 'staged-after-queue@example.com' AND status = 'paid'")"
echo "   its order: $order; waiting up to 60 s for the email company to send its ticket:"
since="$(python3 -c "import datetime; print(datetime.datetime.fromtimestamp($started, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))")"
for i in $(seq 1 60); do
  line="$(docker logs --since "$since" agents-ag-mail-1 2>&1 | grep -F "sent ticket order=$order " | head -1)"
  [ -n "$line" ] && break
  sleep 1
done
echo "   $(tools/now.sh), after about $i s: ${line:-no ticket email for it}"
echo
echo "== the app's log (ag-app): its error lines, counted:"
docker logs --since "$since" agents-ag-app-1 2>&1 \
  | grep -E 'Error|error|ERROR|Exception' | grep -v -E '^\s+File ' | sed -E 's/0x[0-9a-f]+/0x.../g' | sort | uniq -c | sort -rn | head -12
# (860 also asked for the answers to Pay by status here: the app runs with --no-access-log, so it printed nothing)
echo
echo "== the worker's log (ag-worker) since the sale began:"
docker logs --since "$since" agents-ag-worker-1 2>&1 \
  | sed -E 's/order [0-9]+/order N/; s/[0-9]+ tickets sent/N tickets sent/' | sort | uniq -c | sort -rn | head -20
