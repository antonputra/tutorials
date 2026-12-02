#!/bin/bash
# scale.sh <copies>: ask Kubernetes for a number of copies, and time how long until that many answer.
set -uo pipefail
cd "$(dirname "$0")/.."
want="$1"
echo "$(tools/now.sh) kubectl scale deployment/tickets --replicas=$want"
docker compose -f compose.yaml -f compose.kube.yaml --profile tools run --rm -T kube bash -c '
want='"$want"'
start=$(date +%s.%N)
kubectl scale deployment/tickets --replicas=$want
while :; do
  ready=$(kubectl get deployment tickets -o jsonpath="{.status.readyReplicas}"); ready=${ready:-0}
  total=$(kubectl get pods -l app=tickets --no-headers | grep -vc Terminating)
  now=$(date +%s.%N)
  printf "  after %5.1f s: %2d copies ready, %2d exist\n" "$(echo "$now - $start" | bc)" "$ready" "$total"
  [ "$ready" = "$want" ] && [ "$total" = "$want" ] && break
  sleep 1
done
echo; echo "where they run:"
kubectl get pods -l app=tickets --no-headers -o wide | grep -v Terminating | awk "{c[\$7]++} END {for (n in c) print \"  \" n \": \" c[n] \" copies\"}" | sort
kubectl get deployment tickets' 2>&1 | grep -vE " Container | Network "
