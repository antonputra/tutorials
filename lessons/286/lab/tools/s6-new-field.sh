#!/bin/bash
# s6-new-field.sh : stage 6, a new field on one event page while requests keep arriving.
# The watch asks for three pages every 0.2 s for 20 s (tools/s6-watch.py, the page server on 8091). Six seconds in,
# the festival's page (event 11) gets a field no page had before, "shuttle", with one updateOne. No table, no ALTER.
# S6_REPORT=1: at 3 s a "report" opens a cursor on the pages, reads one, keeps the cursor open for 15 s, then reads
# the rest: the nearest thing here to the open transaction of the frozen sale (a standalone MongoDB has no transactions).
# S6_FIELD=<name>: the new field's name (shuttle).
set -uo pipefail
cd "$(dirname "$0")/.."
dc="docker compose -f compose.data.yaml"
tmp="$(mktemp -d)"
say() { echo "$(tools/now.sh)  $*"; }
say "the watch starts: pages 3, 10 and 11, every 0.2 s, for 20 s"
python3 tools/s6-watch.py 20 http://127.0.0.1:8091/pages/3 http://127.0.0.1:8091/pages/10 http://127.0.0.1:8091/pages/11 > "$tmp/watch.txt" 2>&1 &
wpid=$!
if [ "${S6_REPORT:-0}" = 1 ]; then
  sleep 3
  say "report: a cursor on db.pages opens, reads one page, and stays open for 15 s"
  $dc exec -T s6-mongo mongosh --quiet tickets --eval '
const c = db.pages.find({}, {_id: 0, event: 1}).sort({event: 1}).batchSize(1);
const first = c.next();
sleep(15000);
let n = 1; while (c.hasNext()) { c.next(); n++; }
print("report: read " + n + " pages; the cursor was open from the first page to the last for about 15 s");' > "$tmp/report.txt" 2>&1 &
  rpid=$!
  sleep 3
else
  sleep 6
fi
say "db.pages.updateOne({event: 11}, {\$set: {${S6_FIELD:-shuttle}: {...}}})"
$dc exec -T s6-mongo mongosh --quiet tickets --eval '
const t = Date.now();
const r = db.pages.updateOne({event: 11}, {$set: {'"${S6_FIELD:-shuttle}"': {from: "Downtown Station", every: "20 minutes", last_return: "1:00 AM", price: "$5.00"}}});
print(EJSON.stringify(r) + "  (" + (Date.now() - t) + " ms, measured in mongosh)");'
say "done"
wait $wpid
if [ "${S6_REPORT:-0}" = 1 ]; then wait $rpid; cat "$tmp/report.txt"; fi
echo
say "what the page server did, second by second:"
cat "$tmp/watch.txt"
echo
echo "the festival page now (only its new field):"
curl -s http://127.0.0.1:8091/pages/11 | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)[sys.argv[1]]))' "${S6_FIELD:-shuttle}"
echo "the fields of each page now:"
$dc exec -T s6-mongo mongosh --quiet tickets --eval 'db.pages.find({}, {_id: 0}).sort({event: 1}).forEach(d => print("event " + d.event + ", " + d.kind + ": " + Object.keys(d).join(", ")))'
rm -rf "$tmp"
