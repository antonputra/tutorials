#!/bin/bash
# run.sh: everything from nothing, on a computer with Docker.
# It builds the image when it is missing, starts one container named netlab, and runs the
# whole pass in it: the twelve steps built and broken in order, every capture kept.
#
#   ./run.sh                       captures into out/evidence-<date and time>/
#   ./run.sh <an empty folder>     captures into that folder
#
# It leaves the container running with the finished small internet in it:
#   docker exec -it netlab bash            look around
#   docker rm -f netlab                    remove it
set -euo pipefail
cd "$(dirname "$0")"
LAB=$PWD
IMAGE=netlab:2026-12-13
EVIDENCE=${1:-$LAB/out/evidence-$(date +%Y%m%d-%H%M%S)}
mkdir -p "$EVIDENCE"
EVIDENCE=$(cd "$EVIDENCE" && pwd)

docker image inspect "$IMAGE" > /dev/null 2>&1 || docker build -t "$IMAGE" "$LAB"
docker rm -f netlab > /dev/null 2>&1 || true
# privileged: the lab makes network namespaces. No network of its own: the small internet is inside.
docker run -d --init --privileged --network none --hostname netlab --name netlab \
  -v "$LAB":/lab -v "$EVIDENCE":/evidence "$IMAGE" > /dev/null
time docker exec netlab /lab/captures.sh
