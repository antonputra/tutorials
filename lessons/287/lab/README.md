# MCP servers: the full lab

The full lab for my video about MCP servers: you start from a ticket seller's support API, let a free local model use it directly, then break it five times and add the part that fixes each break. Nine missions, about 135 minutes, on your own computer.

Every step, with its commands and what I got, is on the lab's page: https://antonputra.com/labs/mcp-servers/

Short on time? The 15-minute exercise is one folder up, in [../README.md](../README.md).

Every name, order, email, token and key in the lab is made up.

## What you need

- Python 3.12 or newer (I used 3.13.6), with a virtual environment for the two packages in `requirements.txt`: `mcp` 2.3.0, the official Python SDK, and `tiktoken` 0.14.0. On Ubuntu and Debian, the virtual environment needs `python3-venv` too: `sudo apt install python3-venv`.
- curl.
- [Ollama](https://ollama.com/) with the free model `mimo-v2.6:9b-q4_K_M` (6.6 GB, MIT license), for missions 2, 3, 4, 8 and 9, and for goose in mission 5. It takes up to 9 GB of memory.
- nginx, for mission 7.
- Node with `npx`, and uv with `uvx`, for mission 8: it starts nine public MCP servers, and downloads them the first time.
- [goose](https://block.github.io/goose/) 1.62.0, for missions 5 and 9.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p work
ollama pull mimo-v2.6:9b-q4_K_M
```

The API, and everything in `by_hand/`, `direct/` and `stranger/`, use Python's standard library only.

## The missions

| Mission | What you do | Folders |
|---|---|---|
| 1. The API we already have | Call the support API with curl: a buyer's orders, a refund, a help search | `api/` |
| 2. The direct way: function calling | Give a model four tool descriptions and let it ask for a refund | `direct/` |
| 3. It breaks: the second app | Two more apps, two more copies of the tools, then the API renames one field | `direct/`, `api/` |
| 4. The fix, by hand | Run an MCP server written with no library, read every line it sends and gets, and hand the apps' calls to it | `by_hand/`, `with_mcp/` |
| 5. Who talks to whom | The same server with the SDK, a resource, a prompt, read only mode, and goose | `sdk/`, `goose.sh` |
| 6. It breaks: only on my laptop | The server over HTTP, with no access token, then with one | `sdk/` |
| 7. It breaks: three instances | Three instances behind nginx: the older opening loses its session | `copies/` |
| 8. It breaks: a hundred tools | Count what nine public servers' tools cost in tokens and seconds | `many_tools/` |
| 9. It breaks: a stranger's text gives orders | An email that tells the model to pay, then a person's yes before any refund | `stranger/`, `sdk/` |
