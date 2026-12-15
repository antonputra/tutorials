#!/bin/bash
# Step 12. The whole trip. Nothing new is built: this step checks that one request crosses
# the finished small internet, from the laptop at home to an app server and back.
. "$(dirname "$0")/../lib.sh"
ALL="check"

phase_check() { n laptop curl -sS https://tickets.example.com/; }

run_phases "$@"
