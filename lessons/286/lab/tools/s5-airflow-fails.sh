#!/bin/bash
# s5-airflow-fails.sh <run id> <logical date> <shard> <down seconds> <watch seconds>
# Stops one shard, starts a run of the nightly Dag in Airflow, starts the shard again after <down seconds>,
# and prints the run's task states from Airflow each time they change, then each task's tries.
set -uo pipefail
cd "$(dirname "$0")/.."
run="$1"; logical="$2"; shard="$3"; down="$4"; watch="$5"
echo "$(date '+%H:%M:%S')  stopping p-shard$shard"
docker stop "pipelines-p-shard$shard-1" >/dev/null
tools/s5-airflow.sh dags trigger nightly_orders --run-id "$run" -l "$logical" -o plain 2>/dev/null | awk 'NR>1 {print "triggered:", $3, "logical date", $8}'
echo "$(date '+%H:%M:%S')  run $run started for logical date $logical"
( sleep "$down"; docker start "pipelines-p-shard$shard-1" >/dev/null; echo "$(date '+%H:%M:%S')  p-shard$shard started again after $down s" ) &
tools/s5-airflow.sh watch "$run" "$watch"
wait
echo "--- tries, one log file a try:"
tools/s5-airflow.sh tries "$run"
