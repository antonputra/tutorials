#!/bin/bash
# s5-airflow.sh <airflow command ...> : a command of Airflow's own command line, in stage 5's Airflow container.
# s5-airflow.sh watch <run id> <seconds> : the run's task states from Airflow, printed each time they change.
# s5-airflow.sh tries <run id> : each task's attempts, from the log files Airflow keeps (one file a try).
set -uo pipefail
if [ "${1:-}" = "watch" ]; then
  run="$2"; end=$(( $(date +%s) + $3 )); last=""
  while [ "$(date +%s)" -lt "$end" ]; do
    now=$(docker exec pipelines-p-airflow-1 airflow tasks states-for-dag-run nightly_orders "$run" -o plain 2>/dev/null \
          | awk 'NR>1 {printf "%s=%s  ", $3, ($4 ~ /^20/ ? "none" : $4)}' )
    state=$(docker exec pipelines-p-airflow-1 airflow dags list-runs nightly_orders -o plain 2>/dev/null | awk -v r="$run" '$2==r {print $3}')
    if [ "$now $state" != "$last" ]; then echo "$(date '+%H:%M:%S')  run: $state  $now"; last="$now $state"; fi
    case "$state" in success|failed) break;; esac
    sleep 5
  done
  exit 0
fi
if [ "${1:-}" = "tries" ]; then
  docker exec pipelines-p-airflow-1 bash -c "cd '/opt/airflow/logs/dag_id=nightly_orders/run_id=$2' 2>/dev/null && for t in task_id=*; do echo \"\${t#task_id=}: \$(ls \$t | tr '\n' ' ')\"; done"
  exit 0
fi
exec docker exec pipelines-p-airflow-1 airflow "$@"
