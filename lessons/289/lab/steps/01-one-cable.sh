#!/bin/bash
# Step 1. Two computers, one cable. No IP address anywhere: a card at each end, and its MAC.
. "$(dirname "$0")/../lib.sh"
ALL="build"

phase_build() {
  mkns laptop
  mkns server
  cable laptop eth0 01  server eth0 03
}

run_phases "$@"
