#!/bin/bash
# s5-sale.sh <seconds> <start> [slow every s] : stage 5's sale, as part D needs it. A watcher on the topic 'alarms'
# starts, then the crowd (load/s5-scalper.js: honest buyers, the scalper, and with a third argument the slow scalper).
# After it: the alarms by card with their delays, the warehouse's live feed with its delay, and every count of the sale.
set -uo pipefail
cd "$(dirname "$0")/.."
secs="$1"; start="$2"; slow="${3:-0}"
say() { echo "$(tools/now.sh)  $*"; }
log=pipelines/logs/alarms-sale-$start.txt
in_log() { docker exec pipelines-p-log-1 /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic "$1" 2>/dev/null | awk -F: '{s += $3} END {print s}'; }
say "the topic 'sales' holds $(in_log sales) records, 'alarms' $(in_log alarms)"
tools/s5-dc run --rm -T p-tools python /pipelines/alarms.py --seconds $(( secs + 40 )) > "$log" 2>/dev/null &
watcher=$!
sleep 4
say "the crowd starts: $secs s, honest buyers from number $start, the scalper every 2 s, the slow scalper every $slow s (0: none)"
tools/s5-dc run --rm -T -e SECONDS="$secs" -e START="$start" -e SLOW_EVERY="$slow" p-crowd run --quiet /load/s5-scalper.js 2>&1 \
  | grep -E "bought|refused|http_req_failed|checkout|iterations\.\.\." | sed 's/^ *//'
say "the crowd is done; the watcher listens until it ends"
wait $watcher
say "the alarms, by card (from the watcher's lines):"
python3 - "$log" <<'PY'
import re, statistics, sys
cards = {}
for line in open(sys.argv[1]):
    m = re.search(r"card (\S+)\s+(\d+) tickets, (\d+) accounts.*, ([\d.]+) s later", line)
    if m:
        c = cards.setdefault(m.group(1), [])
        c.append((int(m.group(2)), int(m.group(3)), float(m.group(4))))
for card, a in sorted(cards.items()):
    d = [x[2] for x in a]
    print(f"  {card:<14} {len(a):>3} alarms, up to {max(x[0] for x in a)} tickets and {max(x[1] for x in a)} accounts in a minute; "
          f"delay after the purchase: min {min(d):.2f} s, median {statistics.median(d):.2f} s, max {max(d):.2f} s")
if not cards:
    print("  none")
PY
say "the watcher's first lines and its last:"
sed -n '1,4p' "$log"; tail -n 1 "$log"
say "the warehouse's live feed (the sales it read from the log in this sale):"
docker exec pipelines-p-warehouse-1 clickhouse-client --format PrettyCompactMonoBlock -q "
  SELECT count() AS sales, countIf(card LIKE 'card_s%') AS scalper, countIf(card = 'card_q1') AS slow_scalper,
         round(quantile(0.5)(dateDiff('millisecond', written_at, arrived_at)) / 1000, 2) AS median_delay_s,
         round(max(dateDiff('millisecond', written_at, arrived_at)) / 1000, 2) AS max_delay_s
  FROM warehouse.sales_live WHERE written_at > now() - INTERVAL $(( secs + 60 )) SECOND"
say "the counts: the topic 'sales' $(in_log sales), 'alarms' $(in_log alarms); the lab's reader says: $(docker logs pipelines-p-reader-1 2>&1 | grep -v '^$' | tail -n 1)"
