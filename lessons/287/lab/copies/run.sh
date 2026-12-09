#!/bin/sh
# copies/run.sh start|stop
#
# start: three copies of the SDK server on ports 8801 to 8803, and nginx in front of them on port 8800.
#        Callers use http://127.0.0.1:8800/mcp and never see which copy answers.
# stop:  ends all four.
# Their logs and nginx's own files go to the folder WORK (default: mcp-lab-copies in the system's temp folder).
set -u
cd "$(dirname "$0")/.."
WORK="${WORK:-${TMPDIR:-/tmp}/mcp-lab-copies}"
case "${1:-}" in
  start)
    mkdir -p "$WORK/temp"
    for n in 1 2 3; do
      COPY_NAME="copy-$n" python sdk/server.py --http "880$n" --tokens sdk/tokens.json \
        --public-url http://127.0.0.1:8800/mcp > "$WORK/copy-$n.log" 2>&1 &
      echo $! > "$WORK/copy-$n.pid"
    done
    nginx -p "$WORK" -c "$PWD/copies/nginx.conf" > "$WORK/nginx.out" 2>&1 &
    echo $! > "$WORK/nginx-start.pid"
    sleep 3
    echo "three copies on 8801 to 8803, nginx on 8800; logs in $WORK" ;;
  stop)
    for f in "$WORK"/copy-*.pid "$WORK/nginx-start.pid"; do [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null; rm -f "$f"; done
    echo "stopped" ;;
  *) sed -n '2,7p' "$0" ;;
esac
