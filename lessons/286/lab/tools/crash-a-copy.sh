#!/bin/bash
# A copy of the app crashes: its process is killed on the machine it runs on. Then we watch.
set -uo pipefail
cd "$(dirname "$0")/.."
k() { tools/k "$@" 2>/dev/null; }
line="$(k get pods -l app=tickets --no-headers -o wide | head -1)"
pod="$(echo "$line" | awk '{print $1}')"; node="$(echo "$line" | awk '{print $7}')"
echo "the copy: $pod, on the machine $node"
k get pod "$pod"
python3 tools/probe.py http://127.0.0.1:8080/healthz 16 0.1 > /tmp/probe-crash.txt &
sleep 3
pid="$(docker exec "$node" sh -c "crictl inspect --output go-template --template '{{.info.pid}}' \$(crictl ps --name app -q --pod \$(crictl pods --name $pod -q))")"
echo
echo "$(tools/now.sh) its process (number $pid on $node) is killed:  kill -9 $pid"
docker exec "$node" kill -9 "$pid"
for i in 1 2 3 4 5 6 7; do sleep 1; echo "$(tools/now.sh) $(k get pod "$pod" --no-headers)"; done
wait
echo
echo "the site meanwhile, one request every 0.1 s (failures, then the totals):"
grep -vE " 200 " /tmp/probe-crash.txt; rm -f /tmp/probe-crash.txt
echo
k describe pod "$pod" | grep -E "Restart Count|Last State|Reason:|Exit Code|Started:|Finished:" | head -8
