#!/bin/bash
# prom.sh '<question in Prometheus's language>': ask Prometheus for a number, as the dashboard does.
#   tools/prom.sh 'count(up{job="app"} == 1)'
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose -f compose.yaml -f compose.kube.yaml --profile tools run --rm -T kube \
  curl -fsS -G http://tickets-control-plane:30090/api/v1/query --data-urlencode "query=$1" 2>/dev/null | python3 -c '
import sys, json
d = json.load(sys.stdin)["data"]["result"]
if not d:
    print("  (no data)")
for r in sorted(d, key=lambda r: -float(r["value"][1]))[:12]:
    labels = ", ".join(f"{k}={v}" for k, v in r["metric"].items() if k not in ("__name__", "job", "instance"))
    value = float(r["value"][1])
    print(f"  {value:,.3f}" + (f"   {labels}" if labels else ""))
'
