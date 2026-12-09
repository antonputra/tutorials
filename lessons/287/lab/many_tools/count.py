"""How much room do a server's tools take in a model's request? It needs the packages mcp and tiktoken.

    python many_tools/count.py many_tools/servers.json [--only WORD] [--names] [--dump FILE]

It starts every server in the file, asks which tools it has (with the official SDK's client), and stops it. No tool is called.
For each server it prints the revision the two agreed on, the number of tools, and the size of what a model has to read
before the first question: every tool's name, description and input schema, as JSON.

--dump writes every tool as JSON to a file, for many_tools/ask_model.py.

The tokens are counted with OpenAI's public tokenizer o200k_base. Another model's tokenizer gives a somewhat different number.
"""
import asyncio
import json
import sys

import tiktoken
from mcp import Client, StdioServerParameters

TOKENIZER = tiktoken.get_encoding("o200k_base")


async def tools_of(entry: dict) -> tuple[str, list]:
    server = StdioServerParameters(command=entry["command"], args=entry.get("args", []), env=entry.get("env"))
    async with Client(server, read_timeout_seconds=120) as client:
        tools, cursor = [], None
        while True:
            page = await client.list_tools(cursor=cursor)
            tools += page.tools
            cursor = page.next_cursor
            if not cursor:
                return client.protocol_version, tools


def as_a_model_reads_it(tools: list) -> str:
    return json.dumps([{"name": t.name, "description": t.description or "", "inputSchema": t.input_schema} for t in tools],
                      separators=(",", ":"))


async def main():
    args = sys.argv[1:]
    servers = json.loads(open(args[0]).read())["servers"]
    if "--only" in args:
        word = args[args.index("--only") + 1].lower()
        servers = [s for s in servers if word in s["name"].lower()]
    print(f"{'server':<36} {'revision':<11} {'tools':>5} {'characters':>11} {'tokens':>7}")
    total_tools = total_tokens = 0
    everything = []
    for entry in servers:
        try:
            revision, tools = await asyncio.wait_for(tools_of(entry), 240)
        except BaseException as error:  # a server that does not start is one line, not the end of the count
            print(f"{entry['name']:<36} did not answer: {type(error).__name__}")
            continue
        text = as_a_model_reads_it(tools)
        everything += [{"server": entry["name"]} | one for one in json.loads(text)]
        tokens = len(TOKENIZER.encode(text))
        print(f"{entry['name']:<36} {revision:<11} {len(tools):>5} {len(text):>11,} {tokens:>7,}")
        if "--names" in args:
            for tool in tools:
                one = len(TOKENIZER.encode(as_a_model_reads_it([tool])))
                print(f"    {tool.name:<40} {one:>6,}")
        if "this lab" not in entry["name"]:
            total_tools, total_tokens = total_tools + len(tools), total_tokens + tokens
    if "--dump" in args:
        open(args[args.index("--dump") + 1], "w").write(json.dumps(everything))
    print(f"{'all but this lab\'s own':<36} {'':<11} {total_tools:>5} {'':>11} {total_tokens:>7,}")


if __name__ == "__main__":
    asyncio.run(main())
