#!/bin/bash
# Step 5. It breaks: one address, many programs, and a message lost on the way.
#   web        the server starts its web program on port 80
#   loss-on    the cable from the router to the server loses one packet in ten
#   loss-off   the cable is whole again
# "all" starts the web program; the loss is switched on and off by the captures.
. "$(dirname "$0")/../lib.sh"
ALL="web"

phase_web() {
  start server-site server python3 -u /lab/src/site.py --name server --port 80
  wait_listen server t 80
}

phase_loss_on()  { n home tc qdisc add dev wan root netem loss 10%; }
phase_loss_off() { n home tc qdisc del dev wan root; }

run_phases "$@"
