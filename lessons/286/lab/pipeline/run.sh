#!/bin/bash
# The pipeline: what happens to every commit that is pushed. The same steps, in the same order, every time.
# It runs in the lab's tools image, which has git, the Docker client, kind and kubectl.
#   pipeline/run.sh <commit>
set -euo pipefail
commit="$1"; short="${commit:0:7}"
repo=/lab/.pipeline/tickets.git
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
step() { echo; echo "== $* =="; }
stop() { echo; echo "!! $*"; echo "!! the pipeline stops here. Nothing was shipped: the real copies still run what they ran."; exit 1; }

git --git-dir="$repo" archive "$commit" | tar -x -C "$work"
cd "$work"
echo "commit $short: $(git --git-dir="$repo" log -1 --format=%s "$commit")"

step "1. build one image from this commit: tickets:$short"
docker build -q --build-arg VERSION="$short" -t "tickets:$short" app > /dev/null
echo "   built"

step "2. run the app's tests inside that image"
docker run --rm "tickets:$short" python -m unittest discover -s tests 2>&1 | tail -n 3 | sed 's/^/   /' \
  || stop "a test failed"

step "3. try it: one copy with this commit's image and settings, and one real purchase"
kind load docker-image "tickets:$short" --name tickets > /dev/null 2>&1
kubectl create namespace try --dry-run=client -o yaml | kubectl apply -f - > /dev/null
kubectl -n try apply -f k8s/config.yaml > /dev/null
sed "s|image: tickets:.*|image: tickets:$short|" k8s/try.yaml | kubectl -n try apply -f - > /dev/null
kubectl -n try rollout restart deployment/tickets-try > /dev/null
kubectl -n try rollout status deployment/tickets-try --timeout=90s > /dev/null || stop "the copy did not start"
sleep 2
bash pipeline/buy-one-ticket.sh http://tickets-control-plane:30081 || stop "the test purchase failed"

step "4. ship: the same image and settings to the real copies, one copy at a time"
kubectl apply -f k8s/config.yaml | sed 's/^/   /'
sed "s|image: tickets:.*|image: tickets:$short|" k8s/app.yaml | kubectl apply -f - | sed 's/^/   /'
for d in tickets worker; do
  kubectl patch deployment "$d" -p "{\"spec\":{\"template\":{\"metadata\":{\"annotations\":{\"commit\":\"$short\"}}}}}" > /dev/null
done
kubectl rollout status deployment/tickets --timeout=240s | tail -n 1 | sed 's/^/   /'
kubectl rollout status deployment/worker --timeout=240s | tail -n 1 | sed 's/^/   /'
kubectl annotate deployment/tickets kubernetes.io/change-cause="commit $short: $(git --git-dir="$repo" log -1 --format=%s "$commit")" --overwrite > /dev/null

echo
echo "shipped $short"
