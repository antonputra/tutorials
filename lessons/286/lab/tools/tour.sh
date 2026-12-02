#!/bin/bash
# tour.sh <file for the k6 summary>: four nights of the stadium tour go on sale at once (events 4, 5, 6 and 7,
# 60,000 seats each). BUYERS buyers (24,000) arrive at RATE a second (200), each for the next night in turn.
# The crowd tool keeps at most WAITING of them waiting (600) and drops the rest. Nobody only looks.
# EVENTS=4 puts one night on sale alone, with the same crowd.
# Three times while it runs: each machine's CPU. At the end: what each database's machine was allowed and
# used, and the tickets paid for each second.
set -uo pipefail
cd "$(dirname "$0")/.."
out="$1"
rate="${RATE:-200}"; buyers="${BUYERS:-24000}"; waiting="${WAITING:-600}"; events="${EVENTS:-4,5,6,7}"
crowd="-e EVENTS=$events -e BUYERS=$buyers -e RATE=$rate -e WAITING=$waiting"
dbs="$(tools/shards.sh databases)"
q() { docker compose exec -T "$1" psql -U tickets -d tickets -X -At -c "$2" 2>&1 | tail -n 1; }
echo "the crowd: docker compose run --rm -T $crowd crowd run --quiet --no-color --log-output=none /load/sale.js"
echo "seats and orders are on: $dbs"
echo "before the sale: $(tools/shards.sh cpu | tr '\n' ' ')" | sed -E 's/; CPU used so far[^:]*in all//g'
tools/shards.sh cpu > "$out.cpu-before"
look() {
  echo "--- $(date +%T), $1 seconds into the sale: each machine's CPU (100% is one CPU)"
  docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}' | grep -E '^tickets-(lb|app[1-4]|db|shard[0-3]|cache|queue|worker)-[0-9]+[[:space:]]' | sort | awk '{printf "%s %s;  ", $1, $2} END {print ""}'
  paid=0; for d in $dbs; do n="$(q "$d" "SELECT count(*) FROM orders WHERE status = 'paid'")"; paid=$(( paid + n )); done
  echo "tickets paid for so far: $paid"
}
# shellcheck disable=SC2086
docker compose run --rm -T $crowd crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
sleep 30; look 30
sleep 30; look 60
sleep 30; look 90
wait
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
echo "each database's machine, over the sale:"
tools/shards.sh cpu > "$out.cpu-after"
paste -d'|' "$out.cpu-before" "$out.cpu-after" | awk -F'|' '
  function num(s, re,   m) { if (!match(s, re)) return 0; m = substr(s, RSTART, RLENGTH); gsub(/[^0-9.]/, "", m); sub(/\.$/, "", m); return m + 0 }
  { name = $2; sub(/:.*/, "", name); size = $2; sub(/^[^:]*: its machine is /, "", size); sub(/;.*/, "", size)
    used = num($2, "so far [0-9.]+ s") - num($1, "so far [0-9.]+ s")
    held = num($2, "in [0-9]+ of") - num($1, "in [0-9]+ of")
    all = num($2, "of [0-9]+ tenths") - num($1, "of [0-9]+ tenths")
    wait_s = num($2, "second, [0-9.]+ s in all") - num($1, "second, [0-9.]+ s in all")
    printf "  %s (%s): %.1f s of CPU; held back at its limit in %d of %d tenths of a second, %.1f s in all\n", name, size, used, held, all, wait_s }'
echo "tickets paid for, by the databases' own clocks:"
total=0
for d in $dbs; do
  line="$(q "$d" "SELECT count(*) || ' ' || coalesce(round(extract(epoch FROM max(paid_at) - min(paid_at))::numeric, 1), 0) FROM orders WHERE status = 'paid'")"
  n="${line%% *}"; secs="${line##* }"
  total=$(( total + n ))
  echo "  $d: $n in $secs s"
done
echo "  in all: $total"
