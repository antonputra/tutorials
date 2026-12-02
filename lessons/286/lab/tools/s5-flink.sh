#!/bin/bash
# s5-flink.sh start <checkpoints: 5s | off> : start Flink (a job manager, two task managers of one slot) and submit the
# card alarm (pipelines/flink/alarm.sql). With "off" the job has no checkpoints (Flink's default).
# s5-flink.sh status : the job, its state, its restarts, which task manager runs it, and its checkpoints (Flink's REST API).
# s5-flink.sh stop : cancel the jobs and stop Flink.
set -uo pipefail
cd "$(dirname "$0")/.."
rest() { curl -s "http://127.0.0.1:18081$1"; }    # the job manager's REST API, published on 127.0.0.1
case "$1" in
  start)
    tools/s5-dc up -d p-flink-jm p-flink-tm1 p-flink-tm2 2>&1 | grep -E "Started|Error" | sed 's/^ *//'
    for i in $(seq 1 60); do [ "$(rest /overview 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["slots-total"])' 2>/dev/null)" = 2 ] && break; sleep 1; done
    if [ "$2" = off ]; then sed_cmd='/execution.checkpointing.interval/d'; else sed_cmd="s/\${CHECKPOINTS}/$2/"; fi
    docker exec pipelines-p-flink-jm-1 bash -c "sed '$sed_cmd' /flink/alarm.sql > /tmp/job.sql && /opt/flink/bin/sql-client.sh -f /tmp/job.sql" 2>&1 \
      | grep -E "Job ID|ERROR|Exception|SET|checkpointing" | head -20 ;;
  status)
    rest /jobs/overview | python3 -c 'import json, sys
for j in json.load(sys.stdin)["jobs"]: print("job", j["jid"], j["name"], j["state"])'
    rest /jobs/overview | python3 -c 'import json, sys
for j in json.load(sys.stdin)["jobs"]: print(j["jid"])' | while read -r jid; do
      rest "/jobs/$jid" | python3 -c 'import json, sys
d = json.load(sys.stdin)
for v in d["vertices"]: print("  vertex", v["name"][:60], v["status"])'
      rest "/jobs/$jid/checkpoints" | python3 -c 'import json, sys
d = json.load(sys.stdin); c = d["counts"]; l = (d.get("latest") or {}).get("completed") or {}
print("  checkpoints: completed %s, failed %s, restored %s; the latest: id %s, state %s bytes" % (c["completed"], c["failed"], c["restored"], l.get("id"), l.get("state_size", l.get("checkpointed_size"))))' 2>/dev/null
      rest "/jobs/$jid/exceptions?maxExceptions=3" | python3 -c 'import json, sys
d = json.load(sys.stdin)
for e in (d.get("exceptionHistory") or {}).get("entries", [])[:3]: print("  failure:", e.get("exceptionName"), "on", e.get("taskManagerId") or e.get("location"), ":", (e.get("stacktrace") or "").splitlines()[0][:160])' 2>/dev/null
    done
    rest /taskmanagers | python3 -c 'import json, sys
for t in json.load(sys.stdin)["taskmanagers"]: print("task manager", t["id"][:40], "slots", t["slotsNumber"], "free", t["freeSlots"])' ;;
  stop)
    rest /jobs/overview | python3 -c 'import json, sys
for j in json.load(sys.stdin)["jobs"]:
    if j["state"] == "RUNNING" or j["state"] == "RESTARTING": print(j["jid"])' | while read -r jid; do docker exec pipelines-p-flink-jm-1 /opt/flink/bin/flink cancel "$jid" 2>&1 | tail -1; done
    tools/s5-dc stop p-flink-tm1 p-flink-tm2 p-flink-jm 2>&1 | grep -c Stopped | sed 's/$/ Flink containers stopped/' ;;
esac
