"""What do tool descriptions cost a model before the first question? Python's standard library only.

    python3 many_tools/ask_model.py <tools.json from count.py --dump>

It asks a local model the same short question three times: with no tools, with this lab's four tools,
and with every tool in the file. The numbers are the model's own (Ollama's /api/chat): how many tokens
the request was, and how long the model took to read it.
"""
import json
import os
import sys
import time
import urllib.request

MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "mimo-v2.6:9b-q4_K_M")
WINDOW = int(os.environ.get("WINDOW", "40000"))  # the model's window for this test, in tokens; the tools have to fit
QUESTION = "Which order did dana.whitfield@example.com pay for first? Answer with the order's number only."


def ask(tools: list) -> dict:
    body = {"model": MODEL, "stream": False, "options": {"num_ctx": WINDOW},
            "messages": [{"role": "user", "content": QUESTION}],
            "tools": [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                         "parameters": t["inputSchema"]}} for t in tools]}
    request = urllib.request.Request(MODEL_URL + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    started = time.time()
    with urllib.request.urlopen(request, timeout=1800) as reply:
        answer = json.load(reply)
    answer["seconds"] = time.time() - started
    return answer


def main():
    everything = json.load(open(sys.argv[1]))
    ours = [t for t in everything if "this lab" in t["server"]]
    others = [t for t in everything if "this lab" not in t["server"]]
    ask([])  # the first request also loads the model, so it is not counted
    print(f"{'tools in the request':<34} {'tokens in':>9} {'seconds to read them':>21} {'seconds in all':>15}  the model's first move")
    for label, tools in (("none", []), (f"this lab's {len(ours)}", ours), (f"{len(ours)} + {len(others)} from nine servers", ours + others)):
        answer = ask(tools)
        calls = answer["message"].get("tool_calls") or []
        move = ", ".join(f"{c['function']['name']} {json.dumps(c['function']['arguments'])}" for c in calls) \
            or answer["message"]["content"].strip()[:60]
        print(f"{label:<34} {answer['prompt_eval_count']:>9,} {answer['prompt_eval_duration'] / 1e9:>21.1f} "
              f"{answer['seconds']:>15.1f}  {move[:90]}")


if __name__ == "__main__":
    main()
