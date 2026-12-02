#!/bin/bash
# vm-pack.sh <new file.tar.gz>: the lab's files for a server with no container: the app as version 1.0 (the tree
# without step 2's change), the stand-ins, the database's files and the systemd units. vm/install.sh unpacks it.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$1"
[ ! -e "$out" ] || { echo "vm-pack.sh: $out exists" >&2; exit 1; }
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
"$here/tools/version-1.0.sh" "$tmp/app" > /dev/null
mkdir "$tmp/standins" "$tmp/db" "$tmp/vm"
cp "$here/standins/standin.py" "$tmp/standins/"
cp "$here"/db/*.sql "$tmp/db/"
cp "$here"/vm/* "$tmp/vm/"
COPYFILE_DISABLE=1 tar --no-xattrs -czf "$out" -C "$tmp" app standins db vm
echo "packed $(tar -tzf "$out" | grep -vc '/$') files into $(basename "$out"), $(wc -c < "$out" | tr -d ' ') bytes"
