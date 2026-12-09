#!/bin/sh
# goose.sh "<a question>" [the server's switches]    goose, an open source AI app that this lab did not write, with the lab's server and the local model
#
#   ./goose.sh "Which orders does dana.whitfield@example.com have? Answer in one sentence."
#   ./goose.sh "Pay back order 48219 of dana.whitfield@example.com, 4500 cents. She was charged twice." --ask-first
#
# goose starts the SDK's server through the wire tap, so every line it sends and gets is kept in $WORK/goose-tap.log.
# It gets a settings folder of its own under $WORK, so a goose you already use keeps its settings. It shares no usage data.
# It runs in an empty folder under $WORK. goose reads AGENTS.md and .goosehints from the folder it runs in
# and from the folders above it, and it puts them into every request to the model: run from inside a big
# repository, that can be far more text than a small local model takes in.
# With STAY=1 goose keeps its session open after its answer. Only then does it have a terminal to ask a person in,
# when a server wants a person's answer first. Type /exit to close it.
# It needs the API on port 8700, Ollama with the model, and goose (1.62.0 was used).
set -u
question="$1"; shift
LAB="$(cd "$(dirname "$0")" && pwd)"
WORK="${WORK:-${TMPDIR:-/tmp}/mcp-lab-work}"
MODEL="${MODEL:-mimo-v2.6:9b-q4_K_M}"
mkdir -p "$WORK/goose/empty"
export XDG_CONFIG_HOME="$WORK/goose/config" XDG_DATA_HOME="$WORK/goose/data" XDG_STATE_HOME="$WORK/goose/state" XDG_CACHE_HOME="$WORK/goose/cache"
export GOOSE_DISABLE_KEYRING=1 GOOSE_TELEMETRY_OFF=1 GOOSE_MODE=auto OLLAMA_HOST="${MODEL_URL:-http://127.0.0.1:11434}"
cd "$WORK/goose/empty"
goose run --no-session --no-profile --provider ollama --model "$MODEL" --max-turns "${TURNS:-6}" \
  --with-extension "support-tools:TAP_LOG=$WORK/goose-tap.log python3 $LAB/by_hand/tap.py -- python $LAB/sdk/server.py $*" \
  -t "$question" ${STAY:+-s}
