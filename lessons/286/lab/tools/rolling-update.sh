#!/bin/bash
# rolling-update.sh <image tag>: a new version goes in copy by copy, while buyers are on the site.
set -uo pipefail
cd "$(dirname "$0")/.."
tag="$1"
python3 tools/probe.py http://127.0.0.1:8080/healthz 75 0.1 --version --all > /tmp/probe-roll.txt 2>&1 &
sleep 5
echo "$(tools/now.sh) kubectl set image deployment/tickets app=tickets:$tag"
tools/k set image deployment/tickets app=tickets:"$tag" 2>/dev/null
tools/cluster-watch.sh 50 3 | sed -E 's/tickets-worker[0-9]*=Ready ?//g; s/^([0-9:]+) +\| /\1  /'
echo "$(tools/now.sh) $(tools/k rollout status deployment/tickets --timeout=120s 2>/dev/null | tail -1)"
wait
echo
echo "the site meanwhile, one request every 0.1 s, by the version that answered:"
python3 - <<'PY'
import collections
rows = [l.split() for l in open('/tmp/probe-roll.txt') if l[:2].isdigit()]
ok = [(r[0], " ".join(r[2:-2])) for r in rows if r[1] == '200']
bad = [r for r in rows if r[1] != '200']
print(f"  {len(rows)} requests, {len(bad)} failed")
for r in bad[:10]:
    print("   ", " ".join(r))
first, last = {}, {}
for t, v in ok:
    first.setdefault(v, t)
    last[v] = t
for v in first:
    print(f"  {v}: first answer at {first[v]}, last answer at {last[v]}")
print("  answers by version:", dict(collections.Counter(v for _, v in ok)))
PY
rm -f /tmp/probe-roll.txt
echo
tools/k rollout history deployment/tickets 2>/dev/null | tail -5
