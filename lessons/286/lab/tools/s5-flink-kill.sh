#!/bin/bash
# s5-flink-kill.sh <card> <restart the killed one after s, 0: never> : the task manager running the card alarm is
# killed in the middle of a minute in which one card buys five tickets.
#   t=0   a watcher starts on the topic 'alarms'
#   t=10, 15, 20   three purchases with <card>, by three accounts
#   t=25  the task manager that runs the job is killed (docker kill)
#   t=35, 40       two more purchases with the same card: five in 30 s
# Needs: Flink running with the job, the app copy, its Kafka, and a crowd of honest buyers keeping sales flowing.
set -uo pipefail
cd "$(dirname "$0")/.."
card="$1"; back="${2:-0}"
rest() { curl -s "http://127.0.0.1:18081$1"; }
say() { echo "$(tools/now.sh)  $*"; }
tools/s5-dc run --rm -T p-tools python /pipelines/alarms.py --seconds 150 > pipelines/logs/alarms-$card.txt 2>/dev/null &
watcher=$!
t0=$(date +%s)
at() { while [ $(( $(date +%s) - t0 )) -lt "$1" ]; do sleep 0.2; done; }
for i in 1 2 3; do at $(( 5 + 5 * i )); tools/s5-buy.sh 3 "kill-$card-00$i@example.net" "$card" "dev_$card" "addr_$card"; done
at 25
jid=$(rest /jobs/overview | python3 -c 'import json, sys
print([j["jid"] for j in json.load(sys.stdin)["jobs"] if j["state"] == "RUNNING"][0])')
# Flink's REST API names the task manager running the job's first vertex by its address; with Compose that is the
# container's name on the network ("pipelines-p-flink-tm1-1.pipelines_default:<port>").
victim=$(rest "/jobs/$jid" | python3 -c 'import json, sys; print(json.load(sys.stdin)["vertices"][0]["id"])' | while read -r v; do rest "/jobs/$jid/vertices/$v/taskmanagers" | python3 -c 'import json, sys; print(json.load(sys.stdin)["taskmanagers"][0]["endpoint"].split(".")[0])'; done)
say "the job $jid runs on the task manager $victim. It is killed now."
docker kill "$victim" >/dev/null && say "$victim killed"
for i in 4 5; do at $(( 5 * i + 15 )); tools/s5-buy.sh 3 "kill-$card-00$i@example.net" "$card" "dev_$card" "addr_$card"; done
for s in 45 60 75 90 105; do at $s; say "the job: $(rest /jobs/$jid | python3 -c 'import json, sys; print(json.load(sys.stdin)["state"])')"; done
if [ "$back" -gt 0 ]; then at "$back"; say "the killed task manager is started again"; docker start "$victim" >/dev/null; fi
wait $watcher
say "the watcher's lines:"
cat pipelines/logs/alarms-$card.txt
say "Flink's own account:"
tools/s5-flink.sh status
