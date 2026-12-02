#!/bin/bash
# machine-dies.sh <node> <seconds to watch>: one of the cluster's machines dies. Nobody touches anything.
set -uo pipefail
cd "$(dirname "$0")/.."
node="$1"; seconds="${2:-400}"
echo "before: $(tools/k get pods -l app=tickets --no-headers -o wide 2>/dev/null | awk '{c[$NF=="<none>" ? $(NF-2) : $7]++} END {for (n in c) printf "%s:%d ", n, c[n]}')"
python3 tools/probe.py http://127.0.0.1:8080/healthz "$seconds" 0.2 --all > /tmp/probe-machine.txt 2>&1 &
tools/cluster-watch.sh "$seconds" 10 &
sleep 12
echo "$(tools/now.sh) ===== docker kill $node   (the machine dies)"
docker kill "$node" > /dev/null
wait
echo
echo "the site through the load balancer, one request every 0.2 s:"
python3 - <<'PY'
import collections
rows = [l.split() for l in open('/tmp/probe-machine.txt') if l[:2].isdigit()]
bad = [r for r in rows if r[1] != '200' or float(r[3]) > 500]
print(f"  {len(rows)} requests, {len(bad)} failed or took over half a second")
if bad:
    print(f"  the first at {bad[0][0]}, the last at {bad[-1][0]}")
    per = collections.Counter(r[0][:7] + '0' for r in bad)
    for t in sorted(per): print(f"    {t}  {per[t]}")
PY
rm -f /tmp/probe-machine.txt
echo
echo "what the cluster wrote down:"
tools/k get events --sort-by=.lastTimestamp 2>/dev/null | grep -E "NodeNotReady|TaintManagerEviction|Evict|RemovingNode|Scheduled|SuccessfulCreate" | tail -14 | cut -c1-170
echo
tools/k get pods -l app=tickets -o wide 2>/dev/null | cut -c1-100
