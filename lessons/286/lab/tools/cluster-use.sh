#!/bin/bash
# cluster-use.sh <settings file> <copies> [image]: give the cluster's copies new settings (and a new image),
# ask for a number of copies, start them all again so that they read the settings, and wait until they answer.
#   tools/cluster-use.sh k8s/config-12b-pooler.yaml 12
set -euo pipefail
cd "$(dirname "$0")/.."
config="$1"; copies="$2"; image="${3:-}"
k() { tools/k "$@" 2> /dev/null; }
echo "$(tools/now.sh) kubectl apply -f $config"
k apply -f "$config"
if [ -n "$image" ]; then
  k set image deployment/tickets app="$image"
  k set image deployment/worker worker="$image"
fi
echo "$(tools/now.sh) kubectl scale deployment/tickets --replicas=$copies, and every copy is started again"
k scale deployment/tickets --replicas="$copies" > /dev/null
k rollout restart deployment/tickets deployment/worker > /dev/null
k rollout status deployment/tickets --timeout=600s | tail -n 1
k rollout status deployment/worker --timeout=300s | tail -n 1
echo "$(tools/now.sh) $(k get deployment tickets -o jsonpath='{.status.readyReplicas} copies answer, image {.spec.template.spec.containers[0].image}'); they connect to $(k get configmap tickets-config -o jsonpath='{.data.DATABASE_URL}')"
