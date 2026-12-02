#!/bin/bash
# s5-where-work-ran.sh <run id> <logical date> : CPU seconds per container over an idle stretch, then over one run of
# the nightly Dag as long as it, read from each container's cgroup (tools/s5-cpu.sh). And where Airflow ran each task.
set -uo pipefail
cd "$(dirname "$0")/.."
diffcpu() { join <(awk '{print $2, $3}' "$1" | sort) <(awk '{print $2, $3}' "$2" | sort) | awk -v s="$3" '{printf "  %-18s %7.2f CPU s  (%4.0f%% of one CPU)\n", $1, ($3-$2)/1e6, ($3-$2)/1e4/s}'; }
t=$(mktemp -d)
tools/s5-cpu.sh a > "$t/0"; s0=$(date +%s)
tools/s5-airflow.sh dags trigger nightly_orders --run-id "$1" -l "$2" -o plain >/dev/null 2>&1
tools/s5-airflow.sh watch "$1" 400 >/dev/null
tools/s5-cpu.sh b > "$t/1"; s1=$(date +%s); run=$((s1 - s0))
echo "the run $1, $run s from trigger to success, CPU each container used:"
diffcpu "$t/0" "$t/1" "$run"
echo "then $run s with nothing running, the same count:"
tools/s5-cpu.sh c > "$t/2"; sleep "$run"; tools/s5-cpu.sh d > "$t/3"
diffcpu "$t/2" "$t/3" "$run"
echo "the run's tasks:"
tools/s5-airflow.sh tasks states-for-dag-run nightly_orders "$1" -o plain | awk 'NR>1 {print "  " $3, $4, $5, $6}'
echo "where each task ran (the hostname Airflow wrote in its log), and the task's own last line:"
docker exec pipelines-p-airflow-1 bash -c "cd '/opt/airflow/logs/dag_id=nightly_orders/run_id=$1' && for f in task_id=*/attempt=1.log; do printf '  %s  %s\n' \"\${f%%/*}\" \"\$(grep -o \"hostname='[^']*'\" \$f | head -1)\"; done"
for c in p-airflow p-warehouse p-shard0; do echo "  the container $c has the hostname $(docker exec pipelines-$c-1 cat /etc/hostname)"; done
rm -rf "$t"
