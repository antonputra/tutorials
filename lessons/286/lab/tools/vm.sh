#!/bin/bash
# vm.sh <vm> '<command>': one command in a Multipass virtual machine (bash -c), with a time limit.
#   tools/vm.sh tickets1 'free -m'
# "multipass exec" can hang after the command has finished, so every call ends after VM_TIMEOUT seconds (300)
# with status 124: look in the VM before running the command again. The command's stdin is /dev/null, and its
# output is read through a pipe.
set -uo pipefail
[ $# -eq 2 ] || { echo "usage: vm.sh <vm> '<command>'" >&2; exit 2; }
vm="$1"; cmd="$2"; limit="${VM_TIMEOUT:-300}"
if command -v timeout > /dev/null 2>&1; then
  timeout "$limit" multipass exec "$vm" -- bash -c "$cmd" < /dev/null | cat
  rc=${PIPESTATUS[0]}
else   # a Mac without timeout: perl's alarm ends the call the same way
  perl -e 'my $t = shift; my $p = fork(); if (!$p) { exec @ARGV; exit 127 } $SIG{ALRM} = sub { kill "TERM", $p; exit 124 }; alarm $t; waitpid($p, 0); exit($? >> 8)' \
    "$limit" multipass exec "$vm" -- bash -c "$cmd" < /dev/null | cat
  rc=${PIPESTATUS[0]}
fi
[ "$rc" -ne 124 ] || echo "vm.sh: no end after $limit s; the command may have finished in $vm" >&2
exit "$rc"
