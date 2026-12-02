#!/bin/bash
# cluster-watch.sh <seconds> [every]: one line every few seconds: each machine's state, and where the copies are.
set -uo pipefail
cd "$(dirname "$0")/.."
seconds="${1:-60}"; every="${2:-5}"
end=$(( $(date +%s) + seconds ))
docker compose -f compose.yaml -f compose.kube.yaml --profile tools run --rm -T kube bash -c '
end='"$end"'; every='"$every"'
while [ "$(date +%s)" -lt "$end" ]; do
  nodes="$(kubectl get nodes --no-headers 2>/dev/null | awk "\$3 != \"control-plane\" {printf \"%s=%s \", \$1, \$2}")"
  pods="$(kubectl get pods -l app=tickets --no-headers -o custom-columns=NODE:.spec.nodeName,READY:.status.containerStatuses[0].ready,GOING:.metadata.deletionTimestamp 2>/dev/null | awk "{k=(\$3 != \"<none>\") ? \"going-away\" : (\$2 == \"true\" ? \"answering\" : \"not-ready\"); c[\$1\":\"k]++} END {for (k in c) printf \"%s=%d \", k, c[k]}" | tr " " "\n" | sort | tr "\n" " ")"
  echo "$nodes | copies: $pods"
  sleep "$every"
done' 2>&1 | grep --line-buffered -vE " Container | Network " | while IFS= read -r line; do echo "$(date +%T)  $line"; done
