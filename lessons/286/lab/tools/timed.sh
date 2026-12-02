#!/bin/bash
# timed.sh '<command>': run one command and say how long it took. A progress spinner's terminal codes are removed
# from what the command prints; nothing else is changed.
set -uo pipefail
cd "$(dirname "$0")/.."
t0="$(python3 -c 'import time; print(time.time())')"
echo "$(tools/now.sh) \$ $1"
bash -c "$1" 2>&1 | perl -pe 's/\e\[[0-9;]*[A-Za-z]//g'; rc=${PIPESTATUS[0]}
python3 -c 'import sys, time; t = time.time(); print(time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d   took %.1f s" % (t % 1 * 1000, t - float(sys.argv[1])))' "$t0"
exit "$rc"
