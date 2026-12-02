#!/bin/bash
# s5-spark.sh <workers 1|2|3> <day> : stage 5's transform as a Spark job, on a cluster of that many workers.
# Starts the master, the workers and the driver (each one CPU), waits until the workers have joined, runs the job
# from the driver, prints its wall time from spark-submit's start to its end, then stops the Spark containers.
set -uo pipefail
cd "$(dirname "$0")/.."
n="$1"; day="$2"
# The master's own page, as JSON: how many workers are alive, and their size.
workers_py='import json, sys, urllib.request
d = json.load(urllib.request.urlopen("http://localhost:8080/json/"))
w = [x for x in d["workers"] if x["state"] == "ALIVE"]
print(len(w) if sys.argv[1] == "count" else "; ".join("%s %s core %s MB" % (x["host"], x["cores"], x["memory"]) for x in w))'
workers=""; for i in $(seq 1 "$n"); do workers="$workers p-spark-worker$i"; done
tools/s5-dc up -d p-spark-master $workers p-spark-driver 2>&1 | grep -E "Started|Error" | sed 's/^ *//'
for t in $(seq 1 60); do
  alive=$(docker exec pipelines-p-spark-master-1 python3 -c "$workers_py" count 2>/dev/null || echo 0)
  [ "$alive" = "$n" ] && break; sleep 1
done
echo "$(date '+%H:%M:%S') the master's workers: $(docker exec pipelines-p-spark-master-1 python3 -c "$workers_py" list)"
docker exec pipelines-p-spark-driver-1 bash -c "
  s=\$(date +%s%N)
  /opt/spark/bin/spark-submit --master spark://p-spark-master:7077 --conf spark.driver.host=p-spark-driver \
    --conf spark.driver.memory=768m --conf spark.executor.memory=768m --conf spark.executor.cores=1 \
    --conf spark.ui.showConsoleProgress=false /pipelines/spark/transform.py $day 2>&1 \
    | grep -E '^\[job\]|Exception|Error' | grep -v WARN
  e=\$(date +%s%N)
  echo \"wall time of spark-submit, from its start to its end: \$(( (e - s) / 1000000 )) ms\""
docker stats --no-stream --format '{{.Name}}  {{.MemUsage}}' $(docker ps -q --filter name=pipelines-p-spark)
tools/s5-dc stop p-spark-driver $workers p-spark-master 2>&1 | grep -c Stopped | sed 's/$/ Spark containers stopped/'
