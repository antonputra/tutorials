#!/bin/bash
# s7-bad-sale.sh <event> <buyers> <rate> <down at, s> <down for, s> <k6 summary file> [name=card ...]
#
# Stage 7's incident, in its own copy of the platform (project "agents"): a sale with the ticket made and emailed
# inside the purchase (TICKETS=inline), and some seconds in, the email company is down. A buyer whose purchase
# fails after the card was charged sees an error, tries again, and is charged again; the first order stays paid
# with no ticket. The same as stage 2's "everything in one request" run, on a smaller sale.
# The crowd is the lab's own load/sale.js (k6). The staged buyers (name=card) start when the email company goes down.
set -uo pipefail
cd "$(dirname "$0")/.."
event="$1"; buyers="$2"; rate="$3"; down_at="$4"; down_for="$5"; out="$6"; shift 6
A="docker compose -f compose.agents.yaml"

look() {
  local mail pay paid
  mail="$(tools/s7-standin.sh ag-mail GET /stats | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d["mode"] + ", " + str(d["emails"]) + " ticket emails")')"
  pay="$(tools/s7-standin.sh ag-payments GET /stats | python3 -c 'import sys,json; d=json.load(sys.stdin); print(str(d["charges"]) + " charges")')"
  paid="$($A exec -T ag-db psql -U tickets -d tickets -Atc "SELECT count(*) FROM orders WHERE status = 'paid'")"
  echo "--- $(tools/now.sh), $1 s in: email company $mail; card company $pay; paid orders $paid"
}

echo "$(tools/now.sh) reset: every seat free, no orders, the stand-ins count from zero"
$A exec -T ag-db psql -U tickets -d tickets -q -f /lab-db/reset.sql
$A exec -T ag-queue rabbitmqctl -q purge_queue tickets > /dev/null 2>&1 || true
tools/s7-standin.sh ag-payments POST /reset > /dev/null
tools/s7-standin.sh ag-payments POST /refunds/reset > /dev/null
tools/s7-standin.sh ag-mail POST /reset > /dev/null
echo "TICKETS on the app: $($A exec -T ag-app printenv TICKETS); event $event; $buyers buyers at $rate a second"

$A run --rm -T -e EVENT="$event" -e BUYERS="$buyers" -e RATE="$rate" \
  ag-crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
crowd=$!
sleep "$down_at"; look "$down_at"
# The JSON goes into a variable first: macOS's bash 3.2 misreads escaped quotes inside "$( ... )".
body="{\"mode\": \"down\", \"seconds\": $down_for}"
echo "$(tools/now.sh) the email company is down for $down_for s: $(tools/s7-standin.sh ag-mail POST /mode "$body")"
if [ $# -gt 0 ]; then
  echo "$(tools/now.sh) the staged buyers start:"
  tools/s7-desk.sh python -m desk.staged "$event" "$@" &
  staged=$!
fi
t="$down_at"
while kill -0 "$crowd" 2> /dev/null; do sleep 5; t=$((t + 5)); look "$t"; done
[ -n "${staged:-}" ] && wait "$staged"
wait "$crowd"
look "end"
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
